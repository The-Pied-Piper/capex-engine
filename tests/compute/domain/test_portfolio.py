"""Portfolio convolution and blending: steps 5 and 6."""

import math

import numpy as np
import pytest

from capex_engine.compute.domain.dollars import AssetSpend
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.pmf import Pmf
from capex_engine.compute.domain.portfolio import ScenarioSpend, combine_spend

GRID = Grid(Unit.MONEY, 1.0, 200)
POINTS = GRID.points()


def pmf(values: dict[int, float], grid: Grid = GRID) -> Pmf:
    probabilities = np.zeros(grid.size)
    for index, probability in values.items():
        probabilities[index] = probability
    return Pmf(grid, probabilities)


def same(spend: Pmf, periods: int = 2) -> AssetSpend:
    return AssetSpend(per_period=(spend,) * periods, cumulative=(spend,) * periods)


def one(*spends: AssetSpend, weight: float = 1.0) -> ScenarioSpend:
    return ScenarioSpend(weight, spends)


def mean(p: Pmf) -> float:
    return float(np.dot(p.probabilities, POINTS))


def test_identical_assets_follow_the_binomial_sum() -> None:
    p, cost, n = 0.3, 7, 12
    result = combine_spend([one(same(pmf({0: 1 - p, cost: p})))], [n])
    expected = np.zeros(GRID.size)
    for k in range(n + 1):
        expected[k * cost] = math.comb(n, k) * p**k * (1 - p) ** (n - k)
    for distribution in (*result.per_period, *result.cumulative):
        assert np.allclose(distribution.probabilities, expected, atol=1e-12)


def test_separate_events_equal_the_quantity_of_one() -> None:
    spend = same(pmf({0: 0.6, 5: 0.4}))
    apart = combine_spend([one(spend, spend, spend)], [1, 1, 1])
    together = combine_spend([one(spend)], [3])
    assert np.allclose(
        apart.cumulative[1].probabilities, together.cumulative[1].probabilities, atol=1e-12
    )


def test_poisson_units_add_their_rates() -> None:
    rate, n = 0.8, 5
    poisson = pmf({k: math.exp(-rate) * rate**k / math.factorial(k) for k in range(60)})
    result = combine_spend([one(same(poisson))], [n])
    expected = pmf(
        {k: math.exp(-n * rate) * (n * rate) ** k / math.factorial(k) for k in range(60)}
    )
    assert np.allclose(result.per_period[0].probabilities, expected.probabilities, atol=1e-10)


def test_drivers_add_up_to_the_expected_spend() -> None:
    a = AssetSpend(
        per_period=(pmf({0: 0.5, 10: 0.5}), pmf({3: 1.0})), cumulative=(pmf({0: 1.0}),) * 2
    )
    b = AssetSpend(
        per_period=(pmf({2: 0.25, 4: 0.75}), pmf({0: 0.9, 20: 0.1})),
        cumulative=(pmf({0: 1.0}),) * 2,
    )
    other_a = AssetSpend(per_period=(pmf({1: 1.0}), pmf({0: 1.0})), cumulative=(pmf({0: 1.0}),) * 2)
    scenarios = [one(a, b, weight=0.25), one(other_a, b, weight=0.75)]
    result = combine_spend(scenarios, [3, 2])
    for j, period in enumerate(result.per_period):
        assert sum(result.drivers[j]) == pytest.approx(mean(period), rel=1e-12)
    assert result.drivers[0][0] == pytest.approx(3 * (0.25 * 5.0 + 0.75 * 1.0))


def test_asset_order_does_not_change_the_result() -> None:
    a = same(pmf({0: 0.4, 3: 0.35, 9: 0.25}))
    b = same(pmf({1: 0.5, 6: 0.5}))
    c = same(pmf({0: 0.9, 40: 0.1}))
    forward = combine_spend([one(a, b, c)], [2, 1, 4])
    backward = combine_spend([one(c, b, a)], [4, 1, 2])
    for x, y in zip(forward.cumulative, backward.cumulative, strict=True):
        assert np.allclose(x.probabilities, y.probabilities, atol=1e-13)
    assert forward.drivers[0] == pytest.approx(backward.drivers[0][::-1])


def test_one_event_matches_that_event_alone() -> None:
    spend = same(pmf({0: 0.2, 4: 0.5, 11: 0.2}))  # 0.1 of it is the missing tail
    result = combine_spend([one(spend)], [1])
    assert np.allclose(result.per_period[0].probabilities, spend.per_period[0].probabilities)
    assert np.allclose(result.cumulative[1].probabilities, spend.cumulative[1].probabilities)
    assert result.drivers[0][0] == pytest.approx(mean(spend.per_period[0]))
    assert len(result.drivers[0]) == 1


def test_scenarios_are_blended_by_weight() -> None:
    low = same(pmf({2: 1.0}))
    high = same(pmf({8: 1.0}))
    result = combine_spend([one(low, weight=0.3), one(high, weight=0.7)], [2])
    expected = pmf({4: 0.3, 16: 0.7})
    assert np.allclose(result.cumulative[0].probabilities, expected.probabilities, atol=1e-12)


def test_spend_past_the_grid_is_dropped_not_wrapped() -> None:
    small = Grid(Unit.MONEY, 1.0, 10)
    spend = same(pmf({6: 1.0}, small))
    result = combine_spend([one(spend)], [2])  # 12 is off the grid
    assert result.per_period[0].total == pytest.approx(0.0, abs=1e-12)


