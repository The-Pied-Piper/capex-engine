"""`Pmf`: probabilities on a `Grid`. It wraps an array and never leaves `domain.numerics`
and the plugin kernels."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numpy.typing import ArrayLike, NDArray

from capex_engine.domain.numerics.grid import Grid

TOLERANCE = 1e-9
"""How far the probabilities may add up to more than 1, to allow for rounding."""


class Pmf:
    """Probability `probabilities[i]` of the grid point `grid.points()[i]`.

    The probabilities may add up to less than 1: the rest is the tail beyond the last grid
    point. They are checked once, here, and the stored array is read-only.
    """

    __slots__ = ("_grid", "_probabilities")

    def __init__(self, grid: Grid, probabilities: ArrayLike | Sequence[float]) -> None:
        array = np.array(probabilities, dtype=np.float64)  # a copy, so the caller's can't change it
        if array.shape != (grid.size,):
            raise ValueError(f"expected {grid.size} probabilities, got shape {array.shape}")
        if not np.all(np.isfinite(array)):
            raise ValueError("probabilities must be finite")
        if np.any(array < 0):
            raise ValueError("probabilities must not be negative")
        total = float(array.sum())
        if total > 1 + TOLERANCE:
            raise ValueError(f"probabilities add up to {total}, which is more than 1")
        array.flags.writeable = False
        self._grid = grid
        self._probabilities: NDArray[np.float64] = array

    @property
    def grid(self) -> Grid:
        """The grid the probabilities sit on."""
        return self._grid

    @property
    def probabilities(self) -> NDArray[np.float64]:
        """The probabilities, one per grid point. Read-only."""
        return self._probabilities

    @property
    def total(self) -> float:
        """The probability on the grid. The missing `1 - total` is the tail beyond it."""
        return float(self._probabilities.sum())

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Pmf):
            return NotImplemented
        return self.grid == other.grid and np.array_equal(self._probabilities, other._probabilities)

    __hash__ = None  # type: ignore[assignment]

    def __repr__(self) -> str:
        return f"Pmf(grid={self.grid!r}, total={self.total:.6g})"


__all__ = ["TOLERANCE", "Pmf"]
