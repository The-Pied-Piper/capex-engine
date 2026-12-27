"""Step 3 of the forecast: replacement counts into dollars, for one asset.

The money grid is shared by every asset, so it is chosen first (`spend_bound`, `money_grid`),
and then each asset's spend per reporting period and cumulatively is built on it
(`asset_spend`).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from capex_engine.base.distribution import Distribution
from capex_engine.base.values import Currency, Money
from capex_engine.compute.domain.discretiser import Lifetimes
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.kernel import Kernel, KernelRegistry
from capex_engine.compute.domain.pmf import Pmf
from capex_engine.compute.domain.renewal import ReplacementCounts, replacement_counts
from capex_engine.compute.domain.requests import View
from capex_engine.compute.domain.window import SpendWindow, fft_length

RELATIVE_ERROR = 0.005
"""The automatic money step is at most this fraction of the smallest mean replacement cost."""

MAX_MONEY_POINTS = 1 << 22
"""The most points the money grid may have. The automatic step widens to stay within it."""

MAX_INFLATED_STEP = 0.05
"""A money step wider than this fraction of the smallest mean cost is refused if it is also more
than twice what it would be without inflation: inflation more than doubled it, and a step that
coarse is not the 0.5% the engine aims for. A portfolio already that coarse without inflation
is accepted, as long as inflation does not double its step."""

_PROBE_POINTS = 1 << 16
_ROUNDING_SLACK = 1e-12
"""`sum()` and `cumsum()` round differently, so a probe that holds all but the tolerance can
still look a hair short of it; this is how much shortfall is let through."""
_MAX_PROBE_DOUBLINGS = 64


@dataclass(frozen=True, slots=True)
class SpendBound:
    """How big one asset's spend can get, and how big one replacement costs, in the
    currency's smallest unit. Made by `spend_bound`.
    """

    mean_cost: float
    """A lower bound on the mean cost of one replacement."""
    max_cost: float
    """A cost that holds all but the tail tolerance of one replacement's probability."""
    replacements: int
    """The most replacements counted, times the quantity."""
    inflation: float = 1.0
    """The most a scenario's inflation can multiply spend by (never below 1). `max_cost` stays
    the cost before inflation, because the cost is put on the money grid first and scaled after,
    so `money_grid` leaves room for the scaled spend."""

    def inflated(self, smallest: float, largest: float) -> SpendBound:
        """The same bound for spend that inflation scales by a factor between `smallest` and
        `largest` (see `factor_bounds`). The mean stays the cost before inflation, since the
        cost is put on the money grid first and scaled after. `money_grid` leaves room for the
        largest factor (at least 1, since the spend is built uninflated and has to fit the grid
        before it is scaled)."""
        if not 0 < smallest <= largest:
            raise ValueError(
                f"factors must satisfy 0 < smallest <= largest, got {smallest}, {largest}"
            )
        return SpendBound(
            mean_cost=self.mean_cost,
            max_cost=self.max_cost,
            replacements=self.replacements,
            inflation=self.inflation * max(largest, 1.0),
        )


@dataclass(frozen=True, slots=True)
class AssetSpend:
    """One asset's spend as probabilities on the money grid, one `Pmf` per reporting period.

    `per_period[j]` is the spend from replacements inside period `j`; `cumulative[j]` is the
    spend from the start up to the end of period `j`. Each sums to at most 1: the rest is the
    cost tail left out of the money grid (within the tail tolerance). A replacement beyond the
    lifetime grid is not counted and costs nothing. A view that `asset_spend` was not asked for
    is an empty tuple.
    """

    per_period: tuple[Pmf, ...]
    cumulative: tuple[Pmf, ...]


