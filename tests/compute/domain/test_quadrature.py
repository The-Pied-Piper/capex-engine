"""Shared-assumption quadrature: inflation scenarios, factors, and scaling an asset's spend."""

from collections.abc import Mapping
from datetime import date, timedelta
from decimal import Decimal

import numpy as np
import pytest

from capex_engine.base.distribution import Distribution, Param
from capex_engine.base.families.dirac import Dirac
from capex_engine.base.values import Currency, Money, Rate
from capex_engine.compute.domain.discretiser import Lifetimes
from capex_engine.compute.domain.dollars import AssetSpend, asset_spend, money_grid, spend_bound
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.kernel import KernelRegistry
from capex_engine.compute.domain.pmf import Pmf
from capex_engine.compute.domain.quadrature import (
    Scenario,
    factor_bounds,
    inflate_spend,
    inflation_factors,
    inflation_scenarios,
)
from capex_engine.compute.domain.renewal import replacement_counts
from capex_engine.distributions.dirac.numerics import DiracKernel
from capex_engine.forecast.domain.inflation import CategoryInflation, InflationModel

TOL = 1e-9
USD = Currency("USD")
START = date(2030, 1, 1)


class _UniformRate:
    """Stand-in uncertain rate, spread evenly over [low, high] a year."""

    family = "test-uniform-rate"

    def __init__(self, low: float, high: float) -> None:
        self.low, self.high = low, high

    def cdf(self, x: Rate) -> float:
        return float(np.clip((float(x) - self.low) / (self.high - self.low), 0.0, 1.0))

    def params(self) -> Mapping[str, Param]:
        return {}


class _UniformRateKernel:
    def discretise(self, dist: Distribution[Rate], grid: Grid) -> Pmf:
        assert isinstance(dist, _UniformRate)
        cdf = np.clip((grid.points() - dist.low) / (dist.high - dist.low), 0.0, 1.0)
        return Pmf(grid, np.diff(cdf, prepend=0.0))


def kernels() -> KernelRegistry:
    registry = KernelRegistry()
    registry.register("dirac", DiracKernel())
    registry.register("test-uniform-rate", _UniformRateKernel())
    return registry


def certain(rate: str) -> Dirac[Rate]:
    return Dirac(Rate(rate))


def model(economy: Distribution[Rate], **categories: Distribution[Rate]) -> InflationModel:
    return InflationModel(
        economy=economy,
        categories={name: CategoryInflation(offset) for name, offset in categories.items()},
    )


def scenarios_of(
    inflation: InflationModel,
    categories: list[str | None],
    registry: KernelRegistry,
    points: int,
    tolerance: float,
) -> tuple[Scenario, ...]:
    offsets = {name: c.offset for name, c in inflation.categories.items()}
    return inflation_scenarios(inflation.economy, offsets, categories, registry, points, tolerance)


def scenarios(
    inflation: InflationModel, categories: list[str | None] | None = None, points: int = 16
) -> tuple[Scenario, ...]:
    return scenarios_of(inflation, categories or [None], kernels(), points, TOL)


def weighted_mean(values: list[float], found: tuple[Scenario, ...]) -> float:
    return sum(v * s.weight for v, s in zip(values, found, strict=True))


def weighted_variance(values: list[float], found: tuple[Scenario, ...]) -> float:
    mean = weighted_mean(values, found)
    return sum((v - mean) ** 2 * s.weight for v, s in zip(values, found, strict=True))


# --- the scenarios ---------------------------------------------------------------------------


def test_a_certain_economy_is_one_scenario_with_exactly_that_rate() -> None:
    (only,) = scenarios(model(certain("0.02")))
    assert only.weight == 1.0
    assert only.economy == 0.02
    assert only.rate(None) == 0.02
    assert dict(only.offsets) == {}


def test_a_certain_offset_is_exact_and_adds_no_scenario() -> None:
    inflation = model(certain("0.02"), trucks=certain("0.005"), homes=certain("0"))
    (only,) = scenarios(inflation, ["trucks", "homes", None])
    assert (only.rate("trucks"), only.rate("homes"), only.rate(None)) == (0.025, 0.02, 0.02)


def test_an_uncertain_economy_keeps_its_mean_and_its_weights_add_up_to_one() -> None:
    found = scenarios(model(_UniformRate(0.0, 0.06)))
    assert len(found) == 16
    assert sum(s.weight for s in found) == pytest.approx(1.0, abs=1e-12)
    assert weighted_mean([s.economy for s in found], found) == pytest.approx(0.03, abs=1e-6)
    assert all(0.0 < s.economy < 0.06 for s in found)
    # the Gauss rule of a uniform rate also keeps its variance, 0.06 ** 2 / 12
    assert weighted_variance([s.economy for s in found], found) == pytest.approx(
        0.06**2 / 12, rel=1e-4
    )
    assert all(s.weight > 0 for s in found)


