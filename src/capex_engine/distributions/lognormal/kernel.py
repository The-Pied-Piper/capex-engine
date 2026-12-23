"""Kernel for `Lognormal`: its CDF on the time grid. Vectorised with NumPy."""

from __future__ import annotations

import math

import numpy as np

from capex_engine.distributions.lognormal.model import Lognormal
from capex_engine.domain.model import Distribution, Duration
from capex_engine.domain.numerics import Grid, Pmf, Unit

_erfc = np.frompyfunc(math.erfc, 1, 1)
"""`math.erfc` over an array (NumPy has none), looping in C rather than in Python."""


class LognormalKernel:
    """Discretises a `Lognormal` onto a time grid.

    The point `p[i]` gets `cdf(p[i]) - cdf(p[i-1])`, with 0 before the first point, as
    for every kernel. Mass beyond the last point is the tail.
    """

    def discretise(self, dist: Distribution[Duration], grid: Grid) -> Pmf:
        if not isinstance(dist, Lognormal):
            raise TypeError(f"LognormalKernel needs a Lognormal, got family {dist.family!r}")
        if grid.unit is not Unit.TIME:
            raise ValueError(f"a Lognormal is a lifetime and cannot go on a {grid.unit.name} grid")
        points = grid.points()
        cdf = np.zeros(grid.size, dtype=np.float64)
        positive = points > 0.0  # the log of a lifetime of zero or less is undefined; its CDF is 0
        z = (np.log(points[positive]) - math.log(dist.median.days)) / dist.sigma
        cdf[positive] = 0.5 * np.asarray(_erfc(-z / math.sqrt(2.0)), dtype=np.float64)
        return Pmf(grid, np.diff(cdf, prepend=0.0))