def spend_bound(
    cost: Distribution[Money],
    counts: ReplacementCounts,
    quantity: int,
    kernels: KernelRegistry,
    tail_tolerance: float,
) -> SpendBound:
    """The bounds `money_grid` needs for one asset.

    The cost is put on a probe grid whose step doubles until all but `tail_tolerance` of its
    probability is on it. The probe rounds each cost up by less than one probe step, so the mean
    less one step is a lower bound on the true mean (and is never taken below half the probe
    mean). Raises `ValueError` if the cost has more than the tolerance beyond any money it can
    hold, or for a quantity below 1.
    """
    if quantity < 1:
        raise ValueError(f"quantity must be at least 1, got {quantity}")
    kernel: Kernel[Money] = kernels.get(cost.family)
    step = 1.0
    for _ in range(_MAX_PROBE_DOUBLINGS):
        probe = Grid(Unit.MONEY, step, _PROBE_POINTS)
        pmf = kernel.discretise(cost, probe)
        if pmf.total >= 1 - tail_tolerance - _ROUNDING_SLACK:
            break
        step *= 2
    else:
        raise ValueError(f"the cost has more than {tail_tolerance} of its probability beyond reach")
    probabilities = pmf.probabilities
    mean = float(np.dot(probabilities, probe.points()) / pmf.total)
    reached = int(np.searchsorted(np.cumsum(probabilities), 1 - tail_tolerance))
    upper = float(probe.points()[min(reached, probe.size - 1)])
    replacements = counts.at_least.shape[0]
    return SpendBound(
        mean_cost=max(mean - step, mean / 2),
        max_cost=upper,
        replacements=replacements * quantity,
    )


def _nice_floor(value: float) -> float:
    """The largest of 1, 2, 5, 10, 20, 50, ... that is at most `value` (value >= 1)."""
    decade = 10.0 ** math.floor(math.log10(value))
    for mantissa in (5.0, 2.0, 1.0):
        if mantissa * decade <= value:
            return mantissa * decade
    return decade  # unreachable: 1 * decade <= value by construction


def money_grid(bounds: Sequence[SpendBound], money_step: Money | None, currency: Currency) -> Grid:
    """The money grid for a portfolio: it holds the largest total spend `bounds` allow.

    A given `money_step` is used as it is, and `ValueError` is raised if it needs more than
    `MAX_MONEY_POINTS` points. With `None` the step is `RELATIVE_ERROR` (0.5%) of the smallest
    mean cost, rounded down to 1, 2 or 5 times a power of ten (at least one smallest unit), and
    widens to fit `MAX_MONEY_POINTS`, but `ValueError` is raised if inflation alone makes it
    much coarser (`MAX_INFLATED_STEP`). Where the 0.5% bound holds, and what happens past it, is
    in architecture.md, step 3.
    """

    def points(step: float, inflated: bool = True) -> int:
        # each replacement is rounded up to a whole number of steps, so count steps, not money
        # (and scaling by inflation moves each of those steps up to `inflation` times further)
        return (
            sum(
                math.ceil(math.ceil(b.max_cost / step) * (b.inflation if inflated else 1.0))
                * b.replacements
                for b in bounds
            )
            + 1
        )

    def widened(step: float, inflated: bool) -> float:
        """The smallest step from `step` up that fits `MAX_MONEY_POINTS`."""
        if points(step, inflated) <= MAX_MONEY_POINTS:
            return step
        low, high = step, max(b.max_cost for b in bounds)
        for _ in range(100):
            middle = (low + high) / 2
            if points(middle, inflated) > MAX_MONEY_POINTS:
                low = middle
            else:
                high = middle
        return high

    if money_step is not None:
        if money_step.currency != currency:
            raise ValueError("money_step must be in the forecast's currency")
        step = float(money_step.amount.scaleb(currency.decimals))
        if not (math.isfinite(step) and step > 0):
            raise ValueError(f"money_step must be positive, got {money_step}")
        size = points(step)
        if size > MAX_MONEY_POINTS:
            raise ValueError(
                f"money_step {money_step.amount} needs {size} grid points, more than "
                f"{MAX_MONEY_POINTS}; use a larger step or leave it automatic"
            )
        return Grid(Unit.MONEY, step, size)

    means = [b.mean_cost for b in bounds if b.mean_cost > 0]
    step = _nice_floor(max(1.0, RELATIVE_ERROR * min(means))) if means else 1.0
    size = points(step)
    if size > MAX_MONEY_POINTS:
        # Widen to the smallest step that fits. At a step of the largest cost every replacement
        # takes one point (or `ceil(inflation)`), so that is the widest that is ever needed.
        fewest = sum(b.replacements * math.ceil(b.inflation) for b in bounds)
        if fewest + 1 > MAX_MONEY_POINTS:
            raise ValueError(
                f"{sum(b.replacements for b in bounds)} replacements cannot fit on "
                f"{MAX_MONEY_POINTS} money grid points, even at the fewest points each "
                f"(one, or more with inflation)"
            )
        automatic = step
        step = widened(automatic, True)
        size = points(step)
        largest = max(b.inflation for b in bounds)
        if means and largest > 1.0 and step > MAX_INFLATED_STEP * min(means):
            if step > 2 * widened(automatic, False):
                # Inflation made the step much coarser. It is the scenario with the largest
                # factor, often one of tiny probability, that does it, and it would coarsen
                # every asset's money for a spend that scenario almost never reaches.
                raise ValueError(
                    f"inflation of up to {largest:.4g} times needs a money step of "
                    f"{step / 10**currency.decimals:.6g} {currency} (a `money_step` is in "
                    f"{currency}), more than {MAX_INFLATED_STEP:.0%} of the smallest mean cost "
                    "and over twice the step without inflation; use fewer inflation_points, "
                    "a larger tail_tolerance, a narrower inflation assumption, or give a money_step"
                )
    return Grid(Unit.MONEY, step, size)


