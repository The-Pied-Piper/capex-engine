"""Step 3 of the forecast: replacement counts into dollars, for one asset.

The money grid is shared by every asset, so it is chosen first (`spend_bound`, `money_grid`),
and then each asset's spend per reporting period and cumulatively is built on it
(`asset_spend`).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from capex_engine.domain.model import Currency, Distribution, Money
from capex_engine.domain.numerics.discretiser import Lifetimes
from capex_engine.domain.numerics.grid import Grid, Unit
from capex_engine.domain.numerics.kernel import Kernel, KernelRegistry
from capex_engine.domain.numerics.pmf import Pmf
from capex_engine.domain.numerics.renewal import ReplacementCounts, replacement_counts

RELATIVE_ERROR = 0.005
"""The automatic money step is at most this fraction of the smallest mean replacement cost."""

MAX_MONEY_POINTS = 1 << 22
"""The most points the money grid may have. The automatic step widens to stay within it."""

_PROBE_POINTS = 1 << 16
_MAX_PROBE_DOUBLINGS = 64


@dataclass(frozen=True, slots=True)
class SpendBound:
    """How big one asset's spend can get, and how big one replacement costs, in the
    currency's smallest unit. Made by `spend_bound`.
    """

    mean_cost: float
    """A lower bound on the mean cost of one replacement."""
    max_spend: float
    """A spend that holds all but the tail tolerance of the asset's cost, over the most
    replacements counted, times the quantity."""


@dataclass(frozen=True, slots=True)
class AssetSpend:
    """One asset's spend as probabilities on the money grid, one `Pmf` per reporting period.

    `per_period[j]` is the spend from replacements inside period `j`; `cumulative[j]` is the
    spend from the start up to the end of period `j`. Each sums to at most 1: the rest is the
    tail beyond the lifetime grid or the cost tail, not dropped silently.
    """

    per_period: tuple[Pmf, ...]
    cumulative: tuple[Pmf, ...]


def spend_bound(
    cost: Distribution[Money],
    counts: ReplacementCounts,
    quantity: int,
    kernels: KernelRegistry,
    currency: Currency,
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
        if pmf.total >= 1 - tail_tolerance:
            break
        step *= 2
    else:
        raise ValueError(f"the cost has more than {tail_tolerance} of its probability beyond reach")
    probabilities = pmf.probabilities
    mean = float(np.dot(probabilities, probe.points()) / pmf.total)
    upper = float(
        probe.points()[int(np.searchsorted(np.cumsum(probabilities), 1 - tail_tolerance))]
    )
    replacements = counts.at_least.shape[0]
    return SpendBound(
        mean_cost=max(mean - step, mean / 2),
        max_spend=upper * replacements * quantity,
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

    With `money_step` given, that is the step, and `ValueError` is raised if the grid would
    need more than `MAX_MONEY_POINTS` points, so the grid is never silently too short.

    With `money_step` `None` the step is automatic: `RELATIVE_ERROR` of the smallest mean cost,
    rounded down to 1, 2 or 5 times a power of ten (never below one smallest currency unit),
    so round costs land exactly on the grid. Every cost is rounded up by less than one step, so
    the portfolio's expected spend is overstated by less than `RELATIVE_ERROR` (0.5%). That
    holds while the total spend bound is at most about `RELATIVE_ERROR * MAX_MONEY_POINTS`
    (about 21,000) times the smallest mean cost, e.g. 100 assets of similar cost that each
    replace up to 200 times. Beyond that the step widens to fit `MAX_MONEY_POINTS` points, and
    the error bound grows in proportion.
    """
    total = sum(b.max_spend for b in bounds)
    if money_step is not None:
        if money_step.currency != currency:
            raise ValueError("money_step must be in the forecast's currency")
        step = float(money_step.amount.scaleb(currency.decimals))
        if not (math.isfinite(step) and step > 0):
            raise ValueError(f"money_step must be positive, got {money_step}")
        size = math.ceil(total / step) + 1
        if size > MAX_MONEY_POINTS:
            raise ValueError(
                f"money_step {money_step.amount} needs {size} grid points, more than "
                f"{MAX_MONEY_POINTS}; use a larger step or leave it automatic"
            )
        return Grid(Unit.MONEY, step, size)

    means = [b.mean_cost for b in bounds if b.mean_cost > 0]
    step = _nice_floor(max(1.0, RELATIVE_ERROR * min(means))) if means else 1.0
    size = math.ceil(total / step) + 1
    if size > MAX_MONEY_POINTS:
        size = MAX_MONEY_POINTS
        step = total / (size - 1)
    return Grid(Unit.MONEY, step, size)


def asset_spend(
    lifetimes: Lifetimes,
    counts: ReplacementCounts,
    cost: Pmf,
    ends: Sequence[int],
    tail_tolerance: float,
) -> AssetSpend:
    """One asset's spend per reporting period and cumulatively, on `cost`'s money grid.

    `lifetimes` and `counts` come from steps 1 and 2. `cost` is the cost of one replacement
    on the money grid, which must start at 0. `ends` are the time-grid indices where each
    period ends, strictly increasing, the last one on the grid: period `j` covers the points
    after `ends[j - 1]` up to and including `ends[j]`, and the first period starts at point 0.

    Each replacement costs an independent draw from `cost`, so the spend of `n` replacements
    is `cost` convolved `n` times, and the spend of a period is those, weighted by the
    probability of `n` replacements in it. The cumulative counts are `counts` itself. The
    per-period counts are not: the replacements in a period depend on the ones before it, so
    the first replacement after the previous period's end is found from the renewal density
    (the expected replacements at each point, from `counts`) and the later lifetime, and the
    rest follow it as a renewal of the later lifetime. Cumulative spend is therefore not the
    convolution of the per-period spend, unless the replacements in different periods are
    independent (a certain lifetime, or a geometric one).

    `ValueError` is raised if `ends` is not as described, or if the money grid is too short to
    hold the spend of the most replacements counted, so spend is never silently cut off.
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

    most = counts.at_least.shape[0]
    occupied = np.flatnonzero(cost.probabilities)
    if occupied.size and int(occupied[-1]) * most > cost.grid.size - 1:
        raise ValueError(
            f"the money grid of {cost.grid.size} points is too short for {most} replacements "
            f"costing up to point {int(occupied[-1])}; widen it"
        )
    fft_size = 1 << max(cost.grid.size - 1, 1).bit_length()
    cost_spectrum = np.fft.rfft(cost.probabilities, fft_size)

    def spend(count_probabilities: NDArray[np.float64]) -> Pmf:
        # sum_n P(n) * cost^n, by Horner's rule on the cost's spectrum
        result = np.zeros_like(cost_spectrum)
        for probability in count_probabilities[::-1]:
            result = result * cost_spectrum + probability
        spent = np.fft.irfft(result, fft_size)[: cost.grid.size]
        return Pmf(cost.grid, np.clip(spent, 0.0, 1.0))

    cumulative = tuple(spend(_exactly(counts.at_least[:, end])) for end in ends)
    # fits[m, x] = P(m later lifetimes fit within x points), for m = 0, 1, ...; shared by periods
    rest = replacement_counts(Lifetimes(lifetimes.later, lifetimes.later), tail_tolerance)
    fits = np.vstack((np.ones((1, time_grid.size)), rest.at_least))
    per_period = tuple(
        spend(_exactly(_period_at_least(lifetimes, counts, fits, start, end)))
        for start, end in zip((-1, *ends[:-1]), ends, strict=True)
    )
    return AssetSpend(per_period=per_period, cumulative=cumulative)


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
