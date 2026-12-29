from decimal import Decimal

import pytest

from capex_engine.base.families.dirac import Dirac
from capex_engine.base.families.uniform_rate import UniformRate
from capex_engine.base.values import Rate
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.distributions.uniform_rate.numerics import UniformRateKernel


def test_the_mass_is_spread_evenly_between_the_ends() -> None:
    grid = Grid(Unit.RATE, step=0.01, size=7, start=0.0)  # 0% .. 6%
    pmf = UniformRateKernel().discretise(UniformRate(Rate("0.01"), Rate("0.05")), grid)
    assert pmf.probabilities.tolist() == pytest.approx([0, 0, 0.25, 0.25, 0.25, 0.25, 0])


def test_a_grid_that_starts_inside_the_range_keeps_the_mass_below_it_on_the_first_point() -> None:
    grid = Grid(Unit.RATE, step=0.01, size=3, start=0.03)  # 3% .. 5%
    pmf = UniformRateKernel().discretise(UniformRate(Rate("0.01"), Rate("0.05")), grid)
    assert pmf.probabilities.tolist() == pytest.approx([0.5, 0.25, 0.25])


def test_probability_past_the_last_point_is_the_tail() -> None:
    grid = Grid(Unit.RATE, step=0.01, size=3, start=0.0)  # 0% .. 2%
    pmf = UniformRateKernel().discretise(UniformRate(Rate("0"), Rate("0.04")), grid)
    assert pmf.probabilities.sum() == pytest.approx(0.5)


def test_it_refuses_another_family_and_another_grid() -> None:
    with pytest.raises(TypeError, match="needs a UniformRate"):
        UniformRateKernel().discretise(Dirac(Rate("0.02")), Grid(Unit.RATE, step=0.01, size=3))
    with pytest.raises(ValueError, match="RATE grid, not a TIME one"):
        UniformRateKernel().discretise(
            UniformRate(Rate("0"), Rate(Decimal("0.04"))), Grid(Unit.TIME, step=1.0, size=3)
        )