def asset_spend(
    lifetimes: Lifetimes,
    counts: ReplacementCounts,
    cost: Pmf,
    ends: Sequence[int],
    tail_tolerance: float,
    views: frozenset[View] = frozenset(View),
) -> AssetSpend:
    """One asset's spend per reporting period and cumulatively, on `cost`'s money grid.

    `cost` is one replacement's cost, on a money grid that starts at 0. `ends` are the
    time-grid indices where each period ends, strictly increasing; period `j` covers the points
    after `ends[j - 1]` up to and including `ends[j]`, the first from point 0. `ValueError` is
    raised for bad `ends`, or if more than `tail_tolerance` of the cost does not fit the grid
    for the most replacements counted. How the per-period counts are found, and why cumulative
    spend is not the convolution of per-period spend, is in architecture.md, step 3. Only the
    `views` asked for are built (the others are empty tuples), and the per-period view is the
    costly one. Every period is built and held at once: for a big portfolio use
    `asset_spend_by_period`, which builds one period at a time as windows.
    """
    periods = list(asset_spend_by_period(lifetimes, counts, cost, ends, tail_tolerance, views))
    grid = cost.grid

    def pmfs(pick: Callable[[PeriodSpend], SpendWindow | None]) -> tuple[Pmf, ...]:
        return tuple(
            window.to_pmf(grid) for window in (pick(p) for p in periods) if window is not None
        )

    return AssetSpend(
        per_period=pmfs(lambda p: p.per_period), cumulative=pmfs(lambda p: p.cumulative)
    )


@dataclass(frozen=True, slots=True)
class PeriodSpend:
    """One asset's spend in one reporting period, as windows of the money grid. A view that was
    not asked for is `None`."""

    per_period: SpendWindow | None
    cumulative: SpendWindow | None


