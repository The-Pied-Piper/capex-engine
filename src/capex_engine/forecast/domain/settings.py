"""Forecast settings: scope, output, economics and accuracy. None of these is an assumption."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from capex_engine.base.values import Currency, Duration, Money
from capex_engine.forecast.domain.enums import Period, Step, View

MAX_DATED_MONEY_POINTS = 1 << 22
"""The most `dated_money_points` allowed: as many points as the portfolio's own money grid."""

_STEP_DAYS = {Step.DAY: 1.0, Step.WEEK: 7.0, Step.MONTH: 365.25 / 12}
"""The length of one time step in days (a month step is a twelfth of a Julian year)."""


@dataclass(frozen=True, slots=True)
class ForecastSettings:
    """What to forecast and how finely to compute it."""

    start: date
    horizon: Duration
    currency: Currency
    report_period: Period = Period.YEAR
    views: frozenset[View] = frozenset({View.PER_PERIOD, View.CUMULATIVE})
    time_step: Step = Step.DAY
    money_step: Money | None = None
    """Size of one money grid cell; `None` lets the numerics choose."""
    tail_tolerance: float = 1e-9
    """Probability mass the calculation may cut off in the tails."""
    inflation_points: int = 16
    """Quadrature points used to integrate the shared (inflation) assumptions."""
    tail_trim: float | None = None
    """Probability cut from each end of every spend window before windows are convolved. `None`
    (the default) cuts `min(tail_tolerance * 1e-3, 1e-12)`; 0 cuts only what is exactly 0."""
    dated_money_points: int = 262_144
    """The most points of the private money grid the cumulative view priced by date puts one
    asset's biggest spend on. More is more accurate for long horizons and high rates (and costs
    time and memory only for those); fewer is faster, but reads quantiles off (high or low),
    and too few fails the forecast with an error that names this setting."""
    dated_bin_days: float = 365.25 / 4
    """The widest time bin, in days, of the recursion that prices the cumulative view by date
    (a quarter). Coarser bins blur the dates of replacements; finer ones cost time, about four
    times as much for each halving (one asset over 20 years at one day did not finish in
    8 minutes)."""

    def __post_init__(self) -> None:
        if self.horizon.days <= Decimal(0):
            raise ValueError("horizon must be longer than zero")
        try:  # the horizon is read as whole days, rounded up; its last day must be a date
            self.start + timedelta(
                days=int(self.horizon.days.to_integral_value("ROUND_CEILING")) - 1
            )
        except OverflowError:
            raise ValueError("horizon runs past the last date that can be represented") from None
        if not self.views:
            raise ValueError("views must name at least one view")
        if self.money_step is not None:
            if self.money_step.currency != self.currency:
                raise ValueError(
                    f"money_step is in {self.money_step.currency} but currency is {self.currency}"
                )
            if self.money_step.amount <= Decimal(0):
                raise ValueError("money_step must be positive")
        if not 0.0 < self.tail_tolerance < 1.0:
            raise ValueError("tail_tolerance must be between 0 and 1, exclusive")
        if getattr(self.inflation_points, "__index__", None) is None:
            raise ValueError(
                f"inflation_points must be a whole number, got {self.inflation_points!r}"
            )
        if self.inflation_points < 1:
            raise ValueError("inflation_points must be at least 1")
        if self.tail_trim is not None and not 0.0 <= self.tail_trim <= self.tail_tolerance:
            raise ValueError("tail_trim must be between 0 and tail_tolerance, inclusive")
        if getattr(self.dated_money_points, "__index__", None) is None:
            raise ValueError(
                f"dated_money_points must be a whole number, got {self.dated_money_points!r}"
            )
        if not 2 <= self.dated_money_points <= MAX_DATED_MONEY_POINTS:
            raise ValueError(f"dated_money_points must be from 2 to {MAX_DATED_MONEY_POINTS}")
        if not _STEP_DAYS[Step(self.time_step)] <= self.dated_bin_days < float("inf"):
            raise ValueError(
                f"dated_bin_days must be at least one time step "
                f"({_STEP_DAYS[Step(self.time_step)]:g} days at time_step {self.time_step}) "
                "and finite"
            )