def test_the_number_of_scenarios_never_exceeds_the_setting() -> None:
    wide = _UniformRate(0.0, 0.06)
    for points in (1, 2, 3, 7, 16, 40):
        assert len(scenarios(model(wide), points=points)) <= points
    two = model(wide, a=_UniformRate(-0.01, 0.01))
    three = model(wide, a=_UniformRate(-0.01, 0.01), b=_UniformRate(-0.02, 0.0))
    for points in (4, 5, 16, 100):
        assert len(scenarios(two, [None, "a"], points)) <= points
    for points in (8, 9, 16, 100):
        assert len(scenarios(three, ["a", "b"], points)) <= points
    assert len(scenarios(three, ["a", "b"], 16)) == 4 * 2 * 2  # the economy takes the spare points


def test_uncertain_assumptions_need_two_points_each() -> None:
    inflation = model(_UniformRate(0.0, 0.06), a=_UniformRate(-0.01, 0.01))
    with pytest.raises(ValueError, match="at least 4 inflation_points"):
        scenarios(inflation, ["a"], points=3)


def test_a_single_point_makes_every_rate_its_mean() -> None:
    inflation = model(_UniformRate(0.0, 0.06), a=_UniformRate(-0.01, 0.03))
    (only,) = scenarios(inflation, ["a"], points=1)
    assert only.economy == pytest.approx(0.03, abs=1e-6)
    assert only.offsets["a"] == pytest.approx(0.01, abs=1e-6)


def test_a_category_nobody_uses_takes_no_points() -> None:
    inflation = model(certain("0.02"), unused=_UniformRate(-0.01, 0.01))
    (only,) = scenarios(inflation, [None])
    assert dict(only.offsets) == {}


def test_assets_of_one_category_see_one_offset_in_every_scenario() -> None:
    inflation = model(certain("0.02"), a=_UniformRate(-0.01, 0.03), b=_UniformRate(-0.01, 0.03))
    both_in_a = scenarios(inflation, ["a", "a"])
    in_a_and_b = scenarios(inflation, ["a", "b"])
    # every scenario has one number per category, so two events of "a" cannot differ
    assert all(set(s.offsets) == {"a"} for s in both_in_a)

    def total_cost_variance(found: tuple[Scenario, ...], first: str, second: str) -> float:
        # two $1,000 replacements ten years out, one in each of the named categories
        grid = Grid(Unit.TIME, 1.0, 3651)
        spent = [
            1000 * (inflation_factors(s.rate(c), grid, START, START)[-1])
            for s in found
            for c in (first, second)
        ]
        by_scenario = [spent[i] + spent[i + 1] for i in range(0, len(spent), 2)]
        return weighted_variance(by_scenario, found)

    shared = total_cost_variance(both_in_a, "a", "a")
    separate = total_cost_variance(in_a_and_b, "a", "b")
    # perfectly shared: Var(2X) = 4 Var(X); independent: Var(X + Y) = 2 Var(X)
    assert shared > 1.5 * separate
    # different categories are independent: no covariance between their offsets
    covariance = sum(
        s.weight * (s.offsets["a"] - 0.01) * (s.offsets["b"] - 0.01) for s in in_a_and_b
    )
    assert covariance == pytest.approx(0.0, abs=1e-12)


def test_the_economy_is_shared_by_every_category() -> None:
    inflation = model(_UniformRate(0.0, 0.06), a=certain("0.01"), b=certain("-0.005"))
    for s in scenarios(inflation, ["a", "b", None]):
        assert s.rate("a") == pytest.approx(s.economy + 0.01)
        assert s.rate("b") == pytest.approx(s.economy - 0.005)
        assert s.rate(None) == s.economy


def test_a_rate_of_minus_100_percent_or_less_is_refused() -> None:
    with pytest.raises(ValueError, match="-100%"):
        scenarios(model(_UniformRate(-1.5, 0.0)))
    with pytest.raises(ValueError, match="-100%"):
        scenarios(model(certain("0.02"), a=certain("-1.5")), ["a"])
    with pytest.raises(ValueError, match="-100%"):
        scenarios(model(_UniformRate(-0.5, 0.5), a=certain("-0.6")), ["a"])


