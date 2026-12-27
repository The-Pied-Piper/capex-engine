import numpy as np
import pytest

from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.pmf import Pmf

GRID = Grid(Unit.TIME, step=1.0, size=3)


def test_wraps_probabilities_and_reports_total() -> None:
    pmf = Pmf(GRID, [0.2, 0.3, 0.4])
    assert pmf.grid == GRID
    assert pmf.probabilities.tolist() == [0.2, 0.3, 0.4]
    assert pmf.total == pytest.approx(0.9)


def test_sum_below_one_is_allowed_as_tail() -> None:
    assert Pmf(GRID, [0.0, 0.0, 0.0]).total == 0.0


def test_sum_of_one_within_tolerance_is_allowed() -> None:
    Pmf(GRID, [0.5, 0.25, 0.25 + 1e-12])


def test_rejects_sum_above_one() -> None:
    with pytest.raises(ValueError, match="more than 1"):
        Pmf(GRID, [0.5, 0.4, 0.2])


def test_rejects_negative_probability() -> None:
    with pytest.raises(ValueError, match="negative"):
        Pmf(GRID, [0.5, -0.1, 0.2])


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_rejects_non_finite(bad: float) -> None:
    with pytest.raises(ValueError, match="finite"):
        Pmf(GRID, [0.1, bad, 0.2])


def test_rejects_wrong_length_or_shape() -> None:
    with pytest.raises(ValueError, match="expected 3"):
        Pmf(GRID, [0.5, 0.5])
    with pytest.raises(ValueError, match="expected 3"):
        Pmf(GRID, [[0.1, 0.1, 0.1]])


def test_array_is_copied_and_read_only() -> None:
    source = np.array([0.1, 0.2, 0.3])
    pmf = Pmf(GRID, source)
    source[0] = 0.9
    assert pmf.probabilities[0] == 0.1
    with pytest.raises(ValueError, match="read-only"):
        pmf.probabilities[0] = 0.5


def test_equality_compares_grid_and_values() -> None:
    assert Pmf(GRID, [0.1, 0.2, 0.3]) == Pmf(GRID, [0.1, 0.2, 0.3])
    assert Pmf(GRID, [0.1, 0.2, 0.3]) != Pmf(GRID, [0.1, 0.2, 0.4])
    assert Pmf(GRID, [0.1, 0.2, 0.3]) != Pmf(Grid(Unit.MONEY, 1.0, 3), [0.1, 0.2, 0.3])


def test_grid_and_probabilities_cannot_be_reassigned() -> None:
    pmf = Pmf(GRID, [0.1, 0.2, 0.3])
    with pytest.raises(AttributeError):
        pmf.grid = Grid(Unit.MONEY, 1.0, 3)  # type: ignore[misc]
    with pytest.raises(AttributeError):
        pmf.probabilities = np.zeros(3)  # type: ignore[misc]
