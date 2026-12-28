"""Dollar mapping: counts into spend per asset, and the shared money grid."""

from collections.abc import Mapping
from decimal import Decimal

import numpy as np
import pytest

from capex_engine.base.distribution import Distribution, Param
from capex_engine.base.families.dirac import Dirac
from capex_engine.base.values import Currency, Money
from capex_engine.compute.domain.discretiser import Lifetimes
from capex_engine.compute.domain.dollars import (
    MAX_MONEY_POINTS,
    RELATIVE_ERROR,
    SpendBound,
    asset_spend,
    money_grid,
    spend_bound,
)
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.kernel import KernelRegistry
from capex_engine.compute.domain.pmf import Pmf
from capex_engine.compute.domain.renewal import ReplacementCounts, replacement_counts
from capex_engine.compute.domain.requests import View
from capex_engine.distributions.dirac.numerics import DiracKernel

TOL = 1e-9
USD = Currency("USD")


def usd(amount: str) -> Money:
    return Money(Decimal(amount), USD)


def time_grid(size: int) -> Grid:
    return Grid(Unit.TIME, 1.0, size)


def spike(grid: Grid, index: int) -> Pmf:
    probabilities = np.zeros(grid.size)
    probabilities[index] = 1.0
    return Pmf(grid, probabilities)


def counts_of(first: Pmf, later: Pmf) -> tuple[Lifetimes, ReplacementCounts]:
    lifetimes = Lifetimes(first, later)
    return lifetimes, replacement_counts(lifetimes, TOL)


def mean_of(pmf: Pmf) -> float:
    return float(np.dot(pmf.probabilities, pmf.grid.points()))


class _Uniform:
    """Stand-in cost spread evenly over [low, high] smallest units."""

    family = "uniform"

    def __init__(self, low: float, high: float) -> None:
        self.low, self.high = low, high

    def cdf(self, x: Money) -> float:
        return 0.0

    def params(self) -> Mapping[str, Param]:
        return {}


class _UniformKernel:
    def discretise(self, dist: Distribution[Money], grid: Grid) -> Pmf:
        assert isinstance(dist, _Uniform)
        cdf = np.clip((grid.points() - dist.low) / (dist.high - dist.low), 0.0, 1.0)
        return Pmf(grid, np.diff(cdf, prepend=0.0))


def kernels() -> KernelRegistry:
    registry = KernelRegistry()
    registry.register("dirac", DiracKernel())
    registry.register("uniform", _UniformKernel())
    return registry


def test_dirac_cost_and_certain_replacement_give_the_exact_amount() -> None:
    grid = time_grid(1001)
    life = spike(grid, 100)  # replaced at 100, 200, ..., 1000
    lifetimes, counts = counts_of(life, life)
    cost = DiracKernel().discretise(Dirac(usd("50")), Grid(Unit.MONEY, 100.0, 1001))  # 5,000 units
    ends = [199, 499, 1000]
    spend = asset_spend(lifetimes, counts, cost, ends, TOL)

    def amount(pmf: Pmf) -> tuple[float, float]:
        (index,) = np.flatnonzero(pmf.probabilities > 1e-9)
        return float(pmf.grid.points()[index]), float(pmf.probabilities[index])

    assert [amount(p) for p in spend.per_period] == [
        pytest.approx(x) for x in [(5000.0, 1.0), (15000.0, 1.0), (30000.0, 1.0)]
    ]
    assert [amount(p) for p in spend.cumulative] == [
        pytest.approx(x) for x in [(5000.0, 1.0), (20000.0, 1.0), (50000.0, 1.0)]
    ]


def test_a_replacement_on_the_boundary_belongs_to_the_period_that_ends_there() -> None:
    grid = time_grid(21)
    life = spike(grid, 10)  # replaced at 10 and 20
    lifetimes, counts = counts_of(life, life)
    cost = spike(Grid(Unit.MONEY, 1.0, 10), 1)
    spend = asset_spend(lifetimes, counts, cost, [10, 20], TOL)
    assert [mean_of(p) for p in spend.per_period] == pytest.approx([1.0, 1.0])
    assert [mean_of(p) for p in spend.cumulative] == pytest.approx([1.0, 2.0])


