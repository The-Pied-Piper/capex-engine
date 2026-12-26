"""Step 4, opt-in: cumulative spend with every replacement priced at its own date (issue #80).

Step 4's default scales a cumulative spend by one factor, which reads its upper quantiles low
when inflation is on (architecture.md, step 4, "What the one factor leaves out").
`InflationPricing.BY_DATE` replaces it, for the cumulative view only, by the recursion here.

With one inflation rate for a path, inflation compounds: a replacement at date `t + u` costs
`F(t) * F(u)` times its cost, with `F(t) = (1 + rate) ** (t in years)`. So what is spent after
the asset's first replacement, at date `t`, is the spend of a new asset over the time that is
left, scaled by `F(t)`. Let `V[h]` be the spend of a new asset over the first `h` points, priced
from its own start, and `W[h]` the same plus one replacement's cost (`cost` convolved with
`V[h]`). Then, with `later[l]` the probability that a lifetime ends at `l`:

    V[h] = P(no replacement by h) at 0  +  sum over l <= h of later[l] * scale(W[h - l], F(l))

and the asset's spend `R[h]` is the same with the first lifetime in place of `later`, and the
factor measured from the cost's own date. That is exact for a rate that does not change over a
path (every scenario of step 4's quadrature has one): no count, no average factor, no
assumption about how the dates go together. What it costs is a scaling for each pair of times,
so it runs on time bins (a quarter at most, `bin_width`) and on a coarse money grid of its own
(`MONEY_POINTS` for the biggest spend, the result is resampled onto the portfolio's grid). Both
are errors of the same kind as the money step's. An asset whose lifetimes are as good as certain
(`is_narrow`) is left to the one factor, which is exact for it, and never comes here.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from capex_engine.domain.numerics.discretiser import Lifetimes
from capex_engine.domain.numerics.portfolio import convolve_windows
from capex_engine.domain.numerics.window import SpendWindow

MONEY_POINTS = 4096
"""The points of the private money grid the biggest spend of one asset is put on."""

_AT_ONCE = 0.1
"""The most probability of a later lifetime that may end in the first bin, the bin of a
replacement at once, before the bins are made finer. The recursion cannot step over it, so it is
counted one bin later (a replacement that comes up to a bin late, and its followers with it)."""

SCALINGS = 10_000
"""About how many scalings the recursion may make for one asset and one scenario: it decides how
fine the time bins can be (`bin_width`)."""

MAX_BINS = 2000
"""The most time bins: each one costs a convolution of the cost with the spend so far."""

_SKIP = 1e-14
"""A lifetime bin with less probability than this adds no term to the recursion."""


@dataclass(frozen=True, slots=True)
class _Binned:
    """One lifetime on bins: `mass[b]` is the probability that it ends in bin `b`, the one
    nearest to point `b * width`, `at[b]` the mean time of that probability in points, and
    `by[i]` and `by_time[i]` the probability up to point `i` and the total of probability times
    time up to it (so a bin cut at a point has its own mass and mean time)."""

    mass: NDArray[np.float64]
    at: NDArray[np.float64]
    by: NDArray[np.float64]
    by_time: NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class BinnedLifetimes:
    """An asset's two lifetimes on bins of `width` time points. `bin_of[i]` is the bin of point
    `i` and `first_point[b]` the first point of bin `b`."""

    width: int
    first: _Binned
    later: _Binned
    bin_of: NDArray[np.intp]
    first_point: NDArray[np.intp]

    def mean_factors(
        self, pmf: NDArray[np.float64], factors: NDArray[np.float64]
    ) -> NDArray[np.float64]:
        """In each bin, the average of `factors` over the points of `pmf` in it."""
        bins = self.first.mass.size
        mass = np.bincount(self.bin_of, weights=pmf, minlength=bins)
        weighted = np.bincount(self.bin_of, weights=pmf * factors, minlength=bins)
        return np.divide(weighted, mass, out=np.ones(bins), where=mass > 0)


def bin_width(lifetimes: Lifetimes, widest: int) -> int:
    """The time points in a bin: the finest that keeps the recursion to about `SCALINGS` scalings
    and `MAX_BINS` bins, but at most `widest`. It makes one or two scalings for each time `h` and
    each bin a later lifetime can end in up to `h`, so about `size * support / width ** 2`: a
    lifetime spread over the horizon gets `widest`, a narrow one a finer bin, down to the
    `MAX_BINS` the horizon allows, and one spread over less than four of those bins single
    points (about a convolution of the cost for each point of the horizon, seconds for one asset
    and scenario)."""
    size = lifetimes.later.grid.size
    support = int(np.count_nonzero(lifetimes.later.probabilities > _SKIP))
    finest = math.ceil(size / MAX_BINS)
    if support < 4 * finest:
        return 1  # spread over less than a few bins, which would blur it: single points
    for_scalings = math.ceil(math.sqrt(size * support / SCALINGS))
    return min(max(1, widest), max(1, for_scalings, finest))


def is_narrow(lifetimes: Lifetimes) -> bool:
    """Whether both lifetimes are certain: all but 1e-6 of each on one point. The number of
    replacements by any date is then certain too, and the one factor of step 4 is exact, so
    `forecast()` prices such an asset by count whatever the setting. A lifetime on even two
    neighbouring points is not certain: a period end between them makes the count uncertain."""
    return all(_spread(pmf.probabilities) == 0 for pmf in (lifetimes.first, lifetimes.later))


def _spread(pmf: NDArray[np.float64]) -> int:
    """The points that hold all but 1e-6 of `pmf`'s probability at each end."""
    total = float(pmf.sum())
    if total <= 0.0:
        return 0
    by = np.cumsum(pmf)
    low = int(np.searchsorted(by, 1e-6 * total))
    high = int(np.searchsorted(by, (1.0 - 1e-6) * total))
    return max(0, high - low)


