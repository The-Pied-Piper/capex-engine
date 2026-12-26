"""A Monte Carlo simulator of the `Portfolio` model: the test oracle for `forecast()`.

Nothing in `src/` samples (architecture.md, "How the calculation works"). This module plays the
model out path by path, with no convolution, no FFT and no quadrature, so that it shares no
numerical method with the pipeline it checks. It is used by `test_monte_carlo.py` and is not a
test module itself.

What one path does, for every event and every unit of its `quantity`:

1. Draw the shared inflation rates once for the path: the economy's rate, and one offset for each
   category (assets in a category share their offset, as in step 4).
2. Draw the asset's current age and its first lifetime given that it has survived to that age
   (the asset is not new), then each later lifetime from the full distribution.
3. At each replacement draw a cost, scale it by `(1 + rate) ** years` for the replacement's date
   (so each replacement gets its own inflation factor, which the pipeline's one factor per period
   or window does not), and add it to the period the replacement falls in.

The model is on the pipeline's daily grid, so that the comparison tests the pipeline and not the
grid: each age and each lifetime is rounded up to a whole day (the pipeline puts the probability
of a day on the day's last point), and a replacement belongs to the period whose last day is at
or after its day, or to none past the horizon.

Draws come from `Generator.random()` (uniform numbers) and the inverse of each family's CDF.
NumPy's family samplers (`weibull`, `exponential`, ...) are not promised to give the same
numbers across NumPy versions, and the uniform stream of a seeded generator is the simplest
thing to rely on, though NumPy does not promise it either. The test does not need the exact
paths: its tolerances hold under other seeds, so a changed stream gives different, equally
agreeing paths.

The test-only families at the end (a Weibull cost, uniform lifetimes and uniform rates) stand in
for what the plugins lack: they give Dirac and Weibull lifetimes, certain costs and rates, and a
lognormal lifetime, which the oracle does not sample (it raises `ValueError`).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date

import numpy as np
from numpy.typing import NDArray

from capex_engine.distributions.dirac.kernel import DiracKernel
from capex_engine.distributions.dirac.model import Dirac
from capex_engine.distributions.weibull.kernel import WeibullKernel
from capex_engine.distributions.weibull.model import Weibull
from capex_engine.domain.model import (
    CapexEvent,
    Distribution,
    Duration,
    ForecastSettings,
    Money,
    Param,
    Portfolio,
    Rate,
    ReserveForecast,
)
from capex_engine.domain.numerics import Grid, KernelRegistry, Pmf

Floats = NDArray[np.float64]

DAYS_PER_YEAR = 365.25
"""The pipeline counts the years of a date from `cost_as_of` in days over 365.25."""


# --- test-only families --------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class WeibullCost:
    """A replacement cost that is Weibull: `shape` and `scale` (a `Money`) as for a lifetime."""

    shape: float
    scale: Money
    family = "test-weibull-cost"

    def cdf(self, x: Money) -> float:
        scale = float(self.scale.amount)
        return -math.expm1(-((max(float(x.amount), 0.0) / scale) ** self.shape))

    def params(self) -> Mapping[str, Param]:
        return {"shape": self.shape, "scale": self.scale}


class WeibullCostKernel:
    def discretise(self, dist: Distribution[Money], grid: Grid) -> Pmf:
        assert isinstance(dist, WeibullCost)
        scale = float(dist.scale.amount.scaleb(dist.scale.currency.decimals))  # smallest units
        cdf = -np.expm1(-((grid.points() / scale) ** dist.shape))
        return Pmf(grid, np.diff(cdf, prepend=0.0))


@dataclass(frozen=True, slots=True)
class UniformLifetime:
    """A lifetime spread evenly over `low` to `high` days."""

    low: Duration
    high: Duration
    family = "test-uniform-lifetime"

    def cdf(self, x: Duration) -> float:
        low, high = float(self.low.days), float(self.high.days)
        return float(np.clip((float(x.days) - low) / (high - low), 0.0, 1.0))

    def params(self) -> Mapping[str, Param]:
        return {"low": self.low, "high": self.high}


class UniformLifetimeKernel:
    def discretise(self, dist: Distribution[Duration], grid: Grid) -> Pmf:
        assert isinstance(dist, UniformLifetime)
        low, high = float(dist.low.days), float(dist.high.days)
        cdf = np.clip((grid.points() - low) / (high - low), 0.0, 1.0)
        return Pmf(grid, np.diff(cdf, prepend=0.0))


@dataclass(frozen=True, slots=True)
class UniformRate:
    """A rate spread evenly over `low` to `high` a year (one draw, shared by every asset)."""

    low: Rate
    high: Rate
    family = "test-uniform-rate"

    def cdf(self, x: Rate) -> float:
        low, high = float(self.low), float(self.high)
        return float(np.clip((float(x) - low) / (high - low), 0.0, 1.0))

    def params(self) -> Mapping[str, Param]:
        return {"low": self.low, "high": self.high}


class UniformRateKernel:
    def discretise(self, dist: Distribution[Rate], grid: Grid) -> Pmf:
        assert isinstance(dist, UniformRate)
        low, high = float(dist.low), float(dist.high)
        cdf = np.clip((grid.points() - low) / (high - low), 0.0, 1.0)
        return Pmf(grid, np.diff(cdf, prepend=0.0))


def kernels() -> KernelRegistry:
    """The plugins' kernels (Dirac and Weibull) and those of the test-only families."""
    registry = KernelRegistry()
    registry.register("dirac", DiracKernel())
    registry.register("weibull", WeibullKernel())
    registry.register(WeibullCost.family, WeibullCostKernel())
    registry.register(UniformLifetime.family, UniformLifetimeKernel())
    registry.register(UniformRate.family, UniformRateKernel())
    return registry