def _exact_period_counts(first: np.ndarray, later: np.ndarray, ends: list[int]) -> np.ndarray:
    """P(count in each period = n), by walking every path of replacement times."""
    size = len(first)
    result = np.zeros((len(ends), size + 1))

    def period_of(point: int) -> int | None:
        return next((j for j, end in enumerate(ends) if point <= end), None)

    def walk(time: int, probability: float, counts: tuple[int, ...], pmf: np.ndarray) -> None:
        for step in np.flatnonzero(pmf):
            nxt = time + int(step)
            if nxt >= size:
                continue
            period = period_of(nxt)
            walk_counts = list(counts)
            if period is not None:
                walk_counts[period] += 1
            walk(nxt, probability * float(pmf[step]), tuple(walk_counts), later)
        # the walk ends here if the next replacement is beyond the grid
        beyond = probability * (1.0 - float(pmf[: size - time].sum()))
        for j, n in enumerate(counts):
            result[j, n] += beyond

    walk(0, 1.0, (0,) * len(ends), first)
    return result


def test_per_period_spend_matches_an_exhaustive_walk_of_the_renewal_process() -> None:
    size = 10
    grid = time_grid(size)
    rng = np.random.default_rng(7)
    # no mass at point 0: a lifetime of zero would let the walk below replace forever
    first = Pmf(grid, 0.9 * np.r_[0.0, rng.dirichlet(np.ones(size - 1))])
    later = Pmf(grid, 0.95 * np.r_[0.0, rng.dirichlet(np.ones(size - 1))])
    lifetimes, counts = counts_of(first, later)
    ends = [2, 5, 9]
    spend = asset_spend(
        lifetimes, counts, Pmf(Grid(Unit.MONEY, 1.0, 12), np.eye(12)[1]), ends, 1e-12
    )
    exact = _exact_period_counts(first.probabilities, later.probabilities, ends)
    for j, pmf in enumerate(spend.per_period):
        np.testing.assert_allclose(pmf.probabilities[:8], exact[j, :8], atol=1e-6)


def test_first_period_spend_equals_cumulative_spend() -> None:
    grid = time_grid(400)
    pmf = Pmf(grid, np.diff(1 - np.exp(-grid.points() / 90.0), prepend=0.0))
    lifetimes, counts = counts_of(pmf, pmf)
    cost = _UniformKernel().discretise(_Uniform(40, 160), Grid(Unit.MONEY, 1.0, 4000))
    spend = asset_spend(lifetimes, counts, cost, [100, 399], TOL)
    np.testing.assert_allclose(
        spend.per_period[0].probabilities, spend.cumulative[0].probabilities, atol=1e-12
    )


def test_cumulative_is_the_convolution_of_per_period_spend_when_periods_are_independent() -> None:
    # A geometric lifetime is a coin flip at every point, so periods do not affect each other.
    size, p = 120, 0.04
    grid = time_grid(size)
    geometric = Pmf(grid, np.r_[0.0, p * (1 - p) ** np.arange(size - 1)])
    lifetimes, counts = counts_of(geometric, geometric)
    cost = spike(Grid(Unit.MONEY, 1.0, 300), 3)
    ends = [29, 59, 89, 119]
    spend = asset_spend(lifetimes, counts, cost, ends, 1e-12)
    running = spend.per_period[0].probabilities
    for j in range(1, len(ends)):
        running = np.convolve(running, spend.per_period[j].probabilities)[:300]
        np.testing.assert_allclose(running, spend.cumulative[j].probabilities, atol=1e-8)


def test_expected_spend_is_expected_replacements_times_expected_cost() -> None:
    grid = time_grid(2000)
    pmf = Pmf(grid, np.diff(1 - np.exp(-grid.points() / 150.0), prepend=0.0))
    lifetimes, counts = counts_of(pmf, pmf)
    cost = _UniformKernel().discretise(_Uniform(100, 300), Grid(Unit.MONEY, 1.0, 20000))
    spend = asset_spend(lifetimes, counts, cost, [999, 1999], TOL)
    expected_replacements = counts.at_least[:, 1999].sum()
    assert mean_of(spend.cumulative[1]) == pytest.approx(
        expected_replacements * mean_of(cost), rel=1e-6
    )
    total = sum(mean_of(p) for p in spend.per_period)
    assert total == pytest.approx(mean_of(spend.cumulative[1]), rel=1e-4)


def test_a_money_grid_too_short_for_the_most_replacements_raises() -> None:
    grid = time_grid(100)
    life = spike(grid, 10)  # ten replacements, at a cost of 20 each: 200 units needed
    lifetimes, counts = counts_of(life, life)
    cost = spike(Grid(Unit.MONEY, 1.0, 150), 20)
    with pytest.raises(ValueError, match="too short"):
        asset_spend(lifetimes, counts, cost, [99], TOL)


