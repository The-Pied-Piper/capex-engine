"""`Weibull`: the default lifetime family. Pure Python, no arrays."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from capex_engine.domain.model import Distribution, Duration, Fit, Param, Quantiles

FAMILY = "weibull"

# The percentiles `Quantiles` stands for: P10, P50 and P90.
_PROBABILITIES = (0.1, 0.5, 0.9)


def _log_log(p: float) -> float:
    """`ln(-ln(1 - p))`, which is a straight line against `ln(t)` for a Weibull."""
    return math.log(-math.log1p(-p))


@dataclass(frozen=True, slots=True)
class Weibull:
    """A lifetime of `delay` plus a Weibull, so `cdf(t) = 1 - exp(-((t - delay) / scale) ** shape)`.

    `shape` above 1 means wear-out (failure gets likelier with age) and below 1 means
    infant mortality. `scale` is the characteristic life: the time by which 63.2% have
    failed, whatever the shape. Both must be positive and finite.

    `delay` (default 0) shifts the whole curve later: nothing fails before it. It is the
    third parameter some published stock models fit (EIA, Berkeley Lab), not a warranty.
    It must not be negative.
    """

    shape: float
    scale: Duration
    delay: Duration = Duration(Decimal(0))

    def __post_init__(self) -> None:
        if not isinstance(self.scale, Duration):
            raise TypeError(f"a Weibull scale is a Duration, got {type(self.scale)}")
        if isinstance(self.shape, bool) or not isinstance(self.shape, int | float):
            raise TypeError(f"a Weibull shape is a number, got {type(self.shape)}")
        if not (math.isfinite(self.shape) and self.shape > 0):
            raise ValueError(f"a Weibull shape must be positive and finite, got {self.shape}")
        if not (self.scale.days.is_finite() and math.isfinite(float(self.scale.days))):
            raise ValueError(f"a Weibull scale must be positive and finite, got {self.scale}")
        if not float(self.scale.days) > 0:
            raise ValueError(
                f"a Weibull scale must be a positive, finite Duration, got {self.scale}"
            )
        if not isinstance(self.delay, Duration):
            raise TypeError(f"a Weibull delay is a Duration, got {type(self.delay)}")
        if not (self.delay.days.is_finite() and math.isfinite(float(self.delay.days))):
            raise ValueError(f"a Weibull delay must be finite, got {self.delay}")
        if self.delay.days < 0:
            raise ValueError(f"a Weibull delay must not be negative, got {self.delay}")

    @property
    def family(self) -> str:
        return FAMILY

    def cdf(self, x: Duration) -> float:
        """Probability of a lifetime at most `x`. It is 0.0 at or below the delay."""
        if not isinstance(x, Duration):
            raise TypeError(f"expected Duration, got {type(x).__name__}")
        if not x.days.is_finite():
            raise ValueError(f"x must be finite, got {x}")
        age = float(x.days) - float(self.delay.days)
        if not age > 0:  # at or below the delay, or too small for a float
            return 0.0
        # In log space, because `(x / scale) ** shape` overflows for a large shape. Past
        # `exp(z)` of about 745 the answer is 1.0 to the last bit anyway.
        z = self.shape * (math.log(age) - math.log(float(self.scale.days)))
        return 1.0 if z > 700.0 else -math.expm1(-math.exp(z))

    def quantile(self, p: float) -> Duration:
        """The lifetime that a share `p` of assets fail by (the inverse of `cdf`).

        `p` is from 0 up to but not including 1, since the 100th percentile is unbounded.
        Raises `ValueError` otherwise, or if the answer is too large to hold in days.
        """
        if not (math.isfinite(p) and 0.0 <= p < 1.0):
            raise ValueError(f"p must be at least 0 and below 1, got {p}")
        try:
            days = float(self.scale.days) * (-math.log1p(-p)) ** (1.0 / self.shape)
        except OverflowError:
            days = math.inf
        if not math.isfinite(days):
            raise ValueError(f"the {p} quantile is too large to hold as a number of days")
        return Duration(Decimal(days) + self.delay.days)

    def params(self) -> Mapping[str, Param]:
        return {"shape": self.shape, "scale": self.scale, "delay": self.delay}


@dataclass(frozen=True, slots=True)
class WeibullFamily:
    """The Weibull family: builds a `Weibull` from parameters or fits one to quantiles."""

    @property
    def name(self) -> str:
        return FAMILY

    def from_params(self, params: Mapping[str, Param]) -> Distribution[Duration]:
        """Build a Weibull from `{"shape": float, "scale": Duration}` and an optional
        `"delay": Duration` (default 0).

        Raises `ValueError` on missing or extra parameters, a wrong type or a value out of
        range.
        """
        keys = set(params)
        if not {"shape", "scale"} <= keys <= {"shape", "scale", "delay"}:
            raise ValueError(
                f"weibull takes 'shape' and 'scale' and optionally 'delay'; got {sorted(params)}"
            )
        shape, scale = params["shape"], params["scale"]
        delay = params.get("delay", Duration(Decimal(0)))
        if isinstance(shape, bool) or not isinstance(shape, int | float):
            raise ValueError(f"weibull shape must be a number, got {type(shape)}")
        if not isinstance(scale, Duration):
            raise ValueError(f"weibull scale must be a Duration, got {type(scale)}")
        if not isinstance(delay, Duration):
            raise ValueError(f"weibull delay must be a Duration, got {type(delay)}")
        return Weibull(float(shape), scale, delay)

    def fit_quantiles(self, q: Quantiles[Duration]) -> Fit[Weibull]:
        """Fit a Weibull to the P10, P50 and P90 lifetimes in `q`.

        A Weibull is a straight line in `ln(t)` against `ln(-ln(1 - p))`, with slope `shape`.
        The line is fitted by least squares on the three points, taking `ln(t)` as the
        quantity to be matched, so that the error is relative: a miss of 10% counts the same
        for a 5-year and a 20-year asset.

        The `misfit` is the root mean square of `ln(fitted / given)` over the three
        quantiles, about the relative error: 0.0 for an exact Weibull, 0.05 for roughly 5%
        off. Show it to the user when it is large; a symmetric or heavily skewed trio of
        figures a Weibull can't match gives a large one.

        Raises `ValueError` unless `0 < p10 < p50 < p90` (finite, and apart by more than a
        float's precision), because no Weibull has two
        quantiles at the same time, or a quantile out of order. It never returns `None`.
        """
        days = [float(d.days) for d in (q.p10, q.p50, q.p90)]
        # Checked on the logs, since that is what the fit works in: lifetimes that differ by
        # less than the logs can tell apart count as equal, and would give a zero slope.
        xs = [math.log(d) if 0 < d < math.inf else math.nan for d in days]
        if not all(math.isfinite(x) for x in xs) or not xs[0] < xs[1] < xs[2]:
            raise ValueError(
                "lifetimes must be finite, within float range and satisfy 0 < P10 < P50 < P90, "
                f"got {q}"
            )
        ys = [_log_log(p) for p in _PROBABILITIES]  # ln(t) = ln(scale) + y / shape
        xs = [math.log(d) for d in days]  # ln(t) = ln(scale) + y / shape
        mean_y, mean_x = sum(ys) / 3, sum(xs) / 3
        slope = sum((y - mean_y) * (x - mean_x) for y, x in zip(ys, xs, strict=True)) / sum(
            (y - mean_y) ** 2 for y in ys
        )
        intercept = mean_x - slope * mean_y
        fitted = [intercept + slope * y for y in ys]
        misfit = math.sqrt(sum((f - x) ** 2 for f, x in zip(fitted, xs, strict=True)) / 3)
        weibull = Weibull(1.0 / slope, Duration(Decimal(math.exp(intercept))))
        return Fit(weibull, misfit)
