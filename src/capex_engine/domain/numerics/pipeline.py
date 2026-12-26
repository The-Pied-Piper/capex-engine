"""The forecast pipeline: `forecast()` runs steps 1 to 6 and rolls the result up to the report
period, as plain Python.
"""

from __future__ import annotations

import calendar
import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

import numpy as np
from numpy.typing import NDArray

from capex_engine.domain.model import (
    CapexEvent,
    Currency,
    ForecastSettings,
    Money,
    Period,
    PeriodDistribution,
    Portfolio,
    ReserveForecast,
    Step,
    View,
)
from capex_engine.domain.numerics.discretiser import discretise_lifetimes
from capex_engine.domain.numerics.dollars import (
    AssetSpend,
    SpendBound,
    asset_spend,
    money_grid,
    spend_bound,
)
from capex_engine.domain.numerics.grid import Grid, Unit
from capex_engine.domain.numerics.kernel import Kernel, KernelRegistry
from capex_engine.domain.numerics.pmf import Pmf
from capex_engine.domain.numerics.portfolio import PortfolioSpend, ScenarioSpend, combine_spend
from capex_engine.domain.numerics.quadrature import (
    Scenario,
    factor_bounds,
    inflate_spend,
    inflation_factors,
    inflation_scenarios,
)
from capex_engine.domain.numerics.renewal import ReplacementCounts, replacement_counts

_STEP_DAYS: dict[Step, float] = {Step.DAY: 1.0, Step.WEEK: 7.0, Step.MONTH: 365.25 / 12}
"""The length of one time step in days (a month step is a twelfth of a Julian year)."""

_NOISE = 1e-10
"""The probability cut from each end of a spend when the ends of its quantile table are chosen,
for a small portfolio. FFT rounding leaves noise in the far ends of a spend that grows with the
number of replacements convolved, units included: measured up to about 1.3e-13 for each
replacement (3,000 units replaced three times each, beside a dearer event, leave 1.2e-9). The cut
is `max(_NOISE, _NOISE_PER_REPLACEMENT * replacements)`, with `replacements` the most
replacements counted, times the quantity, summed over the events."""

_NOISE_PER_REPLACEMENT = 2e-13

_MONTHS: dict[Period, int] = {Period.MONTH: 1, Period.QUARTER: 3, Period.YEAR: 12}

_TAIL_LEVELS = [m * 10.0**-k for k in range(3, 10) for m in (1, 2, 5)]
_LEVELS = np.unique(
    np.concatenate((np.linspace(0.0, 1.0, 1001), 1.0 - np.array(_TAIL_LEVELS, dtype=np.float64)))
)
"""The cumulative probabilities a quantile table is read at: every 0.1%, and finer in the upper
tail (99.9%, 99.95%, 99.98%, 99.99% and so on to 1 - 1e-9), where reserves are read."""


@dataclass(frozen=True, slots=True)
class _Period:
    """One reporting period: its first and last date (inclusive) and the day, counted from
    the forecast start, at which it ends."""

    first: date
    last: date
    end_day: float