def test_period_ends_must_increase_and_stay_on_the_grid() -> None:
    life = spike(time_grid(20), 5)
    lifetimes, counts = counts_of(life, life)
    cost = spike(Grid(Unit.MONEY, 1.0, 50), 1)
    for ends in ([5, 5], [9, 3], [20], [-1]):
        with pytest.raises(ValueError, match="period ends"):
            asset_spend(lifetimes, counts, cost, ends, TOL)


def test_cost_must_be_on_a_money_grid_from_zero() -> None:
    life = spike(time_grid(20), 5)
    lifetimes, counts = counts_of(life, life)
    with pytest.raises(ValueError, match="MONEY grid"):
        asset_spend(lifetimes, counts, spike(time_grid(20), 1), [19], TOL)
    with pytest.raises(ValueError, match="MONEY grid"):
        asset_spend(
            lifetimes, counts, Pmf(Grid(Unit.MONEY, 1.0, 5, start=1.0), [1, 0, 0, 0, 0]), [19], TOL
        )


def test_cost_tail_stays_in_the_missing_mass() -> None:
    life = spike(time_grid(21), 10)  # replaced at 10 and 20
    lifetimes, counts = counts_of(life, life)
    cost = Pmf(
        Grid(Unit.MONEY, 1.0, 50), np.r_[0.0, 1 - 1e-10, np.zeros(48)]
    )  # a tiny tail is off grid
    spend = asset_spend(lifetimes, counts, cost, [20], TOL)
    assert spend.cumulative[0].total == pytest.approx((1 - 1e-10) ** 2)  # both replacements counted


def test_cost_past_the_end_of_the_money_grid_raises() -> None:
    life = spike(time_grid(101), 10)  # ten replacements, so a cost must sit at point 4 or below
    lifetimes, counts = counts_of(life, life)
    # no cost on the grid at all, or only part of it, or part of it at a point that is too far
    for on_grid in ({}, {10: 1.0}, {20: 1.0}, {5: 0.99}, {4: 0.99}, {4: 0.99, 5: 0.01}):
        probabilities = np.zeros(50)
        for point, share in on_grid.items():
            probabilities[point] = share
        cost = Pmf(Grid(Unit.MONEY, 1.0, 50), probabilities)
        with pytest.raises(ValueError, match="too short"):
            asset_spend(lifetimes, counts, cost, [100], TOL)


def test_a_replacement_at_time_zero_belongs_to_the_first_period() -> None:
    grid = time_grid(21)
    first = spike(grid, 0)  # overdue: replaced at once
    later = spike(grid, 10)
    lifetimes, counts = counts_of(first, later)  # replaced at 0, 10, 20
    spend = asset_spend(lifetimes, counts, spike(Grid(Unit.MONEY, 1.0, 10), 1), [9, 20], TOL)
    assert [mean_of(p) for p in spend.per_period] == pytest.approx([1.0, 2.0])
    assert [mean_of(p) for p in spend.cumulative] == pytest.approx([1.0, 3.0])


# --- the money grid ----------------------------------------------------------------------------


def bound_of(dist: Distribution[Money], quantity: int = 1, replacements: int = 1) -> SpendBound:
    life = spike(time_grid(replacements * 10 + 1), 10)
    return spend_bound(
        dist, replacement_counts(Lifetimes(life, life), TOL), quantity, kernels(), TOL
    )


def test_spend_bound_of_a_dirac_cost() -> None:
    bound = bound_of(Dirac(usd("25000")), quantity=3, replacements=4)
    assert bound.max_cost == pytest.approx(2_500_000, rel=1e-3)
    assert bound.replacements == 12
    assert 0.5 * 2_500_000 <= bound.mean_cost <= 2_500_000


def test_spend_bound_rejects_a_quantity_below_one() -> None:
    with pytest.raises(ValueError, match="quantity"):
        bound_of(Dirac(usd("1")), quantity=0)


def test_automatic_step_is_a_round_number_under_the_error_bound_and_holds_the_total() -> None:
    bounds = [
        bound_of(Dirac(usd("25000")), replacements=5),
        bound_of(Dirac(usd("9000")), quantity=2),
    ]
    grid = money_grid(bounds, None, USD)
    smallest = min(b.mean_cost for b in bounds)
    assert grid.step <= RELATIVE_ERROR * smallest
    assert grid.step > RELATIVE_ERROR * smallest / 2.5
    assert grid.step in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000)
    assert grid.size > sum(b.max_cost * b.replacements for b in bounds) / grid.step


