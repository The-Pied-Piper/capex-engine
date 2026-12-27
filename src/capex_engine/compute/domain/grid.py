"""`Grid`: evenly spaced points with a unit. NumPy stays inside `domain.numerics`."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

import numpy as np
from numpy.typing import NDArray


class Unit(Enum):
    """What a grid's points measure."""

    TIME = "days"
    """Days since the forecast start."""
    MONEY = "money"
    """The currency's smallest unit (cents, or whole yen)."""
    RATE = "rate"
    """A rate per year, as a plain fraction (0.02 is 2%)."""


@dataclass(frozen=True, slots=True)
class Grid:
    """`size` points spaced `step` apart, the first at `start`, measured in `unit`.

    Point `i` is `start + i * step`. Time and money grids start at 0 and rate grids may
    start anywhere, since a rate can be negative.
    """

    unit: Unit
    step: float
    size: int
    start: float = 0.0

    def __post_init__(self) -> None:
        if not (math.isfinite(self.step) and self.step > 0):
            raise ValueError(f"grid step must be a positive number, got {self.step}")
        if self.size < 1:
            raise ValueError(f"grid size must be at least 1, got {self.size}")
        if not math.isfinite(self.start):
            raise ValueError(f"grid start must be finite, got {self.start}")

    def points(self) -> NDArray[np.float64]:
        """The grid's `size` points, in increasing order."""
        return self.start + self.step * np.arange(self.size, dtype=np.float64)
