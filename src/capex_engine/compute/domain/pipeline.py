"""The three stages of a forecast, each an entry function over a compute request.

Stage 0 (`size_grids`) sizes the grids from every asset and the inflation. Stage 1
(`price_assets`) prices a bundle of assets at one inflation point and returns what the compute
side keeps. Stage 2 (`total_report_date`) totals one report period and view from the stage 1
results it names and returns a plain quantile table. The steps inside are those of
architecture.md ("How the calculation works"). Plain Python in and out: no array escapes.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import numpy as np
from numpy.typing import NDArray

from capex_engine.base.values import Currency, Money
from capex_engine.compute.domain.dated import (
    BinnedLifetimes,
    bin_lifetimes,
    bin_width,
    dated_cumulative,
    is_narrow,
)
from capex_engine.compute.domain.discretiser import Lifetimes, discretise_lifetimes
from capex_engine.compute.domain.dollars import (
    PeriodSpend,
    SpendBound,
    asset_spend_by_period,
    money_grid,
    spend_bound,
)
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.kernel import Kernel, KernelRegistry
from capex_engine.compute.domain.periods import Period, Timeline, timeline
from capex_engine.compute.domain.pmf import Pmf
from capex_engine.compute.domain.portfolio import convolve_windows
from capex_engine.compute.domain.quadrature import (
    Scenario,
    factor_bounds,
    inflation_factors,
    inflation_scenarios,
    period_factors,
    scale_window,
)
from capex_engine.compute.domain.renewal import ReplacementCounts, replacement_counts
from capex_engine.compute.domain.requests import (
    STEP_DAYS,
    AssetRequest,
    Stage0Request,
    Stage1Part,
    Stage1Request,
    Stage2Request,
    StageSettings,
    View,
)
from capex_engine.compute.domain.results import (
    AssetFactors,
    GridDescription,
    InflationPoint,
    MoneyGrid,
    PeriodTable,
)
from capex_engine.compute.domain.stage_output import Stage1Output
from capex_engine.compute.domain.window import SpendWindow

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

_TAIL_LEVELS = [m * 10.0**-k for k in range(3, 10) for m in (1, 2, 5)]
_LEVELS = np.unique(
    np.concatenate((np.linspace(0.0, 1.0, 1001), 1.0 - np.array(_TAIL_LEVELS, dtype=np.float64)))
)
"""The cumulative probabilities a quantile table is read at: every 0.1%, and finer in the upper
tail (99.9%, 99.95%, 99.98%, 99.99% and so on to 1 - 1e-9), where reserves are read."""


@dataclass(frozen=True, slots=True)
class _DatedEvent:
    """What `_price_cumulative` prepares once for an event: its binned lifetimes and its cost on the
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


def _trim(settings: StageSettings) -> float:
    usual = min(settings.tail_tolerance * _TRIM, _MAX_TRIM)
    return usual if settings.tail_trim is None else settings.tail_trim


def _scenario(point: InflationPoint) -> Scenario:
    return Scenario(point.weight, point.economy, dict(point.offsets))


