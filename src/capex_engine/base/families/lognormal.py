"""`Lognormal`: a lifetime whose logarithm is normal, as a definition. Pure Python."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from capex_engine.base.distribution import Param, ValueSpec
from capex_engine.base.kinds import Kind
from capex_engine.base.values import Duration

FAMILY = "lognormal"

VALUES = (ValueSpec("median", (Kind.DURATION,)), ValueSpec("sigma", (Kind.NUMBER,)))
"""The named values the family takes."""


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

    @classmethod
    def from_params(cls, params: Mapping[str, Param]) -> Lognormal:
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
        try:
            number = float(sigma)
        except OverflowError:
            raise ValueError(f"lognormal sigma is too large to hold as a number: {sigma}") from None
        return cls(median, number)
