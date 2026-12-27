"""The forecast pipeline: `forecast()` runs steps 1 to 6 and rolls the result up to the report
period, as plain Python.
"""

from __future__ import annotations

import calendar
import dataclasses
import math
from collections.abc import Iterator, Sequence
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
from capex_engine.domain.numerics.dated import (
    MONEY_POINTS,
    BinnedLifetimes,
    bin_lifetimes,
    bin_width,
    dated_cumulative,
    is_narrow,
)
from capex_engine.domain.numerics.discretiser import Lifetimes, discretise_lifetimes
from capex_engine.domain.numerics.dollars import (
    PeriodSpend,
    SpendBound,
    asset_spend_by_period,
    money_grid,
    spend_bound,
)
from capex_engine.domain.numerics.grid import Grid, Unit
from capex_engine.domain.numerics.kernel import Kernel, KernelRegistry
from capex_engine.domain.numerics.pmf import Pmf
from capex_engine.domain.numerics.portfolio import PortfolioSpend, convolve_windows
from capex_engine.domain.numerics.quadrature import (
    Scenario,
    factor_bounds,
    inflation_factors,
    inflation_scenarios,
    period_factors,
    scale_window,
)
from capex_engine.domain.numerics.renewal import ReplacementCounts, replacement_counts
from capex_engine.domain.numerics.window import SpendWindow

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

_TRIM = 1e-3
"""The probability cut from each end of every event's spend before the spends are convolved, when
`settings.tail_trim` is `None`: `min(tail_tolerance * _TRIM, _MAX_TRIM)`."""

_MAX_TRIM = 1e-12
"""The most that is cut, however large `tail_tolerance` is."""