def asset_spend_by_period(
    lifetimes: Lifetimes,
    counts: ReplacementCounts,
    cost: Pmf,
    ends: Sequence[int],
    tail_tolerance: float,
    views: frozenset[View] = frozenset(View),
    trim: float = 0.0,
) -> Iterator[PeriodSpend]:
    """`asset_spend` one period at a time, each as `SpendWindow`s, so the caller can use a
    period's spend and let it go: the memory holds one period's spend, not all of them, and a
    spend is only as long as its own non-zero stretch, not the money grid.

    The arguments and the errors are those of `asset_spend` (raised here, before the first
    period is built). `trim` cuts that much probability from each end of every window (0 cuts
    only what is exactly 0). The spends are the same as `asset_spend`'s up to `trim`, and to
    rounding noise that is not kept beyond the most replacements counted (architecture.md,
    step 3, "Windows").
    """
    time_grid = counts.grid
    if cost.grid.unit is not Unit.MONEY or cost.grid.start != 0.0:
        raise ValueError("the cost goes on a MONEY grid that starts at 0")
    previous = -1
    for end in ends:
        if not previous < end < time_grid.size:
            raise ValueError(
                f"period ends must increase and lie inside the {time_grid.size}-point time grid"
            )
        previous = end

    # The spend of `most` replacements must fit on the grid, or the FFT wraps it round onto small
    # spends. Cost beyond the point where it would not fit may only be the cost tail the money
    # grid was built to leave out (within `tail_tolerance`); more than that is a grid too short.
    most = counts.at_least.shape[0]
    cost_probabilities = cost.probabilities
    if most:
        fits_up_to = (cost.grid.size - 1) // most
        dropped = 1.0 - float(cost_probabilities[: fits_up_to + 1].sum())  # incl. off the grid
        if dropped > tail_tolerance + 1e-12:
            raise ValueError(
                f"the money grid of {cost.grid.size} points is too short for {most} "
                f"replacements: {dropped:.3g} of the cost lies beyond point {fits_up_to}; widen it"
            )
        cost_probabilities = cost_probabilities[: fits_up_to + 1]
    # `most` replacements of a cost that ends at point `last` end at point `most * last`, so
    # nothing is beyond `reach`; the FFT only has to be that long, not as long as the money grid
    nonzero = np.flatnonzero(cost_probabilities)
    last = int(nonzero[-1]) if nonzero.size else 0
    reach = most * last + 1
    fft_size = fft_length(reach)
    cost_spectrum = np.fft.rfft(cost_probabilities[: last + 1], fft_size)

    grid_size = cost.grid.size  # not `cost`: the closure would keep its whole-grid array alive

    def spend(count_probabilities: NDArray[np.float64]) -> SpendWindow:
        # sum_n P(n) * cost^n, by Horner's rule on the cost's spectrum
        result = np.zeros_like(cost_spectrum)
        for probability in count_probabilities[::-1]:
            result = result * cost_spectrum + probability
        spent = np.fft.irfft(result, fft_size)[: min(reach, grid_size)]
        return SpendWindow(0, np.clip(spent, 0.0, 1.0)).trimmed(trim)

    if not ends:
        return iter(())
    wants_per_period = View.PER_PERIOD in views
    wants_cumulative = View.CUMULATIVE in views
    # fits[m, x] = P(m later lifetimes fit within x points), for m = 0, 1, ...; shared by periods
    # (only `most - 1` rows are used, so counting stops there: the later lifetimes alone can
    # make more than MAX_REPLACEMENTS rows although the asset's own counts are fine)
    fits = np.empty((0, 0))
    if wants_per_period:
        rest = replacement_counts(
            Lifetimes(lifetimes.later, lifetimes.later), tail_tolerance, max(most - 1, 0)
        )
        fits = np.vstack((np.ones((1, time_grid.size)), rest.at_least))

    def periods() -> Iterator[PeriodSpend]:
        for start, end in zip((-1, *ends[:-1]), ends, strict=True):
            yield PeriodSpend(
                spend(_exactly(_period_at_least(lifetimes, counts, fits, start, end)))
                if wants_per_period
                else None,
                spend(_exactly(counts.at_least[:, end])) if wants_cumulative else None,
            )

    return periods()


def _exactly(at_least: NDArray[np.float64]) -> NDArray[np.float64]:
    """P(exactly n) for n = 0, 1, ... from P(at least n) for n = 1, 2, ..."""
    at_least = np.concatenate(([1.0], at_least, [0.0]))
    return np.maximum(at_least[:-1] - at_least[1:], 0.0)


def _period_at_least(
    lifetimes: Lifetimes,
    counts: ReplacementCounts,
    fits: NDArray[np.float64],
    after: int,
    end: int,
) -> NDArray[np.float64]:
    """P(at least k replacements at points `after + 1` .. `end`), for k = 1, 2, ...

    `after` is -1 for the first period. Let `r` be the point of the first replacement after
    `after`. It happens either with no replacement up to `after` (the first lifetime ends at
    `r`), or after a replacement at a point `s <= after` whose next lifetime ends at `r`;
    `renewal_density[s]` is the expected number of replacements at `s`, and those events are
    disjoint for different `s`. The remaining `k - 1` replacements are `k - 1` later lifetimes
    that must fit in `end - r`; `fits[m, x]` is the probability that `m` of them fit in `x`.
    """
    size = counts.grid.size
    first = lifetimes.first.probabilities
    later = lifetimes.later.probabilities
    reach = slice(after + 1, end + 1)
    first_after = first[reach].copy()
    if after >= 0:
        density = np.diff(counts.at_least.sum(axis=0), prepend=0.0)[: after + 1]
        fft_size = 1 << (2 * size - 1).bit_length()
        joined = np.fft.irfft(
            np.fft.rfft(density, fft_size) * np.fft.rfft(later, fft_size), fft_size
        )
        first_after += np.maximum(joined[reach], 0.0)

    # the first replacement at point after + 1 + j leaves `end - after - 1 - j` points
    return fits[:, : end - after][:, ::-1] @ first_after
