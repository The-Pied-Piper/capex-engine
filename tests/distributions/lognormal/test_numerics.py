import math
from collections.abc import Mapping
from decimal import Decimal

import numpy as np
import pytest

from capex_engine.base.distribution import Param
from capex_engine.base.families.lognormal import Lognormal
from capex_engine.base.values import Duration
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.kernel import Kernel, KernelRegistry
from capex_engine.distributions.lognormal.numerics import LognormalKernel

Y = Duration.from_years


class _OtherFamily:
    family = "other"

    def cdf(self, x: Duration) -> float:
        return 1.0

    def params(self) -> Mapping[str, Param]:
        return {}


def test_cumulative_mass_matches_the_scalar_cdf_on_every_point() -> None:
    ln = Lognormal(Y(8), 0.4)
    grid = Grid(Unit.TIME, step=30.0, size=400)
    pmf = LognormalKernel().discretise(ln, grid)
    cumulative = np.cumsum(pmf.probabilities)
    expected = [ln.cdf(Duration(Decimal(float(p)))) for p in grid.points()]
    assert cumulative.tolist() == pytest.approx(expected, abs=1e-12)


def test_cell_mass_is_the_cdf_step_and_the_first_point_has_everything_before_it() -> None:
    ln = Lognormal(Y(1), 1.0)
    grid = Grid(Unit.TIME, step=100.0, size=5, start=50.0)
    probs = LognormalKernel().discretise(ln, grid).probabilities
    assert probs[0] == pytest.approx(ln.cdf(Duration(Decimal(50))))
    assert probs[2] == pytest.approx(
        ln.cdf(Duration(Decimal(250))) - ln.cdf(Duration(Decimal(150)))
    )


def test_a_grid_starting_at_zero_gives_zero_to_the_zero_point() -> None:
    probs = (
        LognormalKernel()
        .discretise(Lognormal(Y(1), 0.5), Grid(Unit.TIME, step=10.0, size=100))
        .probabilities
    )
    assert probs[0] == 0.0
    assert (probs >= 0).all()


def test_mass_past_the_grid_is_the_tail() -> None:
    ln = Lognormal(Y(8), 0.4)
    grid = Grid(Unit.TIME, step=30.0, size=50)  # about 4 years
    pmf = LognormalKernel().discretise(ln, grid)
    assert pmf.total == pytest.approx(ln.cdf(Duration(Decimal(30 * 49))))
    assert pmf.total < 0.1


def test_a_long_grid_holds_nearly_all_the_mass() -> None:
    pmf = LognormalKernel().discretise(Lognormal(Y(8), 0.4), Grid(Unit.TIME, step=30.0, size=2000))
    assert pmf.total == pytest.approx(1.0, abs=1e-9)


def test_median_cell_crosses_one_half() -> None:
    grid = Grid(Unit.TIME, step=1.0, size=6000)
    pmf = LognormalKernel().discretise(Lognormal(Y(8), 0.4), grid)
    cumulative = np.cumsum(pmf.probabilities)
    median_days = float(Y(8).days)
    assert (
        cumulative[int(math.floor(median_days)) - 1]
        < 0.5
        <= cumulative[int(math.ceil(median_days))]
    )


def test_other_grid_units_are_refused() -> None:
    for unit in (Unit.MONEY, Unit.RATE):
        with pytest.raises(ValueError, match=unit.name):
            LognormalKernel().discretise(Lognormal(Y(8), 0.4), Grid(unit, step=1.0, size=5))


def test_another_family_is_refused() -> None:
    with pytest.raises(TypeError, match="other"):
        LognormalKernel().discretise(_OtherFamily(), Grid(Unit.TIME, step=1.0, size=5))


def test_it_satisfies_the_kernel_protocol_and_registry() -> None:
    kernel: Kernel[Duration] = LognormalKernel()
    registry = KernelRegistry()
    registry.register("lognormal", kernel)
    assert registry.get("lognormal") is kernel