def forecast(
    portfolio: Portfolio, settings: ForecastSettings, kernels: KernelRegistry
) -> ReserveForecast:
    """The spend distribution of `portfolio` per reporting period and cumulatively.

    Runs the six steps of architecture.md ("How the calculation works") on the time grid of
    `settings.time_step`, and rolls the results up to `settings.report_period`. Only the
    `settings.views` are built. Every field of the result is plain Python: no array escapes.

    Identical units (`quantity`) share one computation of steps 1 to 4: `replacement_counts` is
    called once per event. `ValueError` is raised for a portfolio without events, two events
    with one id, and for whatever the steps raise (a grid too big, a rate of -100%).
    """
    events = portfolio.events
    if not events:
        raise ValueError("the portfolio has no events")
    ids = [event.id for event in events]
    if len(set(ids)) != len(ids):
        raise ValueError("event ids must be unique")
    tolerance = settings.tail_tolerance
    step = _STEP_DAYS[settings.time_step]
    for e in events:
        for value in e.cost.params().values():
            if isinstance(value, Money) and value.currency != settings.currency:
                raise ValueError(
                    f"event {e.id!r} has a cost in {value.currency} but the forecast is in "
                    f"{settings.currency}"
                )
    whole = math.ceil(settings.horizon.days)  # the horizon is read as whole days, rounded up
    time_grid = Grid(Unit.TIME, step, math.ceil(whole / step - 1e-9) + 1)
    periods = _periods(settings.start, whole, settings.report_period)
    ends, owner, owned = _period_ends(periods, step, time_grid.size)

    lifetimes = [
        discretise_lifetimes(e.lifetime, e.current_age, kernels, time_grid, tolerance)
        for e in events
    ]
    counts = [replacement_counts(one, tolerance) for one in lifetimes]
    scenarios = inflation_scenarios(
        portfolio.inflation,
        {e.category for e in events},
        kernels,
        settings.inflation_points,
        tolerance,
    )
    bounds = [
        _inflated_bound(
            spend_bound(e.cost, c, e.quantity, kernels, tolerance),
            e,
            scenarios,
            time_grid,
            settings,
        )
        for e, c in zip(events, counts, strict=True)
    ]
    money = money_grid(bounds, settings.money_step, settings.currency)
    spends: list[AssetSpend] = []
    for e, one, c in zip(events, lifetimes, counts, strict=True):
        cost_kernel: Kernel[Money] = kernels.get(e.cost.family)
        cost = cost_kernel.discretise(e.cost, money)
        spends.append(asset_spend(one, c, cost, ends, tolerance, settings.views))
    portfolio_spend = _blend_scenarios(events, spends, counts, scenarios, time_grid, ends, settings)

    currency = settings.currency
    replacements = sum(b.replacements for b in bounds)  # counted for every unit
    noise = max(_NOISE, _NOISE_PER_REPLACEMENT * replacements)
    per_period: tuple[PeriodDistribution, ...] = ()
    cumulative: tuple[PeriodDistribution, ...] = ()
    if View.PER_PERIOD in settings.views:
        nothing = Pmf(money, np.eye(1, money.size)[0])  # a period with no grid point of its own
        per_period = tuple(
            _distribution(period.first, period, pmf, row, ids, currency, noise)
            for period, pmf, row in (
                (
                    period,
                    portfolio_spend.per_period[k] if has_own else nothing,
                    portfolio_spend.drivers[k] if has_own else (0.0,) * len(ids),
                )
                for period, k, has_own in zip(periods, owner, owned, strict=True)
            )
        )
    if View.CUMULATIVE in settings.views:
        cumulative = tuple(
            _distribution(
                settings.start,
                period,
                portfolio_spend.cumulative[k],
                portfolio_spend.cumulative_drivers[k],
                ids,
                currency,
                noise,
            )
            for period, k in zip(periods, owner, strict=True)
        )
    return ReserveForecast(per_period=per_period, cumulative=cumulative)


def _inflated_bound(
    bound: SpendBound,
    event: CapexEvent,
    scenarios: Sequence[Scenario],
    time_grid: Grid,
    settings: ForecastSettings,
) -> SpendBound:
    """Step 4, sizing: the bound with room for the largest inflation of any scenario."""
    smallest, largest = factor_bounds(
        (s.rate(event.category) for s in scenarios), time_grid, event.cost_as_of, settings.start
    )
    return bound.inflated(smallest, largest)


def _blend_scenarios(
    events: Sequence[CapexEvent],
    spends: Sequence[AssetSpend],
    counts: Sequence[ReplacementCounts],
    scenarios: Sequence[Scenario],
    time_grid: Grid,
    ends: Sequence[int],
    settings: ForecastSettings,
) -> PortfolioSpend:
    """Steps 4 to 6, one scenario at a time: each scenario's inflated spends are combined on
    their own (`combine_spend` with that one scenario) and added into the blend by weight, then
    let go, so the memory holds one scenario's inflated spends, not all of them. The result is
    what `combine_spend` gives for all the scenarios at once (it blends by the same weights)."""
    quantities = [e.quantity for e in events]
    blended: PortfolioSpend | None = None
    per_period: list[NDArray[np.float64]] = []
    cumulative: list[NDArray[np.float64]] = []
    drivers: list[NDArray[np.float64]] = []
    cumulative_drivers: list[NDArray[np.float64]] = []
    for scenario in scenarios:
        one = combine_spend(
            [_inflate(events, spends, counts, scenario, time_grid, ends, settings)], quantities
        )
        weight = scenario.weight
        for total, built in ((per_period, one.per_period), (cumulative, one.cumulative)):
            for j, pmf in enumerate(built):
                if j == len(total):
                    total.append(np.zeros(pmf.grid.size))
                total[j] += weight * pmf.probabilities
        for total, rows in ((drivers, one.drivers), (cumulative_drivers, one.cumulative_drivers)):
            for j, row in enumerate(rows):
                if j == len(total):
                    total.append(np.zeros(len(row)))
                total[j] += weight * np.array(row)
        blended = one
    assert blended is not None  # `inflation_scenarios` gives at least one scenario
    grid = (blended.per_period or blended.cumulative)[0].grid

    def pmfs(totals: list[NDArray[np.float64]]) -> tuple[Pmf, ...]:
        # the weights add up to 1 to rounding, so a total can pass 1 by a hair
        return tuple(Pmf(grid, np.clip(t / max(1.0, float(t.sum())), 0.0, 1.0)) for t in totals)

    return PortfolioSpend(
        per_period=pmfs(per_period),
        cumulative=pmfs(cumulative),
        drivers=tuple(tuple(float(x) for x in row) for row in drivers),
        cumulative_drivers=tuple(tuple(float(x) for x in row) for row in cumulative_drivers),
    )


