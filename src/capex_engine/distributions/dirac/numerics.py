"""Kernel for `Dirac`: puts all the probability on one grid point. Vectorised with NumPy."""

from __future__ import annotations

import numpy as np

from capex_engine.base.distribution import Distribution
from capex_engine.base.families.dirac import Dirac, DiracValue
from capex_engine.base.values import Duration, Money
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.pmf import Pmf

_EXPECTED: dict[Unit, str] = {Unit.TIME: "Duration", Unit.MONEY: "Money", Unit.RATE: "Rate"}


class DiracKernel:
    """Discretises a `Dirac` onto a grid.

    The point `p[i]` gets `cdf(p[i]) - cdf(p[i-1])`, with 0 before the first point. So the
    whole probability lands on the first grid point at or after the value (a value below
    the grid lands on the first point), and none lands on the grid if the value is past the
    last point: that is the tail.
    """

    @staticmethod
    def _position(value: DiracValue, unit: Unit) -> float:
        """Where `value` sits on a grid of `unit`: days, the smallest currency unit, or per year."""
        if isinstance(value, Duration):
            found, position = Unit.TIME, value.days
        elif isinstance(value, Money):
            found, position = Unit.MONEY, value.amount.scaleb(value.currency.decimals)
        else:
            found, position = Unit.RATE, value
        if found is not unit:
            raise ValueError(f"a {_EXPECTED[found]} Dirac cannot go on a {unit.name} grid")
        return float(position)

    def discretise[T: DiracValue](self, dist: Distribution[T], grid: Grid) -> Pmf:
        if not isinstance(dist, Dirac):
            raise TypeError(f"DiracKernel needs a Dirac, got family {dist.family!r}")
        position = self._position(dist.value, grid.unit)
        # The slack stops a value that sits on a point from slipping to the next one through
        # float error, e.g. 0.02 on a grid of 0.005 steps.
        reached = grid.points() >= position - 1e-9 * grid.step
        cdf = reached.astype(np.float64)
        return Pmf(grid, np.diff(cdf, prepend=0.0))