def bin_lifetimes(lifetimes: Lifetimes, width: int) -> BinnedLifetimes:
    """`lifetimes` on bins of at most `width` points. A later lifetime that ends in the bin of
    point 0 would be a replacement at once, which the recursion cannot step over: its
    probability is counted in the next bin (a replacement that much later, and so are its
    followers), and the bins are halved while it is more than `_AT_ONCE`, down to the finest bin
    that `bin_width` allows. `ValueError`
    if more than half of it ends at once."""
    first = lifetimes.first.probabilities
    later = lifetimes.later.probabilities
    points = np.arange(first.size)
    finest = 1 if width == 1 else max(1, math.ceil(first.size / MAX_BINS))
    while True:
        bin_of = np.rint(points / width).astype(np.intp)
        bins = int(bin_of[-1]) + 1
        at_once = float(np.bincount(bin_of, weights=later, minlength=bins)[0])
        if at_once <= _AT_ONCE or width <= finest:
            break
        width = max(finest, width // 2)
    if at_once > 0.5:
        raise ValueError("a later lifetime ends at once, which pricing by date cannot do")

    def binned(pmf: NDArray[np.float64], at_once: bool) -> _Binned:
        mass = np.bincount(bin_of, weights=pmf, minlength=bins)
        weighted = np.bincount(bin_of, weights=pmf * points, minlength=bins)
        if at_once and bins > 1:
            mass[1] += mass[0]
            weighted[1] += weighted[0]
            mass[0] = weighted[0] = 0.0
        at = np.divide(weighted, mass, out=np.arange(bins) * float(width), where=mass > 0)
        return _Binned(mass, at, np.cumsum(pmf), np.cumsum(pmf * points))

    return BinnedLifetimes(
        width,
        binned(first, False),
        binned(later, True),
        bin_of,
        np.searchsorted(bin_of, np.arange(bins)).astype(np.intp),
    )


def dated_cumulative(
    binned: BinnedLifetimes,
    first_factors: NDArray[np.float64],
    later_factors: NDArray[np.float64],
    cost: SpendWindow,
    size: int,
    limits: Sequence[int],
    allowed_loss: float,
    trim: float,
) -> list[SpendWindow]:
    """The asset's spend from the start to each of the time points `limits`, on a money grid of
    `size` points that `cost` is already on.

    `first_factors` is the inflation factor of each bin of the first lifetime, from the cost's
    date to the replacement's, and `later_factors` the factor of each bin of a later lifetime,
    from the replacement's date (`BinnedLifetimes.mean_factors`). A bin stands for the mean time
    of its probability, and the time left after it, which is rarely a whole number of bins, is
    the mixture of the two whole ones around it (`W` is built only at whole bins). The bin that
    a limit cuts counts only the probability up to the limit. `ValueError` if more than
    `allowed_loss` of the probability goes past the grid.
    """
    width = binned.width
    spend = [SpendWindow(0, np.ones(1))]  # V[0]: nothing is spent in no time
    plus_cost = [convolve_windows([cost, spend[0]], [1, 1], size, trim)]  # W[0]

    def mixture(
        side: _Binned, factors: NDArray[np.float64], limit: int, newest: int, from_bin: int
    ) -> SpendWindow:
        """The spend up to point `limit` that starts with a lifetime of `side`; `plus_cost` is
        known up to bin `newest`."""
        total = np.zeros(size)
        seen = min(limit, binned.bin_of.size - 1)  # the lifetimes end with the time grid
        cut = int(binned.bin_of[seen])
        counted = 0.0
        for b in range(from_bin, cut + 1):
            weight, at = float(side.mass[b]), float(side.at[b])
            if b == cut:  # this bin holds the limit: only what is up to it counts
                first = int(binned.first_point[b])
                below = side.by[seen] - (side.by[first - 1] if first > 0 else 0.0)
                weight = float(below)
                if weight >= _SKIP:
                    moved = side.by_time[seen] - (side.by_time[first - 1] if first > 0 else 0.0)
                    at = float(moved) / weight
            if weight < _SKIP:
                continue
            left = (limit - at) / width  # the time left after this replacement, in bins
            whole = int(left)
            part = left - whole
            if whole >= newest:  # `plus_cost` is not known further: use its newest
                whole, part = newest, 0.0
            window = plus_cost[whole]
            _add_scaled(total, window, weight * (1.0 - part), float(factors[b]))
            if part > 0.0:
                _add_scaled(total, plus_cost[whole + 1], weight * part, float(factors[b]))
            counted += weight
        total[0] += max(0.0, 1.0 - counted)  # no replacement within the limit
        return SpendWindow(0, total).trimmed(trim)

    last = math.ceil(max(limits) / width)
    for h in range(1, last + 1):
        spend.append(mixture(binned.later, later_factors, h * width, h - 1, 1))
        plus_cost.append(convolve_windows([cost, spend[h]], [1, 1], size, trim))
    found = [mixture(binned.first, first_factors, limit, last, 0) for limit in limits]
    for window in found:
        if 1.0 - window.total > allowed_loss:
            raise ValueError(
                f"{1.0 - window.total:.3g} of the spend passes the end of the money grid "
                "when priced by date"
            )
    return found


def _add_scaled(
    total: NDArray[np.float64], window: SpendWindow, weight: float, factor: float
) -> None:
    """Add `weight` times `window`, with every amount multiplied by `factor`, to `total`: each
    point's probability goes to the two points of `total` around its new amount, which keeps
    the mean (`scale_window`, without its checks). What passes the end of `total` is dropped."""
    positions = (window.start + np.arange(window.probabilities.size)) * factor
    below = positions.astype(np.intp)  # the amounts are not negative: this is the floor
    inside = int(np.searchsorted(below, total.size - 1))  # `below` rises with the point
    if inside == 0:
        return
    below, share = below[:inside], (positions - below)[:inside]
    mass = window.probabilities[:inside] * weight
    base = int(below[0])
    span = int(below[-1]) - base + 2
    spread = np.bincount(below - base, weights=mass * (1.0 - share), minlength=span)
    spread += np.bincount(below - base + 1, weights=mass * share, minlength=span)
    total[base : base + span] += spread
