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
        """Fit a Lognormal to a P10 / P50 / P90 of lifetimes.

        The median is the P50 and `sigma` is read off the P10 to P90 spread. Two numbers
        cannot match three, so `misfit` says how far off the other two come out: the
        largest gap between a fitted and a given quantile, as a fraction of the given
        one (about 0.1 means 10%). It is 0.0 when the given P50 is the geometric
        middle of P10 and P90, as it is for any lognormal.

        Raises `ValueError` unless 0 < P10 < P50 < P90, all finite and within float range,
        since a spread needs three distinct, positive lifetimes in order.
        """
        p10, p50, p90 = (d.days for d in (q.p10, q.p50, q.p90))
        if not (all(_is_usable(d) for d in (p10, p50, p90)) and p10 < p50 < p90):
            raise ValueError(f"quantiles must satisfy 0 < P10 < P50 < P90, got {q}")
        l10, l50, l90 = (math.log(d) for d in (p10, p50, p90))
        sigma = (l90 - l10) / (2.0 * _Z90)
        if not math.isfinite(sigma):
            raise ValueError(f"quantiles are too large to fit, got {q}")
        # Fitted P10 and P90 sit at l50 -/+ sigma*z, so both miss by this much in log space.
        # Each given quantile is `log_gap` above its fitted one in log space, which is a
        # relative gap of `1 - exp(-log_gap)` in either direction.
        log_gap = (l10 + l90) / 2.0 - l50
        misfit = abs(math.expm1(-log_gap))
        return Fit(Lognormal(q.p50, sigma), misfit)
