"""Value types: money, rates and durations. Pure Python; money and rates are `Decimal`."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal

type Currency = str
"""An ISO 4217 code such as "USD": three uppercase letters."""

type CategoryId = str

DAYS_PER_YEAR = Decimal("365.25")
"""Length of a year used to convert a `Duration` to and from years (the Julian year)."""

_CENT = Decimal("0.01")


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

    def __post_init__(self) -> None:
        code = self.currency
        if not (len(code) == 3 and code.isascii() and code.isalpha() and code.isupper()):
            raise ValueError(f"currency must be a 3-letter uppercase ISO 4217 code: {code!r}")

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
        return Money(self.amount * factor, self.currency)

    __rmul__ = __mul__

    def __truediv__(self, divisor: Decimal | int) -> Money:
        return Money(self.amount / divisor, self.currency)

    def __lt__(self, other: Money) -> bool:
        self._same_currency(other)
        return self.amount < other.amount

    def __le__(self, other: Money) -> bool:
        self._same_currency(other)
        return self.amount <= other.amount

    def __gt__(self, other: Money) -> bool:
        self._same_currency(other)
        return self.amount > other.amount

    def __ge__(self, other: Money) -> bool:
        self._same_currency(other)
        return self.amount >= other.amount

    def rounded(self) -> Money:
        """The same money rounded to cents (half to even). Call this for output only."""
        return Money(self.amount.quantize(_CENT, rounding=ROUND_HALF_EVEN), self.currency)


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
