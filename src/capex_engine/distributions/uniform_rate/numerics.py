"""Kernel for `UniformRate`: its CDF on a rate grid. Vectorised with NumPy."""

from __future__ import annotations

import numpy as np

from capex_engine.base.distribution import Distribution
from capex_engine.base.families.uniform_rate import UniformRate
from capex_engine.base.values import Rate
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.pmf import Pmf


class UniformRateKernel:
    """Discretises a `UniformRate` onto a rate grid.

    The point `p[i]` gets `cdf(p[i]) - cdf(p[i-1])`, with 0 before the first point, like
    every kernel. The probability past the last point is the tail.
    """

    def discretise(self, dist: Distribution[Rate], grid: Grid) -> Pmf:
        if not isinstance(dist, UniformRate):
            raise TypeError(f"UniformRateKernel needs a UniformRate, got family {dist.family!r}")
        if grid.unit is not Unit.RATE:
            raise ValueError(f"a UniformRate goes on a RATE grid, not a {grid.unit.name} one")
        low, high = float(dist.low), float(dist.high)
        cdf = np.clip((grid.points() - low) / (high - low), 0.0, 1.0)
        return Pmf(grid, np.diff(cdf, prepend=0.0))
