"""The lifetime discretiser, tested with small stand-in distributions and kernels."""

import math
from dataclasses import dataclass
from decimal import Decimal

import numpy as np
import pytest

from capex_engine.base.distribution import Distribution
from capex_engine.base.values import Duration
from capex_engine.compute.domain.discretiser import discretise_lifetimes
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.kernel import KernelRegistry
from capex_engine.compute.domain.pmf import Pmf

TOL = 1e-9


@dataclass(frozen=True)
class Expo:
    """Exponential lifetime with mean `mean` days."""

    mean: float
    family: str = "expo"

    def cdf(self, x: Duration) -> float:
        return 1 - math.exp(-float(x.days) / self.mean)

    def params(self) -> dict[str, float]:
        return {"mean": self.mean}


@dataclass(frozen=True)
class Fixed:
    """A single certain duration."""

    days: float
    family: str = "fixed"

    def cdf(self, x: Duration) -> float:
        return float(x.days >= Decimal(self.days))

    def params(self) -> dict[str, float]:
        return {"days": self.days}


class ExpoKernel:
    def discretise(self, dist: Distribution[Duration], grid: Grid) -> Pmf:
        assert isinstance(dist, Expo)
        cdf = 1 - np.exp(-np.maximum(grid.points(), 0) / dist.mean)
        return Pmf(grid, np.diff(cdf, prepend=0.0))


class FixedKernel:
    def discretise(self, dist: Distribution[Duration], grid: Grid) -> Pmf:
        assert isinstance(dist, Fixed)
        cdf = (grid.points() >= dist.days).astype(float)
        return Pmf(grid, np.diff(cdf, prepend=0.0))


@dataclass(frozen=True)
class Uniform:
    """Equal probability on days 0 .. n-1 (an age distribution)."""

    n: int
    family: str = "uniform"

    def cdf(self, x: Duration) -> float:
        return min(1.0, (math.floor(float(x.days)) + 1) / self.n)

    def params(self) -> dict[str, float]:
        return {"n": float(self.n)}


class UniformKernel:
    def discretise(self, dist: Distribution[Duration], grid: Grid) -> Pmf:
        assert isinstance(dist, Uniform)
        cdf = np.minimum(1.0, (np.floor(grid.points() / grid.step) + 1) / dist.n)
        return Pmf(grid, np.diff(cdf, prepend=0.0))


def _kernels() -> KernelRegistry:
    registry = KernelRegistry()
    registry.register("expo", ExpoKernel())
    registry.register("fixed", FixedKernel())
    registry.register("uniform", UniformKernel())
    return registry


GRID = Grid(Unit.TIME, step=1.0, size=400)


def test_age_zero_makes_first_and_later_identical() -> None:
    result = discretise_lifetimes(Expo(100.0), Fixed(0.0), _kernels(), GRID, TOL)
    assert result.first == result.later


def test_a_dirac_age_gives_the_analytic_conditional() -> None:
    result = discretise_lifetimes(Expo(100.0), Fixed(30.0), _kernels(), GRID, TOL)
    t = GRID.points()
    # memoryless: the remaining life of an exponential is the same exponential
    expected = np.diff(1 - np.exp(-t / 100.0), prepend=0.0)
    np.testing.assert_allclose(result.first.probabilities[1:], expected[1:], atol=1e-12)
    assert result.first.probabilities[0] == 0.0


def test_a_fixed_lifetime_shifts_by_the_age() -> None:
    result = discretise_lifetimes(Fixed(100.0), Fixed(40.0), _kernels(), GRID, TOL)
    assert result.first.probabilities[60] == pytest.approx(1.0)
    assert result.first.total == pytest.approx(1.0)


def test_an_age_distribution_is_mixed() -> None:
    result = discretise_lifetimes(Fixed(100.0), Uniform(2), _kernels(), GRID, TOL)
    # ages 0 and 1 with probability 1/2 each: replaced at day 100 or day 99
    assert result.first.probabilities[100] == pytest.approx(0.5)
    assert result.first.probabilities[99] == pytest.approx(0.5)


def test_an_age_past_all_the_mass_fails_at_once() -> None:
    result = discretise_lifetimes(Fixed(100.0), Fixed(150.0), _kernels(), GRID, TOL)
    assert result.first.probabilities[0] == pytest.approx(1.0)
    assert result.first.total == pytest.approx(1.0)
    assert np.all(np.isfinite(result.first.probabilities))


def test_mass_beyond_the_horizon_is_kept_as_tail() -> None:
    result = discretise_lifetimes(Expo(1000.0), Fixed(50.0), _kernels(), GRID, TOL)
    assert result.first.total == pytest.approx(1 - math.exp(-399 / 1000.0))
    assert result.first.total < 1.0
    assert result.later.total < 1.0


def test_an_age_beyond_the_grid_is_found_by_extending() -> None:
    result = discretise_lifetimes(Fixed(900.0), Fixed(800.0), _kernels(), GRID, TOL)
    assert result.first.probabilities[100] == pytest.approx(1.0)


def test_age_probability_beyond_the_limit_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("capex_engine.compute.domain.discretiser.MAX_AGE_POINTS", 500)
    with pytest.raises(ValueError, match="current_age"):
        discretise_lifetimes(Fixed(100.0), Fixed(5000.0), _kernels(), GRID, TOL)


def test_tail_tolerance_decides_what_counts_as_past_all_the_mass() -> None:
    # survival at age 100 of Expo(100) is e^-1: conditioned at 1e-9, "dead" above e^-1
    tight = discretise_lifetimes(Expo(100.0), Fixed(100.0), _kernels(), GRID, 1e-9)
    loose = discretise_lifetimes(Expo(100.0), Fixed(100.0), _kernels(), GRID, 0.5)
    assert tight.first.probabilities[0] == 0.0
    assert loose.first.probabilities[0] == pytest.approx(1.0)


def test_a_grid_that_is_not_time_from_zero_is_refused() -> None:
    with pytest.raises(ValueError, match="TIME grid"):
        discretise_lifetimes(
            Expo(1.0), Fixed(0.0), _kernels(), Grid(Unit.MONEY, step=1.0, size=5), TOL
        )
    with pytest.raises(ValueError, match="starts at 0"):
        discretise_lifetimes(
            Expo(1.0), Fixed(0.0), _kernels(), Grid(Unit.TIME, step=1.0, size=5, start=1.0), TOL
        )


def test_age_mass_off_the_grid_is_spread_over_the_rest() -> None:
    # Expo(1) age: about e^-400 of it is past 400 points, well inside the tolerance, but with a
    # loose tolerance the missing age mass is renormalised away and the result stays a proper pmf
    result = discretise_lifetimes(Fixed(100.0), Expo(40.0), _kernels(), GRID, 1e-3)
    assert result.first.total == pytest.approx(1.0)