def size_grids(request: Stage0Request, kernels: KernelRegistry) -> GridDescription:
    """Stage 0: the money grid, the inflation points and each asset's inflation factors.

    Steps 1, 2 and 4 are run for every asset to find how big its spend can get, and the money
    grid is sized for the biggest. `ValueError` is raised for a request without assets, two
    assets with one id, a cost in another currency than the forecast's, a `settings.tail_trim`
    too large for the portfolio (above today's rule and with `6 * tail_trim * units` more than
    `tail_tolerance`), and for whatever the steps raise (a grid too big, a rate of -100%).
    """
    assets, settings = request.assets, request.settings
    if not assets:
        raise ValueError("the portfolio has no events")
    ids = [asset.id for asset in assets]
    if len(set(ids)) != len(ids):
        raise ValueError("event ids must be unique")
    tolerance = settings.tail_tolerance
    for a in assets:
        for value in a.cost.params().values():
            if isinstance(value, Money) and value.currency != settings.currency:
                raise ValueError(
                    f"event {a.id!r} has a cost in {value.currency} but the forecast is in "
                    f"{settings.currency}"
                )
    line = timeline(settings)
    lifetimes = [
        discretise_lifetimes(a.lifetime, a.current_age, kernels, line.grid, tolerance)
        for a in assets
    ]
    counts = [replacement_counts(one, tolerance) for one in lifetimes]
    offsets = {c.category: c.offset for c in request.inflation.categories}
    scenarios = inflation_scenarios(
        request.inflation.economy,
        offsets,
        {a.category for a in assets},
        kernels,
        settings.inflation_points,
        tolerance,
    )
    factors = []
    bounds = []
    for a, c in zip(assets, counts, strict=True):
        smallest, largest = factor_bounds(
            (s.rate(a.category) for s in scenarios), line.grid, a.cost_as_of, settings.start
        )
        _, from_start = factor_bounds(
            (s.rate(a.category) for s in scenarios), line.grid, settings.start, settings.start
        )
        factors.append(AssetFactors(smallest, largest, from_start))
        bound = spend_bound(a.cost, c, a.quantity, kernels, tolerance)
        bounds.append(bound.inflated(smallest, largest))
    money = money_grid(bounds, settings.money_step, settings.currency)
    # a trim no bigger than today's rule is always allowed; a bigger one must keep its bound
    # (6 * trim * units) inside the tolerance
    trim = _trim(settings)
    usual = min(tolerance * _TRIM, _MAX_TRIM)
    if trim > usual and 6 * trim * sum(a.quantity for a in assets) > tolerance:
        raise ValueError(
            f"tail_trim {trim} is too large for this portfolio: the probability it can cut, "
            f"6 * tail_trim * the number of units, must not pass tail_tolerance ({tolerance}); "
            "use a smaller tail_trim"
        )
    points = tuple(
        InflationPoint(s.weight, s.economy, tuple(sorted(s.offsets.items()))) for s in scenarios
    )
    return GridDescription(
        money=MoneyGrid(money.step, money.size),
        points=points,
        factors=tuple(factors),
        replacements=sum(b.replacements for b in bounds),  # counted for every unit
        periods=len(line.periods),
    )


@dataclass(frozen=True, slots=True)
class _Asset:
    """What stage 1 prepares once for an asset."""

    request: AssetRequest
    lifetimes: Lifetimes
    counts: ReplacementCounts
    bound: SpendBound
    factors: AssetFactors


def price_assets(request: Stage1Request, kernels: KernelRegistry) -> Stage1Output:
    """Stage 1: the spend of the request's assets at its inflation point.

    For each asset, steps 1 to 3 are run again (they are cheap beside step 4) and the spend of
    each report period is scaled by the point's inflation (step 4). The assets are convolved
    into one spend for each period end and view (step 5), which is what stage 2 blends over the
    points. Only the views in `settings.views` are built.
    """
    assets, settings = request.assets, request.settings
    if not assets:
        raise ValueError("stage 1 needs at least one asset")
    if len(request.factors) != len(assets):
        raise ValueError("stage 1 needs the factors of every asset")
    known = {name for name, _ in request.point.offsets}
    for a in assets:
        if a.category is not None and a.category not in known:
            raise ValueError(f"asset {a.id!r} uses category {a.category!r}, which the point lacks")
    tolerance = settings.tail_tolerance
    line = timeline(settings)
    money = Grid(Unit.MONEY, request.money.step, request.money.size)
    scenario = _scenario(request.point)
    prepared: list[_Asset] = []
    for a, f in zip(assets, request.factors, strict=True):
        one = discretise_lifetimes(a.lifetime, a.current_age, kernels, line.grid, tolerance)
        c = replacement_counts(one, tolerance)
        bound = spend_bound(a.cost, c, a.quantity, kernels, tolerance).inflated(
            f.smallest, f.largest
        )
        prepared.append(_Asset(a, one, c, bound, f))
    trim = _trim(settings)
    windows: dict[tuple[View, int], SpendWindow] = {}
    means: dict[tuple[View, int], NDArray[np.float64]] = {}
    if View.PER_PERIOD in settings.views:
        _price_per_period(prepared, scenario, line, money, settings, kernels, trim, windows, means)
    if View.CUMULATIVE in settings.views:
        _price_cumulative(prepared, scenario, line, money, settings, kernels, trim, windows, means)
    return Stage1Output(np.array([a.quantity for a in assets], dtype=np.float64), windows, means)


