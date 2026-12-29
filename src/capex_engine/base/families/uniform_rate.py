"""`UniformRate`: an uncertain rate spread evenly between two rates. Pure Python."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

from capex_engine.base.distribution import Param, ValueSpec
from capex_engine.base.kinds import Kind
from capex_engine.base.values import Rate

FAMILY = "uniform-rate"

VALUES = (ValueSpec("low", (Kind.RATE,)), ValueSpec("high", (Kind.RATE,)))
"""The named values the family takes."""


@dataclass(frozen=True, slots=True)
class UniformRate:
    """A rate per year that is equally likely anywhere from `low` up to `high`.

    It is the simplest way to say "inflation will be somewhere between 0% and 6%". Both ends
    must be finite and `low` must be below `high`; a negative rate (deflation) is allowed.
    """

    low: Rate
    high: Rate

    def __post_init__(self) -> None:
        for name, value in (("low", self.low), ("high", self.high)):
            if not isinstance(value, Rate):
                raise TypeError(f"a UniformRate {name} is a Rate, got {type(value)}")
            if not value.is_finite():
                raise ValueError(f"a UniformRate {name} must be finite, got {value}")
        low, high = float(self.low), float(self.high)
        if not (math.isfinite(low) and math.isfinite(high)):
            raise ValueError(f"a UniformRate end is too large to hold as a number: {self}")
        ends_differ = low < high
        if not (self.low < self.high and ends_differ):
            raise ValueError(f"a UniformRate needs low below high, got {self.low} and {self.high}")

    @property
    def family(self) -> str:
        return FAMILY

    def cdf(self, x: Rate) -> float:
        """Probability of a rate of at most `x`: 0.0 below `low`, 1.0 at or above `high`.

        Raises `TypeError` if `x` is not a `Rate` and `ValueError` if it is not a number.
        """
        if not isinstance(x, Rate):
            raise TypeError(f"expected Rate, got {type(x).__name__}")
        if x.is_nan():
            raise ValueError(f"cannot take the cdf at {x}")
        if x <= self.low:
            return 0.0
        if x >= self.high:
            return 1.0
        return float((x - self.low) / (self.high - self.low))

    def params(self) -> Mapping[str, Param]:
        return {"low": self.low, "high": self.high}

    @classmethod
    def from_params(cls, params: Mapping[str, Param]) -> UniformRate:
        """Build a UniformRate from `{"low": Rate, "high": Rate}`.

        Raises `ValueError` on any other parameters, a wrong type or `low` not below `high`.
        """
        if set(params) != {"low", "high"}:
            raise ValueError(f"uniform-rate takes exactly 'low' and 'high'; got {sorted(params)}")
        low, high = params["low"], params["high"]
        if not isinstance(low, Rate) or not isinstance(high, Rate):
            raise ValueError(
                f"uniform-rate low and high must be Rates, got {type(low)} and {type(high)}"
            )
        return cls(low, high)
