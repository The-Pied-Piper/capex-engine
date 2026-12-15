"""Value types: money, rates and durations. Pure Python; money and rates are `Decimal`."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from types import MappingProxyType
from typing import ClassVar

type CategoryId = str

DAYS_PER_YEAR = Decimal("365.25")
"""Length of a year used to convert a `Duration` to and from years (the Julian year)."""


@dataclass(frozen=True, slots=True)
class Currency:
    """A supported currency, named by its ISO 4217 code such as "USD".

    Any other code is rejected, so a `Currency` that exists is always supported.
    """

    SUPPORTED: ClassVar[Mapping[str, int]] = MappingProxyType(
        {
            "USD": 2,
            "CAD": 2,
            "EUR": 2,
            "GBP": 2,
            "AUD": 2,
            "CHF": 2,
            "JPY": 0,
            "CNY": 2,
        }
    )
    """The supported ISO 4217 codes, each with its number of decimal places."""

    code: str

    def __post_init__(self) -> None:
        if self.code not in self.SUPPORTED:
            supported = ", ".join(self.SUPPORTED)
            raise ValueError(f"unsupported currency {self.code!r}; supported: {supported}")

    @property
    def decimals(self) -> int:
        """Decimal places of the currency's smallest unit (2 for cents, 0 for yen)."""
        return self.SUPPORTED[self.code]

    def __str__(self) -> str:
        return self.code


class Rate(Decimal):
    """A rate per year as a `Decimal`: `Rate("0.02")` is 2% a year."""

    __slots__ = ()


@dataclass(frozen=True, slots=True)
class Money:
    """An amount of money in one currency.

    The amount keeps full precision through arithmetic. It is rounded to cents only when
    `rounded()` is called, which is for output.
    """

    amount: Decimal
    currency: Currency

    def _same_currency(self, other: Money) -> None:
        if self.currency != other.currency:
            raise ValueError(f"cannot mix currencies: {self.currency} and {other.currency}")

    def __add__(self, other: Money) -> Money:
        self._same_currency(other)
        return Money(self.amount + other.amount, self.currency)

    def __sub__(self, other: Money) -> Money:
        self._same_currency(other)
        return Money(self.amount - other.amount, self.currency)

    def __neg__(self) -> Money:
        return Money(-self.amount, self.currency)

    def __mul__(self, factor: Decimal | int) -> Money:
        if not isinstance(factor, Decimal | int):
            return NotImplemented
        return Money(self.amount * factor, self.currency)

    __rmul__ = __mul__

    def __truediv__(self, divisor: Decimal | int) -> Money:
        return Money(self.amount / divisor, self.currency)

    def __lt__(self, other: Money) -> bool:
        if not isinstance(other, Money):
            return NotImplemented
        self._same_currency(other)
        return self.amount < other.amount

    def __le__(self, other: Money) -> bool:
        if not isinstance(other, Money):
            return NotImplemented
        self._same_currency(other)
        return self.amount <= other.amount

    def __gt__(self, other: Money) -> bool:
        if not isinstance(other, Money):
            return NotImplemented
        self._same_currency(other)
        return self.amount > other.amount

    def __ge__(self, other: Money) -> bool:
        if not isinstance(other, Money):
            return NotImplemented
        self._same_currency(other)
        return self.amount >= other.amount

    def rounded(self) -> Money:
        """The same money rounded to the currency's smallest unit (half to even).

        That is cents for USD and whole yen for JPY. Call this for output only.
        """
        unit = Decimal(1).scaleb(-self.currency.decimals)
        return Money(self.amount.quantize(unit, rounding=ROUND_HALF_EVEN), self.currency)


@dataclass(frozen=True, slots=True)
class Duration:
    """A length of time, held as a number of days."""

    days: Decimal

    @classmethod
    def from_years(cls, years: Decimal | int) -> Duration:
        return cls(Decimal(years) * DAYS_PER_YEAR)

    @property
    def years(self) -> Decimal:
        return self.days / DAYS_PER_YEAR
