"""`Dirac`: a single certain value, as a definition. The family for "no data yet". Pure Python."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from capex_engine.base.distribution import Param, ValueSpec
from capex_engine.base.kinds import Kind
from capex_engine.base.values import Duration, Money, Rate

FAMILY = "dirac"

VALUES = (ValueSpec("value", (Kind.DURATION, Kind.MONEY, Kind.RATE)),)
"""The named values the family takes."""

type DiracValue = Duration | Money | Rate
"""What a Dirac can hold: a lifetime, a cost or a rate."""


@dataclass(frozen=True, slots=True)
class Dirac[T: DiracValue]:
    """All the probability on one `value`: it is certain.

    It works for a `Duration`, `Money` or `Rate`, and the distribution's type is the type
    of its value.
    """

    value: T

    @staticmethod
    def _amount(value: DiracValue) -> Decimal:
        """The number inside `value`, for the finite check and for comparing like with like."""
        if isinstance(value, Duration):
            return value.days
        if isinstance(value, Money):
            return value.amount
        return value

    def __post_init__(self) -> None:
        if not isinstance(self.value, Duration | Money | Rate):
            raise TypeError(f"a Dirac holds a Duration, Money or Rate, got {type(self.value)}")
        if not self._amount(self.value).is_finite():
            raise ValueError(f"a Dirac value must be finite, got {self.value}")

    @property
    def family(self) -> str:
        return FAMILY

    def cdf(self, x: T) -> float:
        """0.0 below the value and 1.0 at or above it.

        Raises `TypeError` for a different kind of value and `ValueError` for money in another
        currency.
        """
        if not isinstance(x, type(self.value)):
            raise TypeError(f"expected {type(self.value).__name__}, got {type(x).__name__}")
        if isinstance(self.value, Money) and isinstance(x, Money):
            return 1.0 if x >= self.value else 0.0
        return 1.0 if self._amount(x) >= self._amount(self.value) else 0.0

    def params(self) -> Mapping[str, Param]:
        return {"value": self.value}

    @classmethod
    def from_params(cls, params: Mapping[str, Param]) -> Dirac[DiracValue]:
        """Build a Dirac from `{"value": ...}`. Raises `ValueError` on anything else."""
        if set(params) != {"value"}:
            raise ValueError(f"dirac takes exactly one parameter, 'value'; got {sorted(params)}")
        value = params["value"]
        if not isinstance(value, Duration | Money | Rate):
            raise ValueError(f"dirac value must be a Duration, Money or Rate, got {type(value)}")
        # Not `Dirac[DiracValue](value)`: a subscripted call sets `__orig_class__`, which fails on
        # a frozen slots dataclass before Python 3.12.3.
        return Dirac(value)
