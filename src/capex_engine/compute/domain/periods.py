"""The time side of a request: the time grid and the reporting periods laid on it."""

from __future__ import annotations

import calendar
import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.requests import ReportPeriod, StageSettings, TimeStep

STEP_DAYS: dict[TimeStep, float] = {
    TimeStep.DAY: 1.0,
    TimeStep.WEEK: 7.0,
    TimeStep.MONTH: 365.25 / 12,
}
"""The length of one time step in days (a month step is a twelfth of a Julian year)."""

_MONTHS: dict[ReportPeriod, int] = {
    ReportPeriod.MONTH: 1,
    ReportPeriod.QUARTER: 3,
    ReportPeriod.YEAR: 12,
}


@dataclass(frozen=True, slots=True)
class Period:
    """One reporting period: its first and last date (inclusive) and the day, counted from
    the forecast start, at which it ends."""

    first: date
    last: date
    end_day: float


@dataclass(frozen=True, slots=True)
class Timeline:
    """The time grid of a request and its reporting periods.

    `ends` are the grid points where the periods end, `owner[j]` is the index in `ends` of the
    last end at or before period `j`, and `owned[j]` says whether period `j` has an end of its
    own (see `period_ends`).
    """

    step: float
    grid: Grid
    periods: tuple[Period, ...]
    ends: tuple[int, ...]
    owner: tuple[int, ...]
    owned: tuple[bool, ...]


def timeline(settings: StageSettings) -> Timeline:
    """The time grid of `settings.time_step` up to the horizon, and the periods on it."""
    step = STEP_DAYS[settings.time_step]
    whole = math.ceil(settings.horizon.days)  # the horizon is read as whole days, rounded up
    grid = Grid(Unit.TIME, step, math.ceil(whole / step - 1e-9) + 1)
    periods = make_periods(settings.start, whole, settings.report_period)
    ends, owner, owned = period_ends(periods, step, grid.size)
    return Timeline(step, grid, periods, tuple(ends), tuple(owner), tuple(owned))


def period_ends(
    periods: Sequence[Period], step: float, size: int
) -> tuple[list[int], list[int], list[bool]]:
    """Where each period ends on the time grid: `(ends, owner, owned)`.

    A period ends at the grid point nearest its end day, and the last one at the last point, so
    the whole horizon is counted. A period that would end on the same point as the one before
    (a short last period, or a month against a month-long step) has no grid point of its own:
    it is left out of `ends`, so it spends nothing and its cumulative spend is the earlier
    period's. `owner[j]` is the index in `ends` of the last end at or before period `j`, and
    `owned[j]` says whether period `j` has an end of its own.
    """
    ends: list[int] = []
    owner: list[int] = []
    owned: list[bool] = []
    for j, period in enumerate(periods):
        point = size - 1 if j == len(periods) - 1 else int(math.floor(period.end_day / step + 0.5))
        has_own = point > (ends[-1] if ends else -1)
        if has_own:
            ends.append(point)
        owner.append(len(ends) - 1)
        owned.append(has_own)
    return ends, owner, owned


def make_periods(start: date, whole: int, period: ReportPeriod) -> tuple[Period, ...]:
    """The reporting periods from `start` up to the horizon: whole calendar months, quarters or
    years counted from `start` (a start on the 31st gives the last day of shorter months), the
    last one cut short where the horizon ends. A horizon is cut at a whole day, rounded up."""
    months = _MONTHS[period]
    found: list[Period] = []
    try:
        last_day = start + timedelta(days=whole - 1)  # the horizon's last date, kept in range
        while not found or found[-1].end_day < whole:
            first = _add_months(start, len(found) * months)
            try:
                following = _add_months(start, (len(found) + 1) * months)
                offset = (following - start).days
            except ValueError:  # past the last date: the horizon ends before it
                offset = whole
            if offset >= whole:
                found.append(Period(first, last_day, float(whole)))
            else:
                found.append(Period(first, following - timedelta(days=1), float(offset)))
    except OverflowError:
        raise ValueError("the horizon runs past the last date that can be represented") from None
    return tuple(found)


def _add_months(start: date, months: int) -> date:
    """`start` moved on by `months`, to the last day of a month that is too short."""
    year, month = divmod(start.year * 12 + start.month - 1 + months, 12)
    return date(year, month + 1, min(start.day, calendar.monthrange(year, month + 1)[1]))