_BIN_DAYS = 365.25 / 4
"""The widest time bin of the recursion that prices by date (`dated.py`): a quarter."""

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
    with one id, a `settings.tail_trim` too large for the portfolio (above today's rule and with
    `6 * tail_trim * units` more than `tail_tolerance`), and for whatever the steps raise (a grid
    too big, a rate of -100%).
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
    usual = min(tolerance * _TRIM, _MAX_TRIM)
    trim = usual if settings.tail_trim is None else settings.tail_trim
    # a trim no bigger than today's rule is always allowed; a bigger one must keep its bound
    # (6 * trim * units) inside the tolerance
    if trim > usual and 6 * trim * sum(e.quantity for e in events) > tolerance:
        raise ValueError(
            f"tail_trim {trim} is too large for this portfolio: the probability it can cut, "
            f"6 * tail_trim * the number of units, must not pass tail_tolerance ({tolerance}); "
            "use a smaller tail_trim"
        )
    # the cumulative view is priced by date: it comes from `_blend_dated`, not from the counts
    by_count_views = settings.views - {View.CUMULATIVE}
    by_period = []
    for e, one, c in zip(events, lifetimes, counts, strict=True):
        cost_kernel: Kernel[Money] = kernels.get(e.cost.family)
        cost = cost_kernel.discretise(e.cost, money)
        by_period.append(asset_spend_by_period(one, c, cost, ends, tolerance, by_count_views, trim))
    portfolio_spend = (
        _blend_scenarios(
            events, by_period, counts, scenarios, time_grid, money, ends, settings, trim
        )
        if by_count_views
        else PortfolioSpend((), (), (), ())
    )
    if View.CUMULATIVE in settings.views:
        cumulative_pmfs, cumulative_shares = _blend_dated(
            events, lifetimes, counts, bounds, scenarios, time_grid, money, ends, settings,
            kernels, trim,
        )  # fmt: skip
        portfolio_spend = dataclasses.replace(
            portfolio_spend, cumulative=cumulative_pmfs, cumulative_drivers=cumulative_shares
        )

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
    by_period: Sequence[Iterator[PeriodSpend]],
    counts: Sequence[ReplacementCounts],
    scenarios: Sequence[Scenario],
    time_grid: Grid,
    money: Grid,
    ends: Sequence[int],
    settings: ForecastSettings,
    trim: float,
) -> PortfolioSpend:
    """Steps 4 to 6, one reporting period and one scenario at a time. Each event's spend for a
    period is built (step 3, `by_period`), scaled by the scenario's inflation, convolved with the
    other events' and added into the period's blend by the scenario's weight, and then let go,
    so the memory holds one period's spends of the events (as windows of the money grid), not
    every period's and every scenario's. The result is what `combine_spend` gives for every
    scenario's `inflate_spend` of `asset_spend` (up to `trim`, architecture.md step 3).

    Only the per-period view is built here: the cumulative view is `_blend_dated`'s."""
    quantities = [e.quantity for e in events]
    tolerance = settings.tail_tolerance
    size = money.size
    if View.PER_PERIOD not in settings.views:
        return PortfolioSpend((), (), (), ())
    # the factor that scales each event's spend in each period, for each scenario
    factors = [
        [
            period_factors(
                c,
                inflation_factors(
                    scenario.rate(e.category), time_grid, e.cost_as_of, settings.start
                ),
                ends,
            )[0]
            for e, c in zip(events, counts, strict=True)
        ]
        for scenario in scenarios
    ]
    totals: list[NDArray[np.float64]] = []
    shares: list[tuple[float, ...]] = []
    for j in range(len(ends)):
        built = [w for w in (next(spends).per_period for spends in by_period) if w is not None]
        total = np.zeros(size)
        mean = np.zeros(len(events))
        for s, scenario in enumerate(scenarios):
            scaled = [
                scale_window(window, factors[s][i][j], size, tolerance)
                for i, window in enumerate(built)
            ]
            joined = convolve_windows(scaled, quantities, size, trim)
            total[joined.start : joined.start + joined.probabilities.size] += (
                scenario.weight * joined.probabilities
            )
            mean += scenario.weight * np.array([w.mean_index() for w in scaled])
        totals.append(total)
        shares.append(
            tuple(float(m * q * money.step) for m, q in zip(mean, quantities, strict=True))
        )

    # the weights add up to 1 to rounding, so a total can pass 1 by a hair; each total is let go
    # as its `Pmf` (a copy) is made, so the two are never all in memory together
    found = []
    totals.reverse()
    while totals:
        t = totals.pop()
        found.append(Pmf(money, np.clip(t / max(1.0, float(t.sum())), 0.0, 1.0)))
    return PortfolioSpend(
        per_period=tuple(found), cumulative=(), drivers=tuple(shares), cumulative_drivers=()
    )


@dataclass(frozen=True, slots=True)
class _DatedEvent:
    """What `_blend_dated` prepares once for an event: its binned lifetimes and its cost on the
    private money grid (`private` points, `ratio` fine steps to a private one), or, for a
    certain lifetime, its cumulative spend built by count (`by_count`, one window per period end).
    """

    binned: BinnedLifetimes | None
    cost: SpendWindow
    private: int
    ratio: float
    room: int  # the points of the portfolio's grid that one unit of the event may use
    loss: float
    by_count: list[SpendWindow | None] | None
    mean: NDArray[np.float64]  # the mean spend at each period end without inflation, in steps


def _onto(window: SpendWindow, ratio: float, size: int, room: int) -> SpendWindow:
    """A window of an event's private money grid on the portfolio's grid of `size` points, cut at
    the `room` points that the grid leaves one unit of the event (its biggest spend, as the grid
    was sized): a private step covers several of the grid's, so the window can end above that,
    into the room of the other events, and the sum of them would pass the grid's end and be
    dropped. The bins can also place a replacement more than step 2 counted, which the room may
    not hold. What the window lacks of 1 (past the room, or the tail that `dated_cumulative` left
    out, up to `tail_tolerance` for each replacement counted) is kept on its last point, so that
    the mean of many units does not fall short (that point reads as the most the room holds)."""
    size = min(size, room)
    scaled = scale_window(window, ratio, size, 1.0) if ratio > 1.0 else window
    lost = 1.0 - scaled.total
    if scaled.start + scaled.probabilities.size > size:  # the private grid is the grid's size
        scaled = SpendWindow(scaled.start, scaled.probabilities[: size - scaled.start])
        lost = 1.0 - scaled.total
    if lost <= 1e-11:  # rounding noise
        return scaled
    top = np.zeros(size - scaled.start)
    top[: scaled.probabilities.size] = scaled.probabilities
    top[-1] += lost
    return SpendWindow(scaled.start, top)


