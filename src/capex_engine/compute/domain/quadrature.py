"""Step 4 of the forecast: the shared assumptions (inflation) on the outside.

`inflation_scenarios` turns the economy rate and the category offsets into a few weighted
scenarios. In one scenario every asset sees the same rates, so the inflation factor is a fixed
curve over time (`inflation_factors`), and an asset's spend, built once without inflation
(`asset_spend`), is scaled by it (`inflate_spend`). Within a scenario the assets are
independent; step 5 blends the scenarios by their weights.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType

import numpy as np
from numpy.typing import NDArray

from capex_engine.base.distribution import Distribution
from capex_engine.base.values import DAYS_PER_YEAR, CategoryId, Rate
from capex_engine.compute.domain.dollars import AssetSpend
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.kernel import Kernel, KernelRegistry
from capex_engine.compute.domain.pmf import Pmf
from capex_engine.compute.domain.renewal import ReplacementCounts
from capex_engine.compute.domain.window import SpendWindow

FINE_POINTS = 2048
"""Points of the fine grid an uncertain rate is first put on, before it is cut to a few points."""

_SPREAD = 1e-12
"""A rate whose support is narrower than this (per year) is one certain value."""

_MAX_DOUBLINGS = 60
_BISECTIONS = 200
_DAYS_PER_YEAR = float(DAYS_PER_YEAR)


@dataclass(frozen=True, slots=True)
class Scenario:
    """One scenario of the shared assumptions: a weight, the economy rate, and an offset for
    each category in use. Rates are per year (0.02 is 2%).
    """

    weight: float
    economy: float
    offsets: Mapping[CategoryId, float]

    def __post_init__(self) -> None:
        object.__setattr__(self, "offsets", MappingProxyType(dict(self.offsets)))

    def rate(self, category: CategoryId | None) -> float:
        """The inflation rate an event of `category` sees: the economy plus its category's
        offset, or the economy alone for `None`."""
        return self.economy if category is None else self.economy + self.offsets[category]


@dataclass(frozen=True, slots=True)
class _Fine:
    """An uncertain rate on a fine grid between `low` and `high`: cell midpoints and their
    probabilities (adding up to 1)."""

    low: float
    high: float
    midpoints: NDArray[np.float64]
    weights: NDArray[np.float64]


def inflation_scenarios(
    economy: Distribution[Rate],
    offsets: Mapping[CategoryId, Distribution[Rate]],
    categories: Collection[CategoryId | None],
    kernels: KernelRegistry,
    points: int,
    tail_tolerance: float,
) -> tuple[Scenario, ...]:
    """The weighted scenarios of the shared inflation assumptions, at most `points` of them.

    `economy` is the economy's rate and `offsets` the offset of each category, as distributions.
    `categories` are the categories of the events (`None` for an event with only the economy's
    inflation); a category nobody uses takes no points. The economy and every offset are
    independent, so the scenarios are all combinations of their points, and each scenario has
    one offset per category: assets of one category always see the same one.

    An uncertain rate is put on a fine grid by its kernel and cut to a Gauss rule of that
    distribution, which keeps its mean, its variance and every moment up to degree
    `2 * points - 1`. The fine grid spans all but `tail_tolerance` of the rate; the mass outside
    it is spread over the rest. A
    rate that is one certain value (a Dirac) takes one point and is used as it is. The uncertain
    rates share the `points`, the economy first: with `k` of them each gets about
    `points ** (1 / k)`. Each needs at least 2, so `ValueError` is raised if `2 ** k` is more
    than `points`; with a single point every rate is its mean. `ValueError` is also raised for
    a scenario in which an event's rate is -100% a year or less.
    """
    if points < 1:
        raise ValueError(f"points must be at least 1, got {points}")
    names = sorted({c for c in categories if c is not None})
    for name in names:
        if name not in offsets:
            raise ValueError(f"category {name!r} has no inflation in the model")
    distributions = [economy, *(offsets[name] for name in names)]
    sources = [_locate(d, kernels, tail_tolerance) for d in distributions]
    uncertain = [i for i, source in enumerate(sources) if isinstance(source, _Fine)]

    sizes = [1] * len(distributions)
    if points > 1 and uncertain:
        if 2 ** len(uncertain) > points:
            raise ValueError(
                f"{len(uncertain)} uncertain shared inflation assumptions need at least "
                f"{2 ** len(uncertain)} inflation_points, got {points}"
            )
        each = _each_gets(points, len(uncertain))
        for i in uncertain:
            sizes[i] = each
        for i in uncertain:  # the economy is first, so it takes the spare points first
            while math.prod(sizes) // sizes[i] * (sizes[i] + 1) <= points:
                sizes[i] += 1

    rates: list[NDArray[np.float64]] = []
    weights: list[NDArray[np.float64]] = []
    for source, size in zip(sources, sizes, strict=True):
        if isinstance(source, _Fine):
            marginal_rates, marginal_weights = _cut(source, size)
        else:
            marginal_rates, marginal_weights = np.array([source]), np.array([1.0])
        rates.append(marginal_rates)
        weights.append(marginal_weights)

    scenarios: list[Scenario] = []
    for combination in itertools.product(*(range(len(r)) for r in rates)):
        chosen = [float(r[i]) for r, i in zip(rates, combination, strict=True)]
        weight = math.prod(float(w[i]) for w, i in zip(weights, combination, strict=True))
        scenario = Scenario(weight, chosen[0], dict(zip(names, chosen[1:], strict=True)))
        for category in set(categories):
            if scenario.rate(category) <= -1.0:
                raise ValueError(
                    f"a shared inflation scenario gives category {category!r} a rate of "
                    f"{scenario.rate(category):.4g} a year; -100% or less is not allowed"
                )
        scenarios.append(scenario)
    return tuple(scenarios)


def _each_gets(points: int, count: int) -> int:
    """The largest whole `n` with `n ** count <= points`."""
    n = max(int(round(points ** (1.0 / count))), 1)
    while n**count > points:
        n -= 1
    while (n + 1) ** count <= points:
        n += 1
    return n


def _locate(
    distribution: Distribution[Rate], kernels: KernelRegistry, tail_tolerance: float
) -> float | _Fine:
    """A certain rate as its value, or an uncertain one on a fine grid.

    The rate's own `cdf` is searched for the range holding all but `tail_tolerance` of it. A
    range narrower than `_SPREAD` is one certain value; nothing names a family. Otherwise the
    family's kernel puts the range on `FINE_POINTS` points.
    """
    edge = tail_tolerance / 2

    def cdf(x: float) -> float:
        return distribution.cdf(Rate(x))

    # A rate of -100% a year or less has no inflation factor, so the search starts above it.
    below = -1.0
    if cdf(below) > edge:
        raise ValueError(
            f"more than {edge} of a shared inflation rate lies at -100% a year or less"
        )
    above = 1.0
    for _ in range(_MAX_DOUBLINGS):
        if cdf(above) >= 1 - edge:
            break
        above *= 2
    else:
        raise ValueError(f"more than {edge} of a shared inflation rate lies beyond reach")

    # low: the largest rate with at most `edge` of the probability below it
    lower, upper = below, above
    for _ in range(_BISECTIONS):
        middle = (lower + upper) / 2
        if middle in (lower, upper):
            break
        lower, upper = (middle, upper) if cdf(middle) <= edge else (lower, middle)
    low = lower
    # high: the smallest rate with all but `edge` of the probability at or below it
    lower, upper = low, above
    for _ in range(_BISECTIONS):
        middle = (lower + upper) / 2
        if middle in (lower, upper):
            break
        lower, upper = (lower, middle) if cdf(middle) >= 1 - edge else (middle, upper)
    high = upper

    if high - low <= _SPREAD:
        # the search ends a hair off a round value such as 0 or 0.02; use the round one if it holds
        snapped = round(high, 13)
        return snapped if cdf(snapped) >= 1 - edge else high

    kernel: Kernel[Rate] = kernels.get(distribution.family)
    grid = Grid(Unit.RATE, (high - low) / (FINE_POINTS - 1), FINE_POINTS, start=low)
    pmf = kernel.discretise(distribution, grid)
    # a cell's probability sits on its upper point; its rate is taken at the cell's middle
    return _Fine(low, high, grid.points() - grid.step / 2, pmf.probabilities / pmf.total)


def _cut(fine: _Fine, size: int) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """The `size`-point Gauss rule of the fine grid's distribution: points and weights that give
    its mean, its variance and every moment up to degree `2 * size - 1` exactly, with all points
    inside its range and all weights positive. Fewer points come back if the distribution has
    fewer: a fine grid with at most `size` points of probability is returned as it is.
    """
    keep = fine.weights > 0
    x, w = fine.midpoints[keep], fine.weights[keep]
    if len(x) <= size:
        return x, w
    # Lanczos on diag(x) from sqrt(w) gives the Jacobi matrix of the orthogonal polynomials
    # of the distribution; its eigenvalues are the points and the squared first components
    # of its eigenvectors the weights (Golub-Welsch). Reorthogonalised, as `size` is small.
    scale = float(np.ptp(x))
    basis = [np.sqrt(w)]
    alphas: list[float] = []
    betas: list[float] = []
    for i in range(size):
        vector = x * basis[-1]
        alphas.append(float(np.dot(basis[-1], vector)))
        for _ in range(2):
            for b in basis:
                vector = vector - np.dot(b, vector) * b
        if i == size - 1:
            break
        beta = float(np.linalg.norm(vector))
        if beta < 1e-12 * scale:  # the distribution has no more points than this
            break
        betas.append(beta)
        basis.append(vector / beta)
    jacobi = np.diag(alphas) + np.diag(betas, 1) + np.diag(betas, -1)
    points, vectors = np.linalg.eigh(jacobi)
    weights = vectors[0] ** 2
    return points, weights / weights.sum()


def inflation_factors(
    rate: float, grid: Grid, cost_as_of: date, start: date
) -> NDArray[np.float64]:
    """How much a cost of `cost_as_of` has grown at each point of the time `grid`, at `rate` a
    year compounded annually: `(1 + rate) ** years`, with years counted from `cost_as_of` to the
    point's date (`start` plus the point's days, 365.25 to the year). It is below 1 for a point
    before `cost_as_of`. `ValueError` for a rate of -100% or less, or a factor too big to hold.
    """
    if grid.unit is not Unit.TIME:
        raise ValueError("inflation factors go on a TIME grid")
    if rate <= -1.0:
        raise ValueError(f"an inflation rate of {rate:.4g} a year gives no factor")
    years = ((start - cost_as_of).days + grid.points()) / _DAYS_PER_YEAR
    with np.errstate(over="ignore"):
        factors = np.exp(years * math.log1p(rate))
    if not np.all(np.isfinite(factors)):
        raise ValueError(f"an inflation rate of {rate:.4g} a year is too large for the horizon")
    return np.asarray(factors, dtype=np.float64)


def factor_bounds(
    rates: Iterable[float], grid: Grid, cost_as_of: date, start: date
) -> tuple[float, float]:
    """The smallest and the largest inflation factor over the `rates` and every point of the
    time `grid`: what `SpendBound.inflated` needs, so the money grid holds the inflated spend
    of every scenario."""
    curves = [inflation_factors(rate, grid, cost_as_of, start) for rate in rates]
    if not curves:
        raise ValueError("factor_bounds needs at least one rate")
    return min(float(c.min()) for c in curves), max(float(c.max()) for c in curves)


def inflate_spend(
    spend: AssetSpend,
    counts: ReplacementCounts,
    factors: NDArray[np.float64],
    ends: Sequence[int],
    tail_tolerance: float,
) -> AssetSpend:
    """One scenario's spend of an asset: `spend` (without inflation) scaled by `factors`.

    `factors` is the scenario's inflation curve on the time grid of `counts` (from
    `inflation_factors`) and `ends` the period ends `spend` was built with. A replacement is
    inflated by the factor of its own date, but its date is not known inside a period or a
    cumulative total, so each spend is scaled by one factor: the average of `factors` over the
    dates the asset is expected to be replaced in, weighted by how likely a replacement is on
    each date (`renewal density`). That keeps the expected spend exact, per period and
    cumulatively, and the two views agree: the cumulative expectation is the sum of the
    per-period ones. What it leaves out is how the count and the dates go together, which
    understates the upper tail of cumulative spend, and the factors' spread inside a period;
    architecture.md, step 4, says how large that can be.

    Scaling spreads each point's probability over the two grid points around its new money
    (the mean is kept). `ValueError` is raised if more than `tail_tolerance` of the probability
    goes past the end of the money grid, which `SpendBound.inflated` is there to prevent.
    """
    # a view that was not built is empty, and stays empty
    if any(len(built) not in (0, len(ends)) for built in (spend.per_period, spend.cumulative)):
        raise ValueError("ends must be the period ends the spend was built with")
    per_period, cumulative = period_factors(counts, factors, ends)
    return AssetSpend(
        per_period=tuple(
            _scale(pmf, factor, tail_tolerance)
            for pmf, factor in zip(spend.per_period, per_period, strict=False)
        ),
        cumulative=tuple(
            _scale(pmf, factor, tail_tolerance)
            for pmf, factor in zip(spend.cumulative, cumulative, strict=False)
        ),
    )


def period_factors(
    counts: ReplacementCounts, factors: NDArray[np.float64], ends: Sequence[int]
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """The one factor that scales each period's spend and each cumulative spend of an asset:
    `(per_period, cumulative)`, one of each per period end. See `inflate_spend` for what the
    factor is. They depend on the counts and the scenario only, not on the money grid, so they
    can be found once and used for each period as its spend is built (`scale_window`).
    """
    size = counts.grid.size
    if factors.shape != (size,):
        raise ValueError(f"expected {size} factors, got shape {factors.shape}")
    density = np.maximum(np.diff(counts.at_least.sum(axis=0), prepend=0.0), 0.0)

    def average(first: int, last: int) -> float:
        """The factors over points `first` .. `last`, weighted by `density`."""
        weight = float(density[first : last + 1].sum())
        if weight <= 0.0:  # no replacement can happen there, so the spend is 0 whatever the factor
            return float(factors[last])
        return float(np.dot(density[first : last + 1], factors[first : last + 1]) / weight)

    starts = (0, *(end + 1 for end in ends[:-1]))
    return (
        tuple(average(first, last) for first, last in zip(starts, ends, strict=True)),
        tuple(average(0, last) for last in ends),
    )


def _scale(pmf: Pmf, factor: float, tail_tolerance: float) -> Pmf:
    """`pmf` with every amount multiplied by `factor`, on the same grid."""
    grid = pmf.grid
    if grid.unit is not Unit.MONEY or grid.start != 0.0:
        raise ValueError("the spend goes on a MONEY grid that starts at 0")
    scaled = scale_window(SpendWindow(0, pmf.probabilities), factor, grid.size, tail_tolerance)
    return scaled.to_pmf(grid)


def scale_window(
    window: SpendWindow, factor: float, size: int, tail_tolerance: float
) -> SpendWindow:
    """`window` with every amount multiplied by `factor`, on a money grid of `size` points.

    Each point's probability is spread over the two grid points around its new amount (so the
    mean is kept). `ValueError` is raised if more than `tail_tolerance` of it goes past the grid.
    """
    length = window.probabilities.size
    # where each point goes, in grid steps
    positions = (window.start + np.arange(length, dtype=np.float64)) * factor
    # A point that lands on a grid point up to rounding (a factor of 1 that came out as
    # 0.9999999999999999) stays on it instead of leaking a hair of probability to its neighbour.
    nearest = np.rint(positions)
    positions = np.where(np.abs(positions - nearest) < 1e-9, nearest, positions)
    below = np.minimum(np.floor(positions), size).astype(np.intp)  # `size` is past the last point
    share = np.where(below < size, positions - below, 0.0)  # the part that goes to the point above
    above = np.minimum(below + 1, size)
    probabilities = window.probabilities
    if length == 0:
        return window
    base = int(below[0])  # `positions` rise with the point, so this is where the result starts
    top = int(above[-1])
    scaled = np.bincount(
        below - base, weights=probabilities * (1 - share), minlength=top - base + 1
    )
    scaled += np.bincount(above - base, weights=probabilities * share, minlength=top - base + 1)
    lost = float(scaled[size - base]) if top >= size else 0.0
    if lost > tail_tolerance + 1e-12:
        raise ValueError(
            f"{lost:.3g} of the spend moves past the money grid when inflated by {factor:.4g}; "
            "build the grid with SpendBound.inflated"
        )
    kept = scaled[: max(0, min(size, top + 1) - base)]
    return SpendWindow(base, np.clip(kept, 0.0, 1.0))
