"""Kernel for `Weibull`: its CDF on the time grid. Vectorised with NumPy."""

from __future__ import annotations

import numpy as np

from capex_engine.distributions.weibull.model import Weibull
from capex_engine.domain.model import Distribution, Duration
from capex_engine.domain.numerics import Grid, Pmf, Unit


class WeibullKernel:
    """Discretises a `Weibull` onto a time grid.

    The point `p[i]` gets `cdf(p[i]) - cdf(p[i-1])`, with 0 before the first point, like
    every kernel. The probability past the last point is the tail.
    """

    def discretise(self, dist: Distribution[Duration], grid: Grid) -> Pmf:
        if not isinstance(dist, Weibull):
            raise TypeError(f"WeibullKernel needs a Weibull, got family {dist.family!r}")
        if grid.unit is not Unit.TIME:
            raise ValueError(f"a Weibull lifetime goes on a TIME grid, not a {grid.unit.name} one")
        scale_days = float(dist.scale.days)
        with np.errstate(over="ignore"):  # a huge ratio or power is inf: a CDF of 1.0
            # Points at or below the delay have an age of 0 and so a CDF of 0.
            t = np.maximum(grid.points() - float(dist.delay.days), 0.0) / scale_days
            cdf = -np.expm1(-(t**dist.shape))
        return Pmf(grid, np.diff(cdf, prepend=0.0))