@pytest.mark.parametrize("assets", [1, 10, 100, 1000])
def test_automatic_step_keeps_expected_spend_within_the_relative_bound(assets: int) -> None:
    # Documented range: total spend up to about 21,000 times the smallest mean cost.
    dist = _Uniform(180_000, 420_000)  # $1,800 to $4,200
    bound = bound_of(dist, quantity=assets, replacements=3)
    grid = money_grid([bound], None, USD)
    assert grid.size < MAX_MONEY_POINTS  # not widened
    true_mean = 300_000.0
    rounded = _UniformKernel().discretise(dist, grid)
    assert mean_of(rounded) <= true_mean * (1 + RELATIVE_ERROR)
    assert mean_of(rounded) >= true_mean  # costs are rounded up, never down


def test_automatic_step_widens_instead_of_overflowing() -> None:
    bounds = [SpendBound(mean_cost=1000.0, max_cost=1e9, replacements=1000)]
    grid = money_grid(bounds, None, USD)
    assert 0.99 * MAX_MONEY_POINTS < grid.size <= MAX_MONEY_POINTS
    assert grid.step * grid.size > 1e12


def test_a_given_step_is_used_in_smallest_units_and_must_fit() -> None:
    bounds = [SpendBound(mean_cost=1000.0, max_cost=10_000.0, replacements=10)]
    grid = money_grid(bounds, usd("2.50"), USD)
    assert grid.step == 250.0
    assert grid.size >= 10 * 40 + 1  # ten replacements of up to 40 steps
    with pytest.raises(ValueError, match="grid points"):
        money_grid([SpendBound(1000.0, 1e9, 1000)], usd("0.01"), USD)
    with pytest.raises(ValueError, match="currency"):
        money_grid(bounds, Money(Decimal(1), Currency("EUR")), USD)


def test_the_automatic_grid_holds_the_spend_of_off_grid_costs() -> None:
    # Each cost is rounded up to the grid, so ten replacements need more than ten times the cost.
    for amount in ("123.45", "500.01", "99999.99"):
        dist = Dirac(usd(amount))
        grid_life = spike(time_grid(101), 10)
        lifetimes, counts = counts_of(grid_life, grid_life)
        bound = spend_bound(dist, counts, 1, kernels(), TOL)
        grid = money_grid([bound], None, USD)
        cost = DiracKernel().discretise(dist, grid)
        spend = asset_spend(lifetimes, counts, cost, [100], TOL)
        assert spend.cumulative[0].total == pytest.approx(1.0)


def test_a_given_step_that_does_not_divide_the_cost_still_fits() -> None:
    dist = Dirac(usd("101"))
    life = spike(time_grid(101), 10)
    lifetimes, counts = counts_of(life, life)
    bound = spend_bound(dist, counts, 1, kernels(), TOL)
    grid = money_grid([bound], usd("100"), USD)
    spend = asset_spend(lifetimes, counts, DiracKernel().discretise(dist, grid), [100], TOL)
    assert spend.cumulative[0].total == pytest.approx(1.0)


class _Exponential:
    family = "exponential"

    def cdf(self, x: Money) -> float:
        return 0.0

    def params(self) -> Mapping[str, Param]:
        return {}


class _ExponentialKernel:
    def discretise(self, dist: Distribution[Money], grid: Grid) -> Pmf:
        cdf = 1 - np.exp(-grid.points() / 100_000.0)  # mean $1,000
        return Pmf(grid, np.diff(cdf, prepend=0.0))


def test_a_cost_with_an_unbounded_tail_fits_its_own_grid_and_leaves_the_tail_out() -> None:
    registry = kernels()
    registry.register("exponential", _ExponentialKernel())
    life = spike(time_grid(101), 10)
    lifetimes, counts = counts_of(life, life)
    bound = spend_bound(_Exponential(), counts, 1, registry, TOL)
    # the point holding all but TOL of an exponential is mean * ln(1 / TOL), about 2.07e6
    assert bound.max_cost == pytest.approx(100_000.0 * np.log(1 / TOL), rel=1e-3)
    assert bound.mean_cost == pytest.approx(100_000.0, rel=0.02)
    grid = money_grid([bound], None, USD)
    cost = _ExponentialKernel().discretise(_Exponential(), grid)
    spend = asset_spend(lifetimes, counts, cost, [100], TOL)
    assert spend.cumulative[0].total == pytest.approx(1.0, abs=1e-6)


