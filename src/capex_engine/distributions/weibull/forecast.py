"""The forecast half of the Weibull plugin: fitting a Weibull to quantiles. Pure Python."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from capex_engine.base.distribution import Distribution, Param
from capex_engine.base.families.weibull import FAMILY, Weibull
from capex_engine.base.values import Duration
from capex_engine.forecast.domain.figures import Fit, Quantiles

# The percentiles `Quantiles` stands for: P10, P50 and P90.
_PROBABILITIES = (0.1, 0.5, 0.9)


def _log_log(p: float) -> float:
    """`ln(-ln(1 - p))`, which is a straight line against `ln(t)` for a Weibull."""
    return math.log(-math.log1p(-p))


@dataclass(frozen=True, slots=True)
class WeibullFamily:
    """The Weibull family: builds a `Weibull` from parameters or fits one to quantiles."""

    @property
    def name(self) -> str:
        return FAMILY

    def from_params(self, params: Mapping[str, Param]) -> Distribution[Duration]:
        """Build a Weibull from its named values. See `Weibull.from_params`."""
        return Weibull.from_params(params)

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
