from decimal import Decimal

import pytest

from capex_engine.base.families.dirac import Dirac
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.kernel import Kernel
from capex_engine.distributions.dirac.numerics import DiracKernel
from capex_engine.domain.model import Currency, Duration, Money, Rate


def _days(n: int) -> Duration:
    return Duration(Decimal(n))


def test_time_mass_on_the_value_cell() -> None:
    pmf = DiracKernel().discretise(Dirac(_days(3)), Grid(Unit.TIME, step=1.0, size=6))
    assert pmf.probabilities.tolist() == [0, 0, 0, 1, 0, 0]


def test_time_between_points_goes_to_the_next_point() -> None:
    pmf = DiracKernel().discretise(Dirac(_days(5)), Grid(Unit.TIME, step=2.0, size=5))
    assert pmf.probabilities.tolist() == [0, 0, 0, 1, 0]


def test_money_uses_the_smallest_unit() -> None:
    grid = Grid(Unit.MONEY, step=100.0, size=5)
    usd = DiracKernel().discretise(Dirac(Money(Decimal("2.00"), Currency("USD"))), grid)
    assert usd.probabilities.tolist() == [0, 0, 1, 0, 0]  # 200 cents
    jpy = DiracKernel().discretise(Dirac(Money(Decimal(300), Currency("JPY"))), grid)
    assert jpy.probabilities.tolist() == [0, 0, 0, 1, 0]  # 300 yen


def test_rate_on_a_grid_that_starts_negative() -> None:
    grid = Grid(Unit.RATE, step=0.005, size=9, start=-0.01)  # -1% .. 3%
    pmf = DiracKernel().discretise(Dirac(Rate("0.02")), grid)
    assert pmf.probabilities.tolist() == [0, 0, 0, 0, 0, 0, 1, 0, 0]
    assert pmf.grid == grid


def test_value_below_the_grid_lands_on_the_first_point() -> None:
    pmf = DiracKernel().discretise(Dirac(Rate("-0.5")), Grid(Unit.RATE, step=0.01, size=3))
    assert pmf.probabilities.tolist() == [1, 0, 0]


def test_value_past_the_grid_is_all_tail() -> None:
    pmf = DiracKernel().discretise(Dirac(_days(10)), Grid(Unit.TIME, step=1.0, size=4))
    assert pmf.total == 0.0


def test_value_on_the_last_point_is_kept() -> None:
    pmf = DiracKernel().discretise(Dirac(_days(3)), Grid(Unit.TIME, step=1.0, size=4))
    assert pmf.total == 1.0


def test_value_must_match_the_grid_unit() -> None:
    with pytest.raises(ValueError, match="Duration Dirac cannot go on a MONEY grid"):
        DiracKernel().discretise(Dirac(_days(1)), Grid(Unit.MONEY, step=1.0, size=2))


def test_satisfies_the_kernel_protocol() -> None:
    kernel: Kernel[Duration] = DiracKernel()
    assert kernel.discretise(Dirac(_days(0)), Grid(Unit.TIME, 1.0, 2)).total == 1.0