def test_cost_mass_that_does_not_fit_beyond_the_tolerance_raises() -> None:
    life = spike(time_grid(101), 10)
    lifetimes, counts = counts_of(life, life)
    cost = _ExponentialKernel().discretise(_Exponential(), Grid(Unit.MONEY, 1000.0, 200))
    with pytest.raises(ValueError, match="too short"):
        asset_spend(lifetimes, counts, cost, [100], TOL)


def test_widening_is_exact_for_a_round_cost_and_never_wider_than_needed() -> None:
    # 400,000 units of ten $1,000 replacements: a $1,000 step fits and is exact.
    bounds = [SpendBound(mean_cost=100_000.0, max_cost=100_000.0, replacements=4_000_000)]
    grid = money_grid(bounds, None, USD)
    assert grid.size <= MAX_MONEY_POINTS
    assert grid.step == pytest.approx(100_000.0, rel=1e-9)


def test_more_replacements_than_grid_points_raises() -> None:
    bounds = [SpendBound(mean_cost=1000.0, max_cost=1000.0, replacements=MAX_MONEY_POINTS)]
    with pytest.raises(ValueError, match="cannot fit"):
        money_grid(bounds, None, USD)


def test_cost_tail_beyond_the_grid_is_left_out_of_the_spend() -> None:
    life = spike(time_grid(101), 10)  # ten replacements
    lifetimes, counts = counts_of(life, life)
    probabilities = np.zeros(1000)
    probabilities[5] = 1 - 1e-12
    probabilities[900] = 1e-12  # ten of these would wrap past the 1000-point grid
    spend = asset_spend(
        lifetimes, counts, Pmf(Grid(Unit.MONEY, 1.0, 1000), probabilities), [100], TOL
    )
    assert spend.cumulative[0].probabilities[50] == pytest.approx(1.0)
    assert spend.cumulative[0].probabilities[:50].sum() < 1e-12


def test_no_periods_gives_no_spend() -> None:
    life = spike(time_grid(20), 5)
    lifetimes, counts = counts_of(life, life)
    spend = asset_spend(lifetimes, counts, spike(Grid(Unit.MONEY, 1.0, 5), 1), [], TOL)
    assert spend.per_period == () and spend.cumulative == ()


def test_a_given_step_in_yen_is_in_whole_yen_and_the_automatic_step_is_at_least_one_unit() -> None:
    jpy = Currency("JPY")
    bounds = [SpendBound(mean_cost=50.0, max_cost=60.0, replacements=3)]
    assert money_grid(bounds, Money(Decimal(5), jpy), jpy).step == 5.0
    assert money_grid(bounds, None, jpy).step == 1.0  # 0.5% of 50 would be below one yen


class _RoundingKernel:
    """A cost whose probe grid holds all but 1e-15 by `sum()` but not by `cumsum()`."""

    def __init__(self, tolerance: float) -> None:
        rng = np.random.default_rng(1)
        for _ in range(2):  # the second draw is the first that rounds this way
            p = rng.random(1 << 16)
            p = p / p.sum() * (1 - tolerance * rng.random())
        self.probabilities = p
        assert p.sum() >= 1 - tolerance > np.cumsum(p)[-1]  # the rounding this test is about

    def discretise(self, dist: Distribution[Money], grid: Grid) -> Pmf:
        return Pmf(grid, self.probabilities)


def test_spend_bound_works_when_sum_and_cumsum_round_differently() -> None:
    # At a tolerance near 1e-15 the probe is accepted by its sum, but its running total never
    # reaches 1 - tolerance, and the bound's index used to run one past the last probe point
    # (a bare IndexError).
    registry = kernels()
    registry.register("exponential", _RoundingKernel(1e-15))
    life = spike(time_grid(101), 10)
    _, counts = counts_of(life, life)
    bound = spend_bound(_Exponential(), counts, 1, registry, 1e-15)
    assert bound.max_cost == (1 << 16) - 1  # the last probe point
    assert bound.mean_cost > 0


def test_an_asset_is_not_rejected_for_the_replacements_of_its_later_lifetimes_alone() -> None:
    # The first lifetime is long, so the asset has 600 replacements in 1,200 days. Later
    # lifetimes of one day alone would make 1,199 rows, more than MAX_REPLACEMENTS, though
    # only 599 of them are used.
    grid = time_grid(1200)
    lifetimes, counts = counts_of(spike(grid, 600), spike(grid, 1))
    assert counts.at_least.shape[0] == 600
    cost = spike(Grid(Unit.MONEY, 1.0, 601), 1)
    spend = asset_spend(lifetimes, counts, cost, [1199], TOL)
    assert mean_of(spend.cumulative[0]) == pytest.approx(600.0)
    assert mean_of(spend.per_period[0]) == pytest.approx(600.0)