def test_a_category_missing_from_the_model_is_refused() -> None:
    with pytest.raises(ValueError, match="no inflation"):
        scenarios(model(certain("0.02")), ["ghost"])


def test_a_rate_that_cannot_be_bounded_is_refused() -> None:
    class Heavy(_UniformRate):
        def cdf(self, x: Rate) -> float:
            return 0.0 if float(x) < 0 else (0.5 if float(x) < 1e300 else 1.0)

    with pytest.raises(ValueError, match="beyond reach"):
        scenarios(model(Heavy(0.0, 1.0)))


# --- the inflation factor --------------------------------------------------------------------


def test_the_factor_compounds_a_year_at_a_time_from_the_cost_date() -> None:
    grid = Grid(Unit.TIME, 365.25, 11)  # whole years
    factors = inflation_factors(0.03, grid, START, START)
    assert factors == pytest.approx(1.03 ** np.arange(11))
    # a cost dated a year before the start has already grown once
    earlier = inflation_factors(0.03, grid, date(2029, 1, 1), START)
    assert earlier[0] == pytest.approx(1.03 ** (365 / 365.25))
    # a cost dated after the start shrinks to the start
    later = inflation_factors(0.03, grid, START + timedelta(days=366), START)
    assert later[0] < 1.0


def test_a_negative_rate_deflates_and_a_rate_of_minus_100_percent_gives_no_factor() -> None:
    grid = Grid(Unit.TIME, 365.25, 3)
    assert inflation_factors(-0.5, grid, START, START)[2] == pytest.approx(0.25)
    with pytest.raises(ValueError, match="no factor"):
        inflation_factors(-1.0, grid, START, START)
    with pytest.raises(ValueError, match="too large"):
        inflation_factors(1e300, grid, START, START)
    with pytest.raises(ValueError, match="TIME"):
        inflation_factors(0.02, Grid(Unit.MONEY, 1.0, 3), START, START)


def test_factor_bounds_cover_every_rate_and_every_date() -> None:
    grid = Grid(Unit.TIME, 365.25, 31)
    smallest, largest = factor_bounds([0.0, 0.05, -0.02], grid, START, START)
    assert smallest == pytest.approx(0.98**30)
    assert largest == pytest.approx(1.05**30)
    with pytest.raises(ValueError, match="at least one"):
        factor_bounds([], grid, START, START)


# --- scaling an asset's spend ----------------------------------------------------------------


def spike(grid: Grid, index: int) -> Pmf:
    probabilities = np.zeros(grid.size)
    probabilities[index] = 1.0
    return Pmf(grid, probabilities)


def uniform_lifetime(grid: Grid, low: int, high: int) -> Pmf:
    probabilities = np.zeros(grid.size)
    probabilities[low : high + 1] = 1.0 / (high - low + 1)
    return Pmf(grid, probabilities)


def mean_of(pmf: Pmf) -> float:
    return float(np.dot(pmf.probabilities, pmf.grid.points()))


def built_spend(life: Pmf, cost_units: int, ends: list[int], factor_range: tuple[float, float]):  # type: ignore[no-untyped-def]
    """An asset's spend of `cost_units` a replacement on a money grid that holds the inflation."""
    lifetimes = Lifetimes(life, life)
    counts = replacement_counts(lifetimes, TOL)
    cost = Dirac(Money(Decimal(cost_units) / 100, USD))
    registry = kernels()
    bound = spend_bound(cost, counts, 1, registry, TOL).inflated(*factor_range)
    grid = money_grid([bound], None, USD)
    spend = asset_spend(lifetimes, counts, DiracKernel().discretise(cost, grid), ends, TOL)
    return counts, spend


def test_with_a_certain_rate_the_scaled_spend_is_the_cost_grown_by_the_factor() -> None:
    time = Grid(Unit.TIME, 1.0, 3651)
    life = spike(time, 365)  # replaced at 365, 730, ... days
    ends = [364, 729, 3650]
    (only,) = scenarios(model(certain("0.02")))
    factors = inflation_factors(only.economy, time, START, START)
    counts, spend = built_spend(
        life, 100_000, ends, factor_bounds([only.economy], time, START, START)
    )
    scaled = inflate_spend(spend, counts, factors, ends, TOL)

    def amount(pmf: Pmf) -> float:
        assert pmf.total == pytest.approx(1.0)
        return mean_of(pmf)

    assert amount(scaled.per_period[0]) == pytest.approx(0.0)  # the first replacement is at 365
    assert amount(scaled.per_period[1]) == pytest.approx(100_000 * factors[365], rel=1e-9)
    expected = sum(100_000 * factors[365 * n] for n in range(1, 11))
    assert amount(scaled.cumulative[2]) / expected == pytest.approx(1.0, rel=1e-3)
    # the cumulative expectation is the sum of the per-period ones
    assert amount(scaled.cumulative[2]) == pytest.approx(
        sum(amount(p) for p in scaled.per_period), rel=1e-9
    )


