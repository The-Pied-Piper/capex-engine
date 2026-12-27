"""`SpendWindow`, and the windowed steps 3 to 5 that `forecast()` runs one period at a time."""

import numpy as np
import pytest

from capex_engine.compute.domain.discretiser import Lifetimes
from capex_engine.compute.domain.dollars import AssetSpend, asset_spend, asset_spend_by_period
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.pmf import Pmf
from capex_engine.compute.domain.portfolio import ScenarioSpend, combine_spend, convolve_windows
from capex_engine.compute.domain.quadrature import inflate_spend, period_factors, scale_window
from capex_engine.compute.domain.renewal import ReplacementCounts, replacement_counts
from capex_engine.compute.domain.requests import View
from capex_engine.compute.domain.window import SpendWindow, fft_length

TOL = 1e-9


def test_trimming_cuts_at_most_the_given_probability_from_each_end() -> None:
    window = SpendWindow(10, np.array([1e-12, 1e-12, 0.5, 0.5 - 2e-12, 1e-12, 1e-12]))
    exact = window.trimmed(0.0)
    assert (exact.start, exact.probabilities.size) == (10, 6)  # nothing is exactly 0
    cut = window.trimmed(1.5e-12)
    assert cut.start == 11  # one 1e-12 goes from each end, not two (that would be 2e-12)
    assert cut.probabilities.size == 4
    assert window.total - cut.total <= 3e-12


def test_trimming_exact_zeros_keeps_the_values() -> None:
    window = SpendWindow(3, np.array([0.0, 0.0, 0.25, 0.0, 0.75, 0.0]))
    cut = window.trimmed(0.0)
    assert cut.start == 5
    assert cut.probabilities.tolist() == [0.25, 0.0, 0.75]
    assert SpendWindow(0, np.zeros(4)).trimmed(0.0).probabilities.size == 0


def test_a_window_goes_back_onto_the_grid_and_drops_what_is_past_it() -> None:
    grid = Grid(Unit.MONEY, 1.0, 6)
    pmf = SpendWindow(4, np.array([0.5, 0.25, 0.25])).to_pmf(grid)
    assert pmf.probabilities.tolist() == [0, 0, 0, 0, 0.5, 0.25]
    assert SpendWindow.of(pmf).start == 4


@pytest.mark.parametrize("n", [1, 2, 7, 1000, 1025, 100_001])
def test_the_fft_length_is_smooth_and_close(n: int) -> None:
    length = fft_length(n)
    assert n <= length <= 1.25 * n + 8
    rest = length
    for prime in (2, 3, 5):
        while rest % prime == 0:
            rest //= prime
    assert rest == 1


def test_windows_convolve_to_the_same_as_the_full_grid() -> None:
    rng = np.random.default_rng(1)
    pieces = [rng.random(n) for n in (5, 30, 12)]
    windows = [SpendWindow(s, p / p.sum() * 0.9) for s, p in zip((2, 0, 7), pieces, strict=True)]
    result = convolve_windows(windows, [1, 3, 1], 400)
    expected = np.zeros(400)
    expected[0] = 1.0
    for window, quantity in zip(windows, [1, 3, 1], strict=True):
        dense = np.zeros(400)
        dense[window.start : window.start + window.probabilities.size] = window.probabilities
        for _ in range(quantity):
            expected = np.convolve(expected, dense)[:400]
    got = np.zeros(400)
    got[result.start : result.start + result.probabilities.size] = result.probabilities
    assert np.allclose(got, expected, atol=1e-12)


def test_windows_past_the_grid_are_dropped_not_wrapped() -> None:
    window = SpendWindow(60, np.array([0.5, 0.5]))
    result = convolve_windows([window, window], [1, 1], 100)
    assert result.start == 120 or result.probabilities.size == 0  # past the grid of 100 points
    assert result.start + result.probabilities.size <= 100 or result.probabilities.size == 0


def test_trimming_the_inputs_loses_at_most_the_trim_per_input() -> None:
    rng = np.random.default_rng(2)
    p = rng.random(50)
    p /= p.sum()
    p[:5] = 1e-14
    p[-5:] = 1e-14
    windows = [SpendWindow(0, p / p.sum())] * 4
    exact = convolve_windows(windows, [1] * 4, 400)
    cut = convolve_windows(windows, [1] * 4, 400, trim=1e-12)
    assert cut.probabilities.size < exact.probabilities.size
    assert exact.total - cut.total <= 2 * 4 * 1e-12 + 1e-12