def _price_per_period(
    prepared: Sequence[_Asset],
    scenario: Scenario,
    line: Timeline,
    money: Grid,
    settings: StageSettings,
    kernels: KernelRegistry,
    trim: float,
    windows: dict[tuple[View, int], SpendWindow],
    means: dict[tuple[View, int], NDArray[np.float64]],
) -> None:
    """Steps 3 to 5 of the per-period view for one inflation point, one period at a time: each
    asset's spend for a period is built (step 3), scaled by the point's inflation, convolved with
    the other assets' and let go, so the memory holds one period's spends of the assets (as
    windows of the money grid), not every period's. The result is what `combine_spend` gives for
    `inflate_spend` of `asset_spend` (up to `trim`, architecture.md step 3)."""
    tolerance = settings.tail_tolerance
    size = money.size
    quantities = [p.request.quantity for p in prepared]
    by_count_views = frozenset({View.PER_PERIOD})
    by_period: list[Iterator[PeriodSpend]] = []
    for p in prepared:
        cost_kernel: Kernel[Money] = kernels.get(p.request.cost.family)
        cost = cost_kernel.discretise(p.request.cost, money)
        by_period.append(
            asset_spend_by_period(
                p.lifetimes, p.counts, cost, line.ends, tolerance, by_count_views, trim
            )
        )
    # the factor that scales each asset's spend in each period
    factors = [
        period_factors(
            p.counts,
            inflation_factors(
                scenario.rate(p.request.category),
                line.grid,
                p.request.cost_as_of,
                settings.start,
            ),
            line.ends,
        )[0]
        for p in prepared
    ]
    for j in range(len(line.ends)):
        built = [w for w in (next(spends).per_period for spends in by_period) if w is not None]
        scaled = [
            scale_window(window, factors[i][j], size, tolerance) for i, window in enumerate(built)
        ]
        joined = convolve_windows(scaled, quantities, size, trim)
        windows[View.PER_PERIOD, j] = joined
        means[View.PER_PERIOD, j] = np.array([w.mean_index() for w in scaled])