def test_an_uncertain_rate_gives_the_analytic_expected_cost() -> None:
    time = Grid(Unit.TIME, 1.0, 3651)
    life = spike(time, 3650)  # one replacement, at the end of the ten years
    ends = [3650]
    found = scenarios(model(_UniformRate(0.0, 0.06)))
    low, high = factor_bounds([s.economy for s in found], time, START, START)
    counts, spend = built_spend(life, 100_000, ends, (low, high))
    expected = 0.0
    for s in found:
        factors = inflation_factors(s.economy, time, START, START)
        expected += s.weight * mean_of(
            inflate_spend(spend, counts, factors, ends, TOL).cumulative[0]
        )
    years = 3650 / 365.25
    # E[(1 + r) ** y] for r uniform on [0, 0.06]
    analytic = 100_000 * (1.06 ** (years + 1) - 1) / ((years + 1) * 0.06)
    assert expected == pytest.approx(analytic, rel=5e-4)
    # a certain rate at the mean would understate it (Jensen): the spread is what is paid for
    assert expected > 100_000 * 1.03**years


def test_the_expected_spend_matches_a_monte_carlo_of_the_whole_process() -> None:
    time = Grid(Unit.TIME, 1.0, 10_958)  # thirty years
    life = uniform_lifetime(time, 3000, 5000)  # 8.2 to 13.7 years
    ends = [3649, 7299, 10_957]
    found = scenarios(model(_UniformRate(0.0, 0.06)))
    low, high = factor_bounds([s.economy for s in found], time, START, START)
    counts, spend = built_spend(life, 100_000, ends, (low, high))
    cumulative = np.zeros(len(ends))
    per_period = np.zeros(len(ends))
    for s in found:
        factors = inflation_factors(s.economy, time, START, START)
        scaled = inflate_spend(spend, counts, factors, ends, TOL)
        cumulative += s.weight * np.array([mean_of(p) for p in scaled.cumulative])
        per_period += s.weight * np.array([mean_of(p) for p in scaled.per_period])

    rng = np.random.default_rng(7)
    paths = 200_000
    rate = rng.uniform(0.0, 0.06, paths)
    times = np.cumsum(rng.integers(3000, 5001, size=(paths, 5)), axis=1)  # five lifetimes cover 30y
    cost = 100_000 * np.where(times <= 10_957, (1 + rate[:, None]) ** (times / 365.25), 0.0)
    for i, end in enumerate(ends):
        mc = float(np.where(times <= end, cost, 0.0).sum() / paths)
        assert cumulative[i] == pytest.approx(mc, rel=0.01)
    assert cumulative == pytest.approx(np.cumsum(per_period), rel=1e-6)


def test_the_scaled_spend_keeps_its_probability_and_its_shape_for_a_factor_of_one() -> None:
    time = Grid(Unit.TIME, 1.0, 1001)
    life = uniform_lifetime(time, 100, 300)
    ends = [500, 1000]
    counts, spend = built_spend(life, 100_000, ends, (1.0, 1.0))
    scaled = inflate_spend(spend, counts, np.ones(time.size), ends, TOL)
    for before, after in zip(
        spend.cumulative + spend.per_period, scaled.cumulative + scaled.per_period, strict=True
    ):
        assert after.probabilities == pytest.approx(before.probabilities, abs=1e-15)


def test_a_spend_pushed_past_the_money_grid_is_refused_unless_the_bound_allows_for_it() -> None:
    time = Grid(Unit.TIME, 1.0, 3651)
    life = spike(time, 3650)
    ends = [3650]
    counts, spend = built_spend(life, 100_000, ends, (1.0, 1.0))  # a grid with no room to grow
    with pytest.raises(ValueError, match="past the money grid"):
        inflate_spend(spend, counts, np.full(time.size, 2.0), ends, TOL)
    counts, roomy = built_spend(life, 100_000, ends, (1.0, 2.0))
    scaled = inflate_spend(roomy, counts, np.full(time.size, 2.0), ends, TOL)
    assert mean_of(scaled.cumulative[0]) == pytest.approx(200_000)