def test_scaling_a_window_gives_what_scaling_the_pmf_gives() -> None:
    grid = Grid(Unit.MONEY, 1.0, 50)
    probabilities = np.zeros(50)
    probabilities[[3, 4, 10]] = [0.2, 0.3, 0.5]
    for factor in (0.8, 1.0, 1.37, 2.0):
        scaled = scale_window(SpendWindow(0, probabilities), factor, 50, TOL).to_pmf(grid)
        dense = inflate_spend(
            _spend(Pmf(grid, probabilities)), _counts(), np.full(21, factor), [10, 20], TOL
        )
        assert np.allclose(scaled.probabilities, dense.cumulative[0].probabilities, atol=1e-15)
    inner = scale_window(SpendWindow(3, probabilities[3:11]), 1.37, 50, TOL)
    outer = scale_window(SpendWindow(0, probabilities), 1.37, 50, TOL)
    assert np.allclose(inner.to_pmf(grid).probabilities, outer.to_pmf(grid).probabilities)


def test_scaling_past_the_grid_raises() -> None:
    with pytest.raises(ValueError, match="past the money grid"):
        scale_window(SpendWindow(8, np.array([1.0])), 2.0, 10, TOL)


def _one_replacement_life() -> Pmf:
    life = np.zeros(21)
    life[10] = 1.0
    return Pmf(Grid(Unit.TIME, 1.0, 21), life)


def _counts() -> ReplacementCounts:
    life = _one_replacement_life()
    return replacement_counts(Lifetimes(life, life), TOL)


def _spend(cost: Pmf) -> AssetSpend:
    life = _one_replacement_life()
    return asset_spend(Lifetimes(life, life), _counts(), cost, [10, 20], TOL)


def test_building_a_period_at_a_time_gives_the_same_spends() -> None:
    grid = Grid(Unit.TIME, 1.0, 400)
    first = np.exp(-(((np.arange(400) - 90) / 25.0) ** 2))
    later = np.exp(-(((np.arange(400) - 120) / 40.0) ** 2))
    lifetimes = Lifetimes(Pmf(grid, first / first.sum()), Pmf(grid, later / later.sum()))
    counts = replacement_counts(lifetimes, TOL)
    money = Grid(Unit.MONEY, 1.0, 3000)
    cost = np.zeros(3000)
    cost[[40, 55, 70]] = [0.3, 0.4, 0.3]
    ends = [99, 199, 299, 399]
    whole = asset_spend(lifetimes, counts, Pmf(money, cost), ends, TOL)
    by_period = list(asset_spend_by_period(lifetimes, counts, Pmf(money, cost), ends, TOL))
    assert len(by_period) == len(ends)
    for j, built in enumerate(by_period):
        assert built.per_period is not None and built.cumulative is not None
        assert np.allclose(
            built.per_period.to_pmf(money).probabilities,
            whole.per_period[j].probabilities,
            atol=1e-15,
        )
        assert np.allclose(
            built.cumulative.to_pmf(money).probabilities,
            whole.cumulative[j].probabilities,
            atol=1e-15,
        )
        # the window is as long as the spend can be, not as long as the money grid
        assert built.cumulative.probabilities.size <= (counts.at_least.shape[0] * 70 + 1)
    only = list(
        asset_spend_by_period(
            lifetimes, counts, Pmf(money, cost), ends, TOL, views=frozenset({View.CUMULATIVE})
        )
    )
    assert all(p.per_period is None and p.cumulative is not None for p in only)


def test_period_factors_are_what_inflate_spend_applies() -> None:
    counts = _counts()
    factors = np.linspace(1.0, 1.5, 21)
    per_period, cumulative = period_factors(counts, factors, [10, 20])
    assert len(per_period) == len(cumulative) == 2
    # one replacement at point 10 (period 0) and one at 20 (period 1)
    assert per_period == pytest.approx([factors[10], factors[20]])
    assert cumulative[1] == pytest.approx((factors[10] + factors[20]) / 2)
    with pytest.raises(ValueError, match="expected 21 factors"):
        period_factors(counts, factors[:5], [10, 20])


def test_combine_spend_still_blends_scenarios_by_weight() -> None:
    grid = Grid(Unit.MONEY, 1.0, 50)
    a = np.zeros(50)
    a[5] = 1.0
    b = np.zeros(50)
    b[9] = 1.0
    spends = [
        ScenarioSpend(w, (AssetSpend((Pmf(grid, x),), ()),)) for w, x in ((0.25, a), (0.75, b))
    ]
    result = combine_spend(spends, [2])
    assert result.per_period[0].probabilities[10] == pytest.approx(0.25)
    assert result.per_period[0].probabilities[18] == pytest.approx(0.75)


def test_the_loss_from_trimming_grows_with_the_quantity() -> None:
    p = np.full(40, 1 / 40)
    p[:4] = 1e-14
    p[-4:] = 1e-14
    window = SpendWindow(0, p / p.sum())
    for quantity in (1, 8, 64, 1024):
        exact = convolve_windows([window], [quantity], 5000)
        cut = convolve_windows([window], [quantity], 5000, trim=1e-12)
        assert exact.total - cut.total <= 4 * 1e-12 * quantity