# --- sampling ------------------------------------------------------------------------------


type Dist = Distribution[Duration] | Distribution[Money] | Distribution[Rate]


def _draw(dist: Dist, u: Floats) -> Floats:
    """Values of `dist` for the uniform numbers `u`, by the inverse of its CDF. Durations are in
    days, money in the currency's units and rates a year. `ValueError` for a family the oracle
    does not know."""
    return _draw_above(dist, u, -math.inf)


def _draw_above(dist: Dist, u: Floats, floor: Floats | float) -> Floats:
    """Values of `dist` given that they are above `floor` (days, one for each draw or one for
    all; `-inf` for no condition), by the inverse of the conditional CDF."""
    if isinstance(dist, Dirac):
        value = dist.value
        if isinstance(value, Duration):
            number = float(value.days)
        elif isinstance(value, Money):
            number = float(value.amount)
        else:
            number = float(value)
        return np.asarray(np.maximum(np.full(u.shape, number), floor))
    if isinstance(dist, Weibull):
        scale, delay = float(dist.scale.days), float(dist.delay.days)
        aged = (np.maximum(floor - delay, 0.0) / scale) ** dist.shape  # the hazard already used up
        return np.asarray(delay + scale * (aged - np.log(u)) ** (1.0 / dist.shape))
    if isinstance(dist, WeibullCost):
        scale = float(dist.scale.amount)
        return np.asarray(scale * (-np.log(u)) ** (1.0 / dist.shape))
    if isinstance(dist, UniformLifetime):
        low, high = float(dist.low.days), float(dist.high.days)
        start = np.maximum(low, floor)  # past the top: replaced at once, at the floor
        return np.asarray(start + u * np.maximum(high - start, 0.0))
    if isinstance(dist, UniformRate):
        low, high = float(dist.low), float(dist.high)
        return np.asarray(low + u * (high - low))
    raise ValueError(f"the oracle cannot sample family {dist.family!r}")


# --- the simulation ------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Simulation:
    """The spend of every path: `per_period[j, k]` is path `k`'s spend in period `j`, and
    `cumulative[j, k]` its spend from the start to the end of period `j`, in currency units."""

    per_period: Floats
    cumulative: Floats

    @property
    def paths(self) -> int:
        return int(self.per_period.shape[1])


def period_ends(result: ReserveForecast, start: date) -> list[int]:
    """The day, counted from `start`, on which each reporting period ends (inclusive), read from
    the dates `forecast()` reports, so the oracle uses the pipeline's periods and no code of it."""
    return [(d.end - start).days + 1 for d in result.per_period]