def test_inflated_bounds_scale_the_mean_down_and_the_largest_cost_up() -> None:
    life = spike(Grid(Unit.TIME, 1.0, 101), 10)
    counts = replacement_counts(Lifetimes(life, life), TOL)
    bound = spend_bound(Dirac(Money(Decimal(1000), USD)), counts, 1, kernels(), TOL)
    bigger = bound.inflated(0.5, 4.0)
    assert bigger.max_cost == bound.max_cost  # the cost is put on the grid before it is scaled
    assert bigger.inflation == 4.0
    assert bound.inflated(0.5, 0.9).inflation == 1.0
    assert bigger.mean_cost == bound.mean_cost
    assert bigger.replacements == bound.replacements
    with pytest.raises(ValueError, match="smallest <= largest"):
        bound.inflated(2.0, 1.0)


def test_mismatched_inputs_are_refused() -> None:
    time = Grid(Unit.TIME, 1.0, 101)
    life = spike(time, 10)
    counts, spend = built_spend(life, 100_000, [50, 100], (1.0, 1.0))
    with pytest.raises(ValueError, match="factors"):
        inflate_spend(spend, counts, np.ones(5), [50, 100], TOL)
    with pytest.raises(ValueError, match="period ends"):
        inflate_spend(spend, counts, np.ones(101), [100], TOL)


class _ExponentialRate:
    """Stand-in skewed rate: 0 plus an exponential with mean 2% a year."""

    family = "exponential-rate"

    def cdf(self, x: Rate) -> float:
        return 0.0 if float(x) <= 0 else float(1 - np.exp(-float(x) / 0.02))

    def params(self) -> Mapping[str, Param]:
        return {}


class _ExponentialRateKernel:
    def discretise(self, dist: Distribution[Rate], grid: Grid) -> Pmf:
        cdf = np.where(grid.points() <= 0, 0.0, 1 - np.exp(-grid.points() / 0.02))
        return Pmf(grid, np.diff(cdf, prepend=0.0))


def test_a_skewed_rate_keeps_its_spread_at_few_points() -> None:
    registry = kernels()
    registry.register("exponential-rate", _ExponentialRateKernel())
    inflation = model(_ExponentialRate())
    for points in (2, 4, 16):
        found = scenarios_of(inflation, [None], registry, points, TOL)
        rates = [s.economy for s in found]
        assert len(found) == points
        assert weighted_mean(rates, found) == pytest.approx(0.02, rel=1e-3)
        # the standard deviation of an exponential is its mean
        assert weighted_variance(rates, found) ** 0.5 == pytest.approx(0.02, rel=1e-2)


def test_a_cost_that_is_not_a_whole_number_of_steps_still_fits_the_inflated_grid() -> None:
    time = Grid(Unit.TIME, 1.0, 3651)
    life = spike(time, 3650)
    found = scenarios(model(_UniformRate(0.0, 0.12)))
    low, high = factor_bounds([s.economy for s in found], time, START, START)
    for cost_units in (100_050, 100_049, 99_999, 123_457):
        counts, spend = built_spend(life, cost_units, [3650], (low, high))
        for s in found:
            factors = inflation_factors(s.economy, time, START, START)
            scaled = inflate_spend(spend, counts, factors, [3650], TOL)
            assert scaled.cumulative[0].total == pytest.approx(1.0)


def test_the_grid_still_holds_the_uninflated_spend_when_every_factor_is_below_one() -> None:
    time = Grid(Unit.TIME, 1.0, 3651)
    life = spike(time, 3650)
    counts, spend = built_spend(life, 100_000, [3650], (0.5, 0.9))
    scaled = inflate_spend(spend, counts, np.full(time.size, 0.7), [3650], TOL)
    assert mean_of(scaled.cumulative[0]) == pytest.approx(70_000)


def test_a_view_that_was_not_built_stays_empty() -> None:
    time = Grid(Unit.TIME, 1.0, 3651)
    life = spike(time, 365)
    ends = [364, 729, 3650]
    (only,) = scenarios(model(certain("0.02")))
    factors = inflation_factors(only.economy, time, START, START)
    counts, spend = built_spend(
        life, 100_000, ends, factor_bounds([only.economy], time, START, START)
    )
    both = inflate_spend(spend, counts, factors, ends, TOL)
    for kept, dropped in (("per_period", "cumulative"), ("cumulative", "per_period")):
        half = AssetSpend(
            per_period=spend.per_period if kept == "per_period" else (),
            cumulative=spend.cumulative if kept == "cumulative" else (),
        )
        scaled = inflate_spend(half, counts, factors, ends, TOL)
        assert getattr(scaled, dropped) == ()
        assert getattr(scaled, kept) == getattr(both, kept)
