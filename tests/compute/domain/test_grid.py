import numpy as np
import pytest

from capex_engine.compute.domain.grid import Grid, Unit


def test_points_are_evenly_spaced_from_start() -> None:
    grid = Grid(Unit.TIME, step=2.0, size=4, start=1.0)
    assert grid.points().tolist() == [1.0, 3.0, 5.0, 7.0]


def test_knows_its_unit_and_step() -> None:
    grid = Grid(Unit.MONEY, step=100.0, size=3)
    assert grid.unit is Unit.MONEY
    assert grid.step == 100.0
    assert grid.points().tolist() == [0.0, 100.0, 200.0]


def test_rate_grid_may_start_below_zero() -> None:
    grid = Grid(Unit.RATE, step=0.01, size=3, start=-0.01)
    assert np.allclose(grid.points(), [-0.01, 0.0, 0.01])


@pytest.mark.parametrize("step", [0.0, -1.0, float("nan"), float("inf")])
def test_rejects_bad_step(step: float) -> None:
    with pytest.raises(ValueError, match="step"):
        Grid(Unit.TIME, step=step, size=3)


@pytest.mark.parametrize("size", [0, -2])
def test_rejects_empty_grid(size: int) -> None:
    with pytest.raises(ValueError, match="size"):
        Grid(Unit.TIME, step=1.0, size=size)


def test_rejects_non_finite_start() -> None:
    with pytest.raises(ValueError, match="start"):
        Grid(Unit.TIME, step=1.0, size=3, start=float("nan"))


def test_equal_grids_compare_equal() -> None:
    assert Grid(Unit.TIME, 1.0, 3) == Grid(Unit.TIME, 1.0, 3)
    assert Grid(Unit.TIME, 1.0, 3) != Grid(Unit.MONEY, 1.0, 3)