def simulate(
    portfolio: Portfolio,
    settings: ForecastSettings,
    ends: Sequence[int],
    paths: int,
    seed: int,
) -> Simulation:
    """Play the portfolio out `paths` times and total each path's spend by period.

    `ends` are the last days of the periods (see `period_ends`); the last one is the horizon,
    and a replacement after it is not counted. The same `seed` gives the same numbers.
    """
    rng = np.random.default_rng(seed)
    horizon = ends[-1]
    ends_array = np.asarray(ends)
    per_period = np.zeros((len(ends), paths))

    def uniform(count: int) -> Floats:
        # 1 - random() is in (0, 1], so a logarithm of it is never infinite
        return np.asarray(1.0 - rng.random(count))

    # the shared rates: one economy draw for the path, one offset for each category
    economy = _draw(portfolio.inflation.economy, uniform(paths))
    offsets: dict[str, Floats] = {
        category: _draw(layer.offset, uniform(paths))
        for category, layer in portfolio.inflation.categories.items()
    }
    for event in portfolio.events:
        rate = economy + offsets[event.category] if event.category in offsets else economy
        _add_event(per_period, event, rate, settings.start, ends_array, horizon, uniform, paths)
    return Simulation(per_period=per_period, cumulative=np.cumsum(per_period, axis=0))


def _add_event(
    per_period: Floats,
    event: CapexEvent,
    rate: Floats,
    start: date,
    ends: NDArray[np.int64],
    horizon: int,
    uniform: Callable[[int], Floats],
    paths: int,
) -> None:
    """Add the spend of every unit of `event` into `per_period`."""
    periods = per_period.shape[0]
    offset_days = (start - event.cost_as_of).days  # the date of day 0, in days after cost_as_of
    for _ in range(event.quantity):
        # age and first lifetime: the age rounds up to a whole day, and the lifetime is drawn
        # given that the asset survived past that day, then rounds up to a whole day too
        age = np.ceil(_draw(event.current_age, uniform(paths)))
        life = _draw_above(event.lifetime, uniform(paths), age)
        day = np.ceil(life) - age
        alive = np.arange(paths)
        while alive.size:
            day_alive = day[alive]
            inside = day_alive <= horizon
            alive = alive[inside]
            if not alive.size:
                break
            day_alive = day_alive[inside]
            cost = _draw(event.cost, uniform(alive.size))
            years = (offset_days + day_alive) / DAYS_PER_YEAR
            amount = cost * (1.0 + rate[alive]) ** years
            period = np.searchsorted(ends, day_alive, side="left")
            flat = np.bincount(period * paths + alive, weights=amount, minlength=periods * paths)
            per_period += flat.reshape(periods, paths)
            later = np.ceil(_draw(event.lifetime, uniform(alive.size)))
            day = day.copy()
            day[alive] = day_alive + later


# --- the comparison ------------------------------------------------------------------------

LEVELS = (0.5, 0.9, 0.95, 0.99)
"""The quantile levels the comparison checks: P50, P90, P95 and P99."""


@dataclass(frozen=True, slots=True)
class Tolerance:
    """How far `forecast()` may differ from the simulation.

    `mean_rel`: the relative gap allowed in an expected spend. The money grid rounds each cost
    up by less than 0.5% of the smallest mean cost, which overstates a mean by less than 0.5%
    (architecture.md, step 3), so 0.6% leaves a little for the rest.

    `sigmas`: how many standard errors of the simulation are allowed on top, for the expected
    spend (its standard error) and for each quantile (the width, in probability, of the band
    around the level that the simulation's quantiles are read from).

    `quantile_rel`: the relative slack on a quantile beyond that band, for the same rounding.

    `cumulative_gap`: the extra relative gap allowed, either way, on the *quantiles* of
    cumulative spend. It is 0 except for the cases that inflation affects (issue #80): the
    pipeline scales a cumulative window by one inflation factor, which keeps the mean exact
    and reads the upper quantiles low (and some middle ones high, where the count of
    replacements by a date and the dates they fall on go together). It never applies to an
    expected spend.

    `period_gap`: the same, for the quantiles of per-period spend with inflation. The pipeline
    scales a period by one factor, but the factor changes across the period (about the rate times
    the period's length), which smears a quantile by about half of that either way (step 4,
    "What the one factor leaves out", (a)).
    """

    mean_rel: float = 0.006
    sigmas: float = 4.0
    quantile_rel: float = 0.01
    cumulative_gap: float = 0.0
    period_gap: float = 0.0