def _matched(window: SpendWindow, mean: float) -> SpendWindow:
    """`window` with its probabilities tilted, each by `exp(lambda * amount)` and then divided so
    that the total is what it was, to the `lambda` that gives it the mean `mean` (in grid steps).

    The bins move the mean of a spend priced by date a little, in the
    probability of one more replacement or one fewer, not in the amount of any: a tilt corrects
    that where it is (a window of a few atoms stays a few atoms; scaling the amounts would split
    every atom over two grid points). `lambda` is found by Newton's method, for which the mean
    of a tilt rises with `lambda`. A window that cannot reach `mean` (all on one point, or `mean`
    outside its range) is left as it is."""
    probabilities = window.probabilities
    total = float(probabilities.sum())
    amounts = window.start + np.arange(probabilities.size, dtype=np.float64)
    goal = mean / total if total > 0.0 else 0.0
    centre = float(np.dot(probabilities, amounts)) / total if total > 0.0 else 0.0
    if total <= 0.0 or goal <= 0.0 or abs(goal - centre) <= 1e-12 * goal:
        return window
    if not float(amounts[0]) < goal < float(amounts[-1]):
        return window
    shifted = amounts - centre
    rate = 0.0
    for _ in range(50):
        weights = probabilities * np.exp(np.clip(rate * shifted, -700.0, 700.0))
        norm = float(weights.sum())
        found = float(np.dot(weights, shifted)) / norm  # the mean, from `centre`
        gap = (goal - centre) - found
        if abs(gap) <= 1e-12 * goal:
            return SpendWindow(window.start, weights * (total / norm))
        spread = float(np.dot(weights, (shifted - found) ** 2)) / norm
        if spread <= 0.0:
            return window
        rate += gap / spread
    return window


