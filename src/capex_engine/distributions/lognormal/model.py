"""`Lognormal`: a lifetime whose logarithm is normal. Pure Python."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from statistics import NormalDist

from capex_engine.domain.model import (
    Distribution,
    Duration,
    Fit,
    Param,
    Quantiles,
)

FAMILY = "lognormal"

_Z90 = NormalDist().inv_cdf(0.9)
"""How many standard deviations the 90th percentile of a normal sits above its mean."""


def _is_usable(days: Decimal) -> bool:
    """True for a positive number of days that is a normal float, so its log is finite."""
    return days.is_finite() and 0.0 < float(days) < math.inf


@dataclass(frozen=True, slots=True)
class Lognormal:
    """A lifetime whose natural log is normal: `median` is its middle and `sigma` its spread.

    `sigma` is the standard deviation of the log lifetime, so a larger `sigma` means a
    longer right tail. Both must be positive and finite.
    """

    median: Duration
    sigma: float

    def __post_init__(self) -> None:
        if not isinstance(self.median, Duration):
            raise TypeError(f"a Lognormal median must be a Duration, got {type(self.median)}")
        if not _is_usable(self.median.days):
            raise ValueError(f"a Lognormal median must be positive and finite, got {self.median}")
        if isinstance(self.sigma, bool) or not isinstance(self.sigma, int | float):
            raise TypeError(f"a Lognormal sigma must be a number, got {type(self.sigma)}")
        if not (math.isfinite(self.sigma) and self.sigma > 0):
            raise ValueError(f"a Lognormal sigma must be positive, got {self.sigma}")

    @property
    def family(self) -> str:
        return FAMILY

    def cdf(self, x: Duration) -> float:
        """Probability of a lifetime of at most `x`: 0.0 for zero or less, 1.0 for infinity.

        Raises `TypeError` if `x` is not a `Duration` and `ValueError` if it is not a number.
        """
        if not isinstance(x, Duration):
            raise TypeError(f"expected Duration, got {type(x).__name__}")
        if x.days.is_nan():
            raise ValueError(f"cannot take the cdf at {x}")
        days = float(x.days)  # a float of 0.0 or inf covers values beyond float range too
        if days <= 0.0:
            return 0.0
        if days == math.inf:
            return 1.0
        z = (math.log(days) - math.log(self.median.days)) / self.sigma
        return 0.5 * math.erfc(-z / math.sqrt(2.0))

    def params(self) -> Mapping[str, Param]:
        return {"median": self.median, "sigma": self.sigma}


@dataclass(frozen=True, slots=True)
class LognormalFamily:
    """The lognormal family: builds a `Lognormal` from its parameters or fits one to quantiles."""

    @property
    def name(self) -> str:
        return FAMILY

    def from_params(self, params: Mapping[str, Param]) -> Distribution[Duration]:
        """Build a Lognormal from `{"median": Duration, "sigma": number}`.

        Raises `ValueError` on any other parameters or a value out of range.
        """
        if set(params) != {"median", "sigma"}:
            raise ValueError(f"lognormal takes exactly 'median' and 'sigma'; got {sorted(params)}")
        median, sigma = params["median"], params["sigma"]
        if not isinstance(median, Duration):
            raise ValueError(f"lognormal median must be a Duration, got {type(median)}")
        if isinstance(sigma, bool) or not isinstance(sigma, int | float):
            raise ValueError(f"lognormal sigma must be a number, got {type(sigma)}")
        return Lognormal(median, float(sigma))

    def fit_quantiles(self, q: Quantiles[Duration]) -> Fit[Distribution[Duration]]:
        """Fit a Lognormal to the P10, P50 and P90 lifetimes in `q`.

        A lognormal is a straight line in `ln(t)` against the normal score of `p`, with
        slope `sigma`. The line is fitted by least squares on the three points, taking
        `ln(t)` as the quantity to be matched, so that the error is relative. The three
        scores are symmetric, so `sigma` is read off the P10 to P90 spread and the
        median is the geometric mean of the three lifetimes: it equals the given P50 only
        when the P50 is the geometric middle of P10 and P90.

        The `misfit` is the root mean square of `ln(fitted / given)` over the three
        quantiles, about the relative error: 0.0 for an exact lognormal, 0.05 for roughly 5%
        off. It means the same as for the other families.

        Raises `ValueError` unless 0 < P10 < P50 < P90, all finite and within float range,
        since a spread needs three distinct, positive lifetimes in order. It never returns
        `None`.
        """
        p10, p50, p90 = (d.days for d in (q.p10, q.p50, q.p90))
        if not (all(_is_usable(d) for d in (p10, p50, p90)) and p10 < p50 < p90):
            raise ValueError(f"quantiles must satisfy 0 < P10 < P50 < P90, got {q}")
        xs = [math.log(d) for d in (p10, p50, p90)]
        sigma = (xs[2] - xs[0]) / (2.0 * _Z90)
        if not math.isfinite(sigma):
            raise ValueError(f"quantiles are too large to fit, got {q}")
        if not sigma > 0:
            raise ValueError(f"quantiles are too close together to fit, got {q}")
        mean = sum(xs) / 3.0
        # The scores are -z, 0 and z, so the least-squares line passes through the mean of
        # the logs and its slope is sigma; the fitted logs follow from those two numbers.
        fitted = [mean - sigma * _Z90, mean, mean + sigma * _Z90]
        misfit = math.sqrt(sum((f - x) ** 2 for f, x in zip(fitted, xs, strict=True)) / 3.0)
        return Fit(Lognormal(Duration(Decimal(math.exp(mean))), sigma), misfit)