def _price_cumulative(
    prepared: Sequence[_Asset],
    scenario: Scenario,
    line: Timeline,
    money: Grid,
    settings: StageSettings,
    kernels: KernelRegistry,
    trim: float,
    windows: dict[tuple[View, int], SpendWindow],
    means: dict[tuple[View, int], NDArray[np.float64]],
) -> None:
    """The cumulative view priced by date (`dated.py`) for one inflation point: each asset's
    cumulative spends at all the period ends are found (on a money grid of its own, then
    resampled onto `money`) and convolved over the assets."""
    tolerance = settings.tail_tolerance
    size = money.size
    ends = line.ends
    time_grid = line.grid
    quantities = [p.request.quantity for p in prepared]
    widest = max(1, math.floor(settings.dated_bin_days / STEP_DAYS[settings.time_step] + 1e-9))
    # what is the same in every scenario, found once for each event
    ready: list[_DatedEvent] = []
    for p in prepared:
        e, one, c, bound = p.request, p.lifetimes, p.counts, p.bound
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
            ready.append(_DatedEvent(None, none, 0, 1.0, size, 0.0, by_count, np.zeros(len(ends))))
            continue
        # The spends found on the way are priced from the start, so the biggest factor is that
        # of a cost dated at the start as well as the bound's; and the bins can fit one more
        # replacement than step 2 counted.
        pure_largest = p.factors.largest_from_start
        replacements = max(1, c.at_least.shape[0]) + 2
        fine = (
            math.ceil(bound.max_cost / money.step)
            * replacements
            * max(bound.inflation, pure_largest)
        )
        # fine steps in a private step
        ratio = max(1.0, math.ceil(fine / settings.dated_money_points))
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
        ready.append(_DatedEvent(binned, coarse_cost, private, ratio, room, loss, None, mean))
    spends: list[list[SpendWindow]] = []
    for p, item in zip(prepared, ready, strict=True):
        e, c, one = p.request, p.counts, p.lifetimes
        rate = scenario.rate(e.category)
        own = inflation_factors(rate, time_grid, e.cost_as_of, settings.start)
        if item.by_count is not None:
            factors = period_factors(c, own, ends)[1]
            spends.append(
                [
                    scale_window(w, f, size, tolerance)
                    for w, f in zip(item.by_count, factors, strict=True)
                    if w is not None
                ]
            )
            continue
        assert item.binned is not None
        pure = inflation_factors(rate, time_grid, settings.start, settings.start)
        try:
            found = dated_cumulative(
                item.binned,
                item.binned.mean_factors(one.first.probabilities, own),
                item.binned.mean_factors(one.later.probabilities, pure),
                item.cost,
                item.private,
                ends,
                item.loss,
                trim,
            )
        except ValueError as error:
            if "when priced by date" not in str(error):
                raise
            raise ValueError(
                f"{error}; the private money grid is too small: raise dated_money_points "
                f"(now {settings.dated_money_points})"
            ) from error
        exact = item.mean * np.asarray(period_factors(c, own, ends)[1])
        spends.append(
            [
                _matched(_onto(w, item.ratio, size, item.room), m)
                for w, m in zip(found, exact, strict=True)
            ]
        )
    for j in range(len(ends)):
        windows[View.CUMULATIVE, j] = convolve_windows(
            [per_end[j] for per_end in spends], quantities, size, trim
        )
        means[View.CUMULATIVE, j] = np.array([per_end[j].mean_index() for per_end in spends])


def stage2_item(request: Stage2Request) -> tuple[View, int] | None:
    """The one item of each stage 1 result that stage 2 for `request` reads: its view and the
    index of the period end that owns its period, or `None` for a period with no end of its own
    in the per-period view (it spends nothing, so nothing is read). `ValueError` for a period
    that does not exist."""
    line = timeline(request.settings)
    if not 0 <= request.period < len(line.periods):
        raise ValueError(
            f"period {request.period} does not exist: the forecast has {len(line.periods)}"
        )
    if request.view is View.CUMULATIVE or line.owned[request.period]:
        return request.view, line.owner[request.period]
    return None