def compare(result: ReserveForecast, simulation: Simulation, tolerance: Tolerance) -> list[str]:
    """The disagreements between `result` and `simulation`, one line each (empty if none).

    The expected spend of every period is compared, per period and cumulatively; at each of
    `LEVELS`, the quantile of every period is checked to lie between the simulation's
    quantiles a few standard errors either side of the level, widened by the tolerances. A band
    and not a point, because the spend is often discrete (a certain cost makes it jump by the
    cost), and the simulation's quantile can sit on either side of a jump that the pipeline puts
    on the other.
    """
    problems: list[str] = []
    n = simulation.paths
    views = (
        ("per period", result.per_period, simulation.per_period, tolerance.period_gap),
        ("cumulative", result.cumulative, simulation.cumulative, tolerance.cumulative_gap),
    )
    for name, periods, samples, gap in views:
        for j, distribution in enumerate(periods):
            draws = samples[j]
            mean = float(draws.mean())
            standard_error = float(draws.std(ddof=1)) / math.sqrt(n)
            expected = float(distribution.expected.amount)
            allowed = tolerance.mean_rel * mean + tolerance.sigmas * standard_error + 0.01
            if abs(expected - mean) > allowed:
                problems.append(
                    f"{name} period {j}: expected {expected:.2f}, simulated {mean:.2f} "
                    f"(allowed {allowed:.2f})"
                )
            for level in LEVELS:
                width = tolerance.sigmas * math.sqrt(level * (1 - level) / n)
                low = float(np.quantile(draws, max(level - width, 0.0), method="inverted_cdf"))
                high = float(np.quantile(draws, min(level + width, 1.0), method="inverted_cdf"))
                got = float(distribution.quantile(level).amount)
                floor = low * (1 - tolerance.quantile_rel - gap) - 0.01
                ceiling = high * (1 + tolerance.quantile_rel + gap) + 0.01
                if not floor <= got <= ceiling:
                    problems.append(
                        f"{name} period {j} P{level * 100:g}: engine {got:.2f}, simulated "
                        f"{low:.2f} to {high:.2f} (allowed {floor:.2f} to {ceiling:.2f})"
                    )
    return problems


@dataclass(frozen=True, slots=True)
class Drift:
    """How far one number of `forecast()` is from the simulation: `size` is a share of the
    simulated mean for `measure` "mean", and a probability (0.01 is one percentage point) for a
    quantile such as "P95". `view` is "per period" or "cumulative", `period` the index."""

    view: str
    period: int
    measure: str
    size: float
    direction: str = ""
    """For a quantile, "low" if the engine's amount is below the simulation's and "high" if above
    (a high quantile can only be too high by `1 - level`, so the two need their own bounds)."""


def drifts(result: ReserveForecast, simulation: Simulation) -> list[Drift]:
    """The drift of `result` from `simulation`, for the mean and each of `LEVELS` of every period
    in both views, with the simulation's own noise taken off (four standard errors).

    A quantile drifts by the probability it is off: the engine's amount `g` for the level `p`
    sits in the simulation at probabilities from `below` (spend under `g`) to `above` (spend at
    or under `g`), and the drift is how far `p` lies outside that span. A probability and not a
    share of the amount, because a spend that is discrete (a certain cost) or zero makes a share
    meaningless. The mean's drift is a share of the simulated mean, and a period whose mean is
    under 1% of the final cumulative mean (0.1% of it for the per-period view) is skipped, being
    mostly noise. The last period, when the horizon cuts it shorter than 30 days (a stub), is
    skipped altogether: it holds almost no spend, and the roll-up gives it to a grid point that
    can be days away.
    """
    n = simulation.paths
    final = float(simulation.cumulative[-1].mean())
    found: list[Drift] = []
    views = (
        ("per period", result.per_period, simulation.per_period, 0.1 * final),
        ("cumulative", result.cumulative, simulation.cumulative, final),
    )
    for view, periods, samples, scale in views:
        for j, distribution in enumerate(periods):
            reported = result.per_period[j]
            if j == len(periods) - 1 and (reported.end - reported.start).days + 1 < 30:
                continue
            draws = np.sort(samples[j])
            mean = float(draws.mean())
            if mean >= 0.01 * scale:
                standard_error = float(draws.std(ddof=1)) / math.sqrt(n)
                gap = abs(float(distribution.expected.amount) - mean) - 4.0 * standard_error
                found.append(Drift(view, j, "mean", max(gap, 0.0) / mean))
            for level in LEVELS:
                amount = float(distribution.quantile(level).amount)
                below = float(np.searchsorted(draws, amount - 0.005, side="left")) / n
                above = float(np.searchsorted(draws, amount + 0.005, side="right")) / n
                band = 4.0 * math.sqrt(level * (1 - level) / n)
                low, high = level - above, below - level
                gap = max(low, high, 0.0) - band
                found.append(
                    Drift(
                        view, j, f"P{level * 100:g}", max(gap, 0.0), "low" if low > high else "high"
                    )
                )
    return found