def test_inflation_that_makes_the_step_very_coarse_is_refused_but_a_plain_widening_is_not() -> None:
    def bounds(inflation: float) -> list[SpendBound]:
        return [
            SpendBound(300_000.0, 300_000.0, 3000, inflation),
            SpendBound(2_500_000.0, 2_500_000.0, 3000, inflation),
        ]

    assert money_grid(bounds(1.0), None, USD).size <= MAX_MONEY_POINTS
    with pytest.raises(ValueError, match="inflation of up to 10"):
        money_grid(bounds(10.0), None, USD)


def test_inflation_makes_every_replacement_need_more_than_one_point() -> None:
    half = [SpendBound(1000.0, 1000.0, MAX_MONEY_POINTS // 2)]
    assert money_grid(half, None, USD).size <= MAX_MONEY_POINTS
    inflated = [SpendBound(1000.0, 1000.0, MAX_MONEY_POINTS // 2, 1.5)]
    with pytest.raises(ValueError, match="cannot fit"):
        money_grid(inflated, None, USD)


def test_a_portfolio_that_is_coarse_anyway_is_not_refused_for_having_inflation() -> None:
    def bounds(inflation: float) -> list[SpendBound]:
        return [
            SpendBound(10_000.0, 10_000.0, 1, inflation),
            SpendBound(10_000_000.0, 10_000_000.0, 4_000_000 // 4, inflation),
        ]

    plain = money_grid(bounds(1.0), None, USD)
    assert plain.step > 0.05 * 10_000.0  # already coarse without inflation
    assert money_grid(bounds(1.02), None, USD).size <= MAX_MONEY_POINTS


def test_inflation_that_widens_the_step_a_little_is_not_refused() -> None:
    # 5,000 replacements of one asset: a 0.5% step needs 1,000,000 points, and a factor of 10
    # needs 10,000,000, so the step widens to about 1.2% of the mean: under the 5% limit.
    bounds = [SpendBound(10_000_000.0, 10_000_000.0, 5000, 10.0)]
    plain = money_grid([SpendBound(10_000_000.0, 10_000_000.0, 5000)], None, USD)
    grid = money_grid(bounds, None, USD)
    assert grid.step > 2 * plain.step
    assert grid.step < 0.05 * 10_000_000.0


def test_the_refusal_names_the_step_in_the_currency_not_in_cents() -> None:
    bounds = [
        SpendBound(300_000.0, 300_000.0, 3000, 10.0),
        SpendBound(2_500_000.0, 2_500_000.0, 3000, 10.0),
    ]
    with pytest.raises(ValueError, match=r"money step of [\d.]+ USD") as raised:
        money_grid(bounds, None, USD)
    assert float(str(raised.value).split("money step of ")[1].split(" USD")[0]) < 1000.0


def test_inflating_a_bound_keeps_its_mean_so_the_step_follows_the_cost_on_the_grid() -> None:
    bound = SpendBound(300_000.0, 300_000.0, 10)
    assert bound.inflated(0.5, 3.0).mean_cost == bound.mean_cost
    a = bound.inflated(0.7, 3.0)
    b = SpendBound(2_500_000.0, 2_500_000.0, 10).inflated(0.7, 3.0)
    assert (
        money_grid([a, b], None, USD).step
        == money_grid([bound, SpendBound(2_500_000.0, 2_500_000.0, 10)], None, USD).step
    )


@pytest.mark.parametrize("view", list(View))
def test_only_the_asked_for_view_is_built(view: View) -> None:
    grid = time_grid(1001)
    life = spike(grid, 100)
    lifetimes, counts = counts_of(life, life)
    cost = DiracKernel().discretise(Dirac(usd("50")), Grid(Unit.MONEY, 100.0, 1001))
    ends = [199, 499, 1000]
    both = asset_spend(lifetimes, counts, cost, ends, TOL)
    only = asset_spend(lifetimes, counts, cost, ends, TOL, frozenset({view}))
    assert getattr(only, view.value) == getattr(both, view.value)
    other = View.CUMULATIVE if view is View.PER_PERIOD else View.PER_PERIOD
    assert getattr(only, other.value) == ()
