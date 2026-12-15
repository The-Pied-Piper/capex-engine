"""Forecast output: a spend distribution per period, stored as a plain quantile table."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from types import MappingProxyType

from capex_engine.domain.model.values import Money


@dataclass(frozen=True, slots=True)
class PeriodDistribution:
    """The distribution of spend over one period.

    `table` holds `(cumulative probability, amount)` points. Probabilities and amounts never
    decrease, and the first and last probability are 0 and 1, so every p has a quantile.
    Between points the distribution is interpolated linearly. Numerics builds the table;
    nothing here is an array.
    """

    start: date
    end: date
    table: tuple[tuple[float, Money], ...]
    expected: Money
    drivers: Mapping[str, Money]
    """Each event's expected share of the spend, by event id."""

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise ValueError("end must not be before start")
        if len(self.table) < 2:
            raise ValueError("table needs at least two points")
        if self.table[0][0] != 0.0 or self.table[-1][0] != 1.0:
            raise ValueError("table must start at probability 0 and end at probability 1")
        currency = self.table[0][1].currency
        for (p0, m0), (p1, m1) in zip(self.table, self.table[1:], strict=False):
            if p1 < p0 or m1.amount < m0.amount:
                raise ValueError("table probabilities and amounts must not decrease")
            if m1.currency != currency:
                raise ValueError("table amounts must share one currency")
        if self.expected.currency != currency:
            raise ValueError("expected must be in the currency of the table")
        if any(m.currency != currency for m in self.drivers.values()):
            raise ValueError("drivers must be in the currency of the table")
        object.__setattr__(self, "drivers", MappingProxyType(dict(self.drivers)))

    def quantile(self, p: float) -> Money:
        """The smallest amount with at least probability `p` of not being exceeded.

        Raises `ValueError` if `p` is outside [0, 1].
        """
        if not 0.0 <= p <= 1.0:
            raise ValueError(f"p must be between 0 and 1, got {p}")
        probs = [q for q, _ in self.table]
        i = bisect_left(probs, p)
        p1, m1 = self.table[i]
        if i == 0 or p1 == p:
            return m1
        p0, m0 = self.table[i - 1]
        share = Decimal((p - p0) / (p1 - p0))
        return Money(m0.amount + (m1.amount - m0.amount) * share, m0.currency)

    def cdf(self, x: Money) -> float:
        """The probability that spend is at most `x`."""
        if x.currency != self.table[0][1].currency:
            raise ValueError(f"cannot mix currencies: {x.currency} and {self.table[0][1].currency}")
        amounts = [m.amount for _, m in self.table]
        i = bisect_right(amounts, x.amount) - 1
        if i < 0:
            return 0.0
        if i == len(self.table) - 1:
            return 1.0
        (p0, m0), (p1, m1) = self.table[i], self.table[i + 1]
        share = (x.amount - m0.amount) / (m1.amount - m0.amount)
        return p0 + float(share) * (p1 - p0)


@dataclass(frozen=True, slots=True)
class ReserveForecast:
    """The forecast: spend distributions per reporting period and cumulatively."""

    per_period: tuple[PeriodDistribution, ...]
    """Spend within each period."""
    cumulative: tuple[PeriodDistribution, ...]
    """Spend from the start to the end of each period."""
