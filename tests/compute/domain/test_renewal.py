"""Replacement counts, checked against closed forms and brute-force convolution."""

import math

import numpy as np
import pytest

from capex_engine.compute.domain.discretiser import Lifetimes
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.pmf import Pmf
from capex_engine.compute.domain.renewal import replacement_counts

TOL = 1e-9


def grid_of(size: int, step: float = 1.0) -> Grid:
    return Grid(Unit.TIME, step, size)


def exponential(grid: Grid, mean: float) -> Pmf:
    cdf = 1 - np.exp(-grid.points() / mean)
    return Pmf(grid, np.diff(cdf, prepend=0.0))


def spike(grid: Grid, index: int) -> Pmf:
    probabilities = np.zeros(grid.size)
    probabilities[index] = 1.0
    return Pmf(grid, probabilities)


def test_exponential_lifetime_gives_poisson_counts() -> None:
    grid = grid_of(3001)  # daily steps over 3000 days, mean life 500 days
    pmf = exponential(grid, 500.0)
    counts = replacement_counts(Lifetimes(first=pmf, later=pmf), TOL)
    for i in (500, 1500, 3000):
        rate = grid.points()[i] / 500.0
        exactly = [math.exp(-rate) * rate**n / math.factorial(n) for n in range(40)]
        for n in range(1, 8):
            expected = 1 - sum(exactly[:n])  # P(at least n)
            assert counts.at_least[n - 1, i] == pytest.approx(expected, abs=3e-3)


def test_matches_direct_convolution() -> None:
    grid = grid_of(40)
    rng = np.random.default_rng(1)
    first = rng.random(40)
    later = rng.random(40)
    first_pmf = Pmf(grid, 0.9 * first / first.sum())
    later_pmf = Pmf(grid, 0.8 * later / later.sum())
    counts = replacement_counts(Lifetimes(first_pmf, later_pmf), 1e-6)

    current = first_pmf.probabilities
    for n in range(counts.at_least.shape[0]):
        np.testing.assert_allclose(counts.at_least[n], np.cumsum(current), atol=1e-12)
        current = np.convolve(current, later_pmf.probabilities)[:40]


def test_no_wrap_around_at_the_end_of_the_grid() -> None:
    grid = grid_of(16)
    last = spike(grid, 15)
    counts = replacement_counts(Lifetimes(first=last, later=last), TOL)
    # The first replacement is on the last point; the second is at point 30, off the grid.
    assert counts.at_least.shape == (1, 16)
    assert counts.at_least[0, 14] == 0.0
    assert counts.at_least[0, 15] == pytest.approx(1.0)


def test_fixed_lifetime_counts_whole_replacements() -> None:
    grid = grid_of(101)
    counts = replacement_counts(Lifetimes(first=spike(grid, 30), later=spike(grid, 20)), TOL)
    # Replacements at 30, 50, 70, 90.
    assert counts.at_least.shape[0] == 4
    for n, day in enumerate((30, 50, 70, 90)):
        assert counts.at_least[n, day - 1] == pytest.approx(0.0, abs=1e-12)
        assert counts.at_least[n, day] == pytest.approx(1.0)


def test_a_rare_asset_has_no_rows() -> None:
    grid = grid_of(10)
    tiny = Pmf(grid, np.full(10, 1e-12))
    counts = replacement_counts(Lifetimes(first=tiny, later=tiny), TOL)
    assert counts.at_least.shape == (0, 10)


def test_missing_tail_stays_missing() -> None:
    grid = grid_of(50)
    pmf = Pmf(grid, np.full(50, 0.01))  # half the mass is beyond the grid
    counts = replacement_counts(Lifetimes(first=pmf, later=pmf), TOL)
    assert counts.at_least[0, -1] == pytest.approx(0.5)
    assert np.all(np.diff(counts.at_least, axis=1) >= -1e-15)  # never falls with time
    assert np.all(np.diff(counts.at_least, axis=0) <= 1e-15)  # more replacements, less likely


def test_immediate_replacement_gives_up() -> None:
    grid = grid_of(10)
    now = spike(grid, 0)
    with pytest.raises(ValueError, match="replacements"):
        replacement_counts(Lifetimes(first=now, later=now), TOL)


def test_counts_are_read_only() -> None:
    grid = grid_of(10)
    counts = replacement_counts(Lifetimes(spike(grid, 3), spike(grid, 3)), TOL)
    with pytest.raises(ValueError, match="read-only"):
        counts.at_least[0, 0] = 1.0


def test_mismatched_grids_are_rejected() -> None:
    with pytest.raises(ValueError, match="same grid"):
        replacement_counts(Lifetimes(spike(grid_of(10), 3), spike(grid_of(12), 3)), TOL)


def test_a_row_limit_stops_counting_quietly() -> None:
    grid = Grid(Unit.TIME, 1.0, 1200)
    one_day = Pmf(grid, np.eye(1, 1200, 1)[0])
    lifetimes = Lifetimes(one_day, one_day)
    with pytest.raises(ValueError, match="more than 1000"):
        replacement_counts(lifetimes, 1e-9)
    limited = replacement_counts(lifetimes, 1e-9, row_limit=599)
    assert limited.at_least.shape == (599, 1200)
    assert replacement_counts(lifetimes, 1e-9, row_limit=0).at_least.shape == (0, 1200)
    # a limit above what the lifetime needs changes nothing
    spike_at_100 = Pmf(grid, np.eye(1, 1200, 100)[0])
    both = Lifetimes(spike_at_100, spike_at_100)
    assert np.array_equal(
        replacement_counts(both, 1e-9, row_limit=50).at_least,
        replacement_counts(both, 1e-9).at_least,
    )