def total_report_date(request: Stage2Request, loaded: Mapping[str, Stage1Output]) -> PeriodTable:
    """Stage 2: the spend of one report period and view as a plain quantile table.

    The parts of one inflation point are convolved (step 5) and the points are blended by their
    weights (step 6). `loaded` holds the stage 1 result of every key in `request.parts`.
    `ValueError` is raised for a period that does not exist, for a request without parts, and when
    no probability is left on the money grid (a very large `tail_tolerance`).
    """
    settings = request.settings
    line = timeline(settings)
    if not 0 <= request.period < len(line.periods):
        raise ValueError(
            f"period {request.period} does not exist: the forecast has {len(line.periods)}"
        )
    if not request.parts:
        raise ValueError("stage 2 needs the stage 1 results of at least one inflation point")
    if request.view not in settings.views:
        raise ValueError(f"the view {request.view.value!r} is not among the views asked for")
    size = request.money.size
    money = Grid(Unit.MONEY, request.money.step, size)
    trim = _trim(settings)
    j = request.period
    period = line.periods[j]
    groups = _by_point(request)
    ids = [i for part in groups[0] for i in part.asset_ids]
    if any([i for part in group for i in part.asset_ids] != ids for group in groups):
        raise ValueError("every inflation point must name the same assets in the same order")
    keys = [part.key for part in request.parts]
    if len(set(keys)) != len(keys):
        raise ValueError("a stage 1 result is named twice")
    if any(part.weight < 0 or part.weight != group[0].weight for group in groups for part in group):
        raise ValueError("the parts of one inflation point need the same, non-negative weight")
    if abs(sum(group[0].weight for group in groups) - 1.0) > 1e-9:
        raise ValueError("the weights of the inflation points must add up to 1")
    cumulative = request.view is View.CUMULATIVE
    has_own = True if cumulative else line.owned[j]
    k = line.owner[j]
    if has_own and any(
        (request.view, k) not in loaded[part.key].windows
        or (request.view, k) not in loaded[part.key].means
        for part in request.parts
    ):
        raise ValueError("a stage 1 result does not hold the view or period asked for")
    if has_own:
        total = np.zeros(size)
        mean = np.zeros(len(ids))
        for group in groups:
            weight = group[0].weight
            pieces = [loaded[part.key] for part in group]
            parts = [out.windows[request.view, k] for out in pieces]
            joined = (
                parts[0]
                if len(parts) == 1
                else convolve_windows(parts, [1] * len(parts), size, trim)
            )
            total[joined.start : joined.start + joined.probabilities.size] += (
                weight * joined.probabilities
            )
            mean += weight * np.concatenate([out.means[request.view, k] for out in pieces])
        quantities = np.concatenate([loaded[part.key].quantities for part in groups[0]])
        if not total.any():
            # a tail_tolerance this large leaves a money grid with none of the spend on it
            raise ValueError(
                "none of the spend is left on the money grid: tail_tolerance "
                f"({settings.tail_tolerance}) is too large for this portfolio, so lower it"
            )
        # the weights add up to 1 to rounding, so a total can pass 1 by a hair
        pmf = Pmf(money, np.clip(total / max(1.0, float(total.sum())), 0.0, 1.0))
        shares = tuple(float(m * q * money.step) for m, q in zip(mean, quantities, strict=True))
    else:  # a period with no grid point of its own: it spends nothing
        pmf = Pmf(money, np.eye(1, money.size)[0])
        shares = (0.0,) * len(ids)
    noise = max(_NOISE, _NOISE_PER_REPLACEMENT * request.replacements)
    return _distribution(
        settings.start if cumulative else period.first,
        period,
        pmf,
        shares,
        ids,
        settings.currency,
        noise,
    )


def _by_point(request: Stage2Request) -> list[list[Stage1Part]]:
    """The request's parts grouped by inflation point, in the order given."""
    groups: dict[int, list[Stage1Part]] = {}
    for part in request.parts:
        groups.setdefault(part.point, []).append(part)
    return list(groups.values())


def _distribution(
    first: date,
    period: Period,
    pmf: Pmf,
    drivers: Sequence[float],
    ids: Sequence[str],
    currency: Currency,
    noise: float = _NOISE,
) -> PeriodTable:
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
    return PeriodTable(
        start=first,
        end=period.last,
        table=table,
        expected=_money(float(np.dot(probabilities, grid.points())), currency),
        drivers=tuple(
            (id_, _money(float(share), currency)) for id_, share in zip(ids, drivers, strict=True)
        ),
    )


def _money(units: float, currency: Currency) -> Money:
    """`units` of the currency's smallest unit (cents, whole yen) as `Money`, to 12 significant
    digits: the FFTs leave rounding noise below that (1000.0000000000001 for a certain 1000)."""
    amount = Decimal(f"{units:.12g}")
    if not amount.is_finite():
        raise ValueError(f"an amount of {units} of the smallest unit is out of range")
    return Money(amount.scaleb(-currency.decimals), currency)