def _inflate(
    events: Sequence[CapexEvent],
    spends: Sequence[AssetSpend],
    counts: Sequence[ReplacementCounts],
    scenario: Scenario,
    time_grid: Grid,
    ends: Sequence[int],
    settings: ForecastSettings,
) -> ScenarioSpend:
    """Step 4, scaling: each event's spend in one scenario, with weight 1 (the caller applies the
    scenario's weight). Pricing a replacement at its own date (issue #80) would change this
    function and `_inflated_bound`, and what `forecast()` passes them."""
    return ScenarioSpend(
        1.0,
        tuple(
            inflate_spend(
                spend,
                event_counts,
                inflation_factors(
                    scenario.rate(event.category), time_grid, event.cost_as_of, settings.start
                ),
                ends,
                settings.tail_tolerance,
            )
            for event, spend, event_counts in zip(events, spends, counts, strict=True)
        ),
    )


def _period_ends(
    periods: Sequence[_Period], step: float, size: int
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


def _periods(start: date, whole: int, period: Period) -> tuple[_Period, ...]:
    """The reporting periods from `start` up to the horizon: whole calendar months, quarters or
    years counted from `start` (a start on the 31st gives the last day of shorter months), the
    last one cut short where the horizon ends. A horizon is cut at a whole day, rounded up."""
    months = _MONTHS[period]
    found: list[_Period] = []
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
                found.append(_Period(first, last_day, float(whole)))
            else:
                found.append(_Period(first, following - timedelta(days=1), float(offset)))
    except OverflowError:
        raise ValueError("the horizon runs past the last date that can be represented") from None
    return tuple(found)


def _add_months(start: date, months: int) -> date:
    """`start` moved on by `months`, to the last day of a month that is too short."""
    year, month = divmod(start.year * 12 + start.month - 1 + months, 12)
    return date(year, month + 1, min(start.day, calendar.monthrange(year, month + 1)[1]))


def _distribution(
    first: date,
    period: _Period,
    pmf: Pmf,
    drivers: Sequence[float],
    ids: Sequence[str],
    currency: Currency,
    noise: float = _NOISE,
) -> PeriodDistribution:
    """A spend `Pmf` as a plain quantile table, with its expectation and each event's share."""
    grid = pmf.grid
    probabilities = pmf.probabilities
    # the table ends are where the spend starts and stops mattering: cut `noise` of probability
    # from each end, not a floor per grid point, which would drop a long thin tail point by point
    support = np.flatnonzero(
        (np.cumsum(probabilities) > noise) & (np.cumsum(probabilities[::-1])[::-1] > noise)
    )
    if support.size == 0:
        support = np.flatnonzero(probabilities)
    cumulative = np.cumsum(probabilities) / pmf.total  # the cost tail left off the grid is cut
    at = np.clip(np.searchsorted(cumulative, _LEVELS, side="left"), support[0], support[-1])
    amounts = {int(i): _money(grid.start + grid.step * int(i), currency) for i in np.unique(at)}
    table = tuple(
        (float(p), amounts[int(i)]) for p, i in zip(_LEVELS.tolist(), at.tolist(), strict=True)
    )
    return PeriodDistribution(
        start=first,
        end=period.last,
        table=table,
        expected=_money(float(np.dot(probabilities, grid.points())), currency),
        drivers={
            id_: _money(float(share), currency) for id_, share in zip(ids, drivers, strict=True)
        },
    )


def _money(units: float, currency: Currency) -> Money:
    """`units` of the currency's smallest unit (cents, whole yen) as `Money`, to 12 significant
    digits: the FFTs leave rounding noise below that (1000.0000000000001 for a certain 1000)."""
    return Money(Decimal(f"{units:.12g}").scaleb(-currency.decimals), currency)
