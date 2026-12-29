"""The forecast half of the lognormal plugin: fitting a lognormal to quantiles. Pure Python."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from statistics import NormalDist

from capex_engine.base.distribution import Distribution, Param
from capex_engine.base.families.lognormal import FAMILY, Lognormal
from capex_engine.base.values import Duration
from capex_engine.forecast.domain.figures import Fit, Quantiles

_Z90 = NormalDist().inv_cdf(0.9)
"""How many standard deviations the 90th percentile of a normal sits above its mean."""


def _is_usable(days: Decimal) -> bool:
    """True for a positive number of days that is a normal float, so its log is finite."""
    return days.is_finite() and 0.0 < float(days) < math.inf


@dataclass(frozen=True, slots=True)
class LognormalFamily:
    """The lognormal family: builds a `Lognormal` from its parameters or fits one to quantiles."""

    @property
    def name(self) -> str:
        return FAMILY

    def from_params(self, params: Mapping[str, Param]) -> Distribution[Duration]:
        """Build a Lognormal from its named values. See `Lognormal.from_params`."""
        return Lognormal.from_params(params)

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