def _blend_dated(
    events: Sequence[CapexEvent],
    lifetimes: Sequence[Lifetimes],
    counts: Sequence[ReplacementCounts],
    bounds: Sequence[SpendBound],
    scenarios: Sequence[Scenario],
    time_grid: Grid,
    money: Grid,
    ends: Sequence[int],
    settings: ForecastSettings,
    kernels: KernelRegistry,
    trim: float,
) -> tuple[tuple[Pmf, ...], tuple[tuple[float, ...], ...]]:
    """The cumulative view priced by date (`dated.py`): the cumulative
    spend of every period end, blended over the scenarios, and each event's expected share.

    One scenario at a time: each event's cumulative spends at all the period ends are found
    (on a money grid of its own, then resampled onto `money`), convolved over the events and
    added into the period's blend by the scenario's weight, and let go."""
    tolerance = settings.tail_tolerance
    size = money.size
    quantities = [e.quantity for e in events]
    widest = max(1, round(_BIN_DAYS / _STEP_DAYS[settings.time_step]))
    # what is the same in every scenario, found once for each event
    prepared: list[_DatedEvent] = []
    for e, one, c, bound in zip(events, lifetimes, counts, bounds, strict=True):
        cost = kernels.get(e.cost.family).discretise(e.cost, money)
        binned = None if is_narrow(one) else bin_lifetimes(one, bin_width(one, widest))
        if binned is None:
            # A lifetime that is certain has no gap to close (one factor is exact for it), and
            # one that ends on the first point of the grid too often cannot be binned: both are
            # priced by count.
            by_count = [
                period.cumulative
                for period in asset_spend_by_period(
                    one, c, cost, ends, tolerance, frozenset({View.CUMULATIVE}), trim
                )
            ]
            none = SpendWindow(0, np.ones(1))
            prepared.append(
                _DatedEvent(None, none, 0, 1.0, size, 0.0, by_count, np.zeros(len(ends)))
            )
            continue
        # The spends found on the way are priced from the start, so the biggest factor is that
        # of a cost dated at the start as well as the bound's; and the bins can fit one more
        # replacement than step 2 counted.
        pure_largest = factor_bounds(
            (s.rate(e.category) for s in scenarios), time_grid, settings.start, settings.start
        )[1]
        replacements = max(1, c.at_least.shape[0]) + 2
        fine = (
            math.ceil(bound.max_cost / money.step)
            * replacements
            * max(bound.inflation, pure_largest)
        )
        ratio = max(1.0, math.ceil(fine / MONEY_POINTS))  # fine steps in a private step
        private = math.ceil(fine / ratio) + 2
        cost_window = SpendWindow.of(cost)
        coarse_cost = (
            scale_window(cost_window, 1.0 / ratio, private, 1.0) if ratio > 1.0 else cost_window
        )
        loss = tolerance * replacements + 1e-12
        # what the money grid leaves one unit of this event: step 3's room, per unit
        room = (
            math.ceil(math.ceil(bound.max_cost / money.step) * bound.inflation)
            * (bound.replacements // e.quantity)
            + 1
        )
        # the mean is exact by count (step 2's expected number of replacements by each period
        # end, times the cost's mean): the windows found by date are brought to it
        mean = SpendWindow.of(cost).mean_index() * c.at_least.sum(axis=0)[np.asarray(ends)]
        prepared.append(_DatedEvent(binned, coarse_cost, private, ratio, room, loss, None, mean))
    totals = [np.zeros(size) for _ in ends]
    shares = [np.zeros(len(events)) for _ in ends]
    for scenario in scenarios:
        spends: list[list[SpendWindow]] = []
        for e, one, c, ready in zip(events, lifetimes, counts, prepared, strict=True):
            rate = scenario.rate(e.category)
            own = inflation_factors(rate, time_grid, e.cost_as_of, settings.start)
            if ready.by_count is not None:
                factors = period_factors(c, own, ends)[1]
                spends.append(
                    [
                        scale_window(w, f, size, tolerance)
                        for w, f in zip(ready.by_count, factors, strict=True)
                        if w is not None
                    ]
                )
                continue
            assert ready.binned is not None
            pure = inflation_factors(rate, time_grid, settings.start, settings.start)
            windows = dated_cumulative(
                ready.binned,
                ready.binned.mean_factors(one.first.probabilities, own),
                ready.binned.mean_factors(one.later.probabilities, pure),
                ready.cost,
                ready.private,
                ends,
                ready.loss,
                trim,
            )
            exact = ready.mean * np.asarray(period_factors(c, own, ends)[1])
            spends.append(
                [
                    _matched(_onto(w, ready.ratio, size, ready.room), m)
                    for w, m in zip(windows, exact, strict=True)
                ]
            )
        for j in range(len(ends)):
            joined = convolve_windows([per_end[j] for per_end in spends], quantities, size, trim)
            totals[j][joined.start : joined.start + joined.probabilities.size] += (
                scenario.weight * joined.probabilities
            )
            shares[j] += scenario.weight * np.array([per_end[j].mean_index() for per_end in spends])
    pmfs = tuple(Pmf(money, np.clip(t / max(1.0, float(t.sum())), 0.0, 1.0)) for t in totals)
    drivers = tuple(
        tuple(float(m * q * money.step) for m, q in zip(row, quantities, strict=True))
        for row in shares
    )
    return pmfs, drivers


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