@pytest.mark.parametrize(
    ("weights", "quantities"),
    [
        ((0.5, 0.4), (1,)),  # weights short of 1
        ((1.5, -0.5), (1,)),  # a negative weight
        ((1.0,), (0,)),  # quantity below 1
        ((1.0,), ()),  # no events
    ],
)
def test_bad_input_is_refused(weights: tuple[float, ...], quantities: tuple[int, ...]) -> None:
    spend = same(pmf({1: 1.0}))
    scenarios = [ScenarioSpend(w, (spend,) * max(len(quantities), 1)) for w in weights]
    with pytest.raises(ValueError):
        combine_spend(scenarios, quantities)


def test_no_scenario_is_refused() -> None:
    with pytest.raises(ValueError, match="scenario"):
        combine_spend([], [1])


def test_spends_that_do_not_fit_together_are_refused() -> None:
    spend = same(pmf({1: 1.0}))
    other_grid = same(pmf({1: 1.0}, Grid(Unit.MONEY, 2.0, 200)))
    with pytest.raises(ValueError, match="same money grid"):
        combine_spend([one(spend, other_grid)], [1, 1])
    with pytest.raises(ValueError, match="periods"):
        combine_spend([one(spend, same(pmf({1: 1.0}), periods=3))], [1, 1])
    with pytest.raises(ValueError, match="events"):
        combine_spend([one(spend, weight=0.5), one(spend, spend, weight=0.5)], [1])


def test_many_units_never_wrap_round() -> None:
    # four units of a certain 8 (32 in all) on a 10-point grid: all of it is past the end
    small = Grid(Unit.MONEY, 1.0, 10)
    for apart in (False, True):
        spend = same(pmf({8: 1.0}, small))
        scenario = one(spend, spend, spend, spend) if apart else one(spend)
        result = combine_spend([scenario], [1, 1, 1, 1] if apart else [4])
        assert result.per_period[0].total == pytest.approx(0.0, abs=1e-12)
    wide = Grid(Unit.MONEY, 1.0, 200)
    result = combine_spend([one(same(pmf({190: 1.0}, wide)))], [3])  # 570
    assert result.cumulative[1].total == pytest.approx(0.0, abs=1e-12)
    # two units near the end of the grid still land on it
    result = combine_spend([one(same(pmf({99: 1.0}, wide)))], [2])
    assert result.cumulative[0].probabilities[198] == pytest.approx(1.0)


def test_per_period_and_cumulative_are_not_mixed_up() -> None:
    spend = AssetSpend(
        per_period=(pmf({1: 1.0}), pmf({2: 1.0})),
        cumulative=(pmf({10: 1.0}), pmf({30: 1.0})),
    )
    result = combine_spend([one(spend)], [2])
    assert [int(np.argmax(p.probabilities)) for p in result.per_period] == [2, 4]
    assert [int(np.argmax(p.probabilities)) for p in result.cumulative] == [20, 60]
    assert result.drivers == ((2.0,), (4.0,))


def test_a_grid_that_is_not_money_is_refused() -> None:
    time = Grid(Unit.TIME, 1.0, 20)
    with pytest.raises(ValueError, match="MONEY"):
        combine_spend([one(same(pmf({1: 1.0}, time)))], [1])
    shifted = Grid(Unit.MONEY, 1.0, 20, start=5.0)
    with pytest.raises(ValueError, match="MONEY"):
        combine_spend([one(same(pmf({1: 1.0}, shifted)))], [1])


def test_a_very_large_quantity_does_not_add_up_to_more_than_one() -> None:
    grid = Grid(Unit.MONEY, 1.0, 4097)
    spend = same(pmf({0: 1 - 1e-7, 7: 1e-7}, grid))
    result = combine_spend([one(spend)], [10_000_000])
    assert result.cumulative[0].total <= 1.0 + 1e-9
    spent = float(np.dot(result.cumulative[0].probabilities, grid.points()))
    assert spent == pytest.approx(7.0, rel=1e-3)  # 10 million units at 1e-7 each cost 7 in all


@pytest.mark.parametrize("keep", ["per_period", "cumulative"])
def test_a_single_view_gives_that_view_and_its_drivers_only(keep: str) -> None:
    a = AssetSpend(
        per_period=(pmf({0: 0.5, 10: 0.5}), pmf({3: 1.0})), cumulative=(pmf({10: 1.0}),) * 2
    )
    full = combine_spend([one(a)], [3])
    only_a = AssetSpend(
        per_period=a.per_period if keep == "per_period" else (),
        cumulative=a.cumulative if keep == "cumulative" else (),
    )
    result = combine_spend([one(only_a)], [3])
    other = "cumulative" if keep == "per_period" else "per_period"
    assert getattr(result, other) == ()
    assert getattr(result, keep) == getattr(full, keep)
    drivers = "drivers" if keep == "per_period" else "cumulative_drivers"
    other_drivers = "cumulative_drivers" if keep == "per_period" else "drivers"
    assert getattr(result, drivers) == getattr(full, drivers)
    assert getattr(result, other_drivers) == ()


def test_cumulative_drivers_are_the_mean_of_each_events_cumulative_spend() -> None:
    a = AssetSpend(
        per_period=(pmf({0: 0.5, 10: 0.5}), pmf({3: 1.0})),
        cumulative=(pmf({0: 0.5, 10: 0.5}), pmf({3: 0.5, 13: 0.5})),
    )
    result = combine_spend([one(a)], [2])
    assert result.cumulative_drivers == ((10.0,), (16.0,))
    assert [sum(row) for row in result.drivers] == [10.0, 6.0]  # running totals agree


def test_views_that_differ_between_events_are_refused() -> None:
    full = same(pmf({1: 1.0}))
    only = AssetSpend(per_period=full.per_period, cumulative=())
    with pytest.raises(ValueError, match="periods"):
        combine_spend([one(full, only)], [1, 1])
