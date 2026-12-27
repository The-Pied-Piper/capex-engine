"""Step 1 of the forecast: a lifetime onto the time grid, with the first one aged."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from capex_engine.base.distribution import Distribution
from capex_engine.base.values import Duration
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.kernel import Kernel, KernelRegistry
from capex_engine.compute.domain.pmf import Pmf

MAX_AGE_POINTS = 1 << 22
"""The most grid points the current age may need before the discretiser gives up."""


@dataclass(frozen=True, slots=True)
class Lifetimes:
    """The two lifetimes of an asset on one time grid.

    `first` is the time until the first replacement (remaining life, given the current age);
    `later` is a full new lifetime. Each sums to at most 1: the missing probability is the
    tail beyond the grid, which stays in the result rather than being dropped.
    """

    first: Pmf
    later: Pmf


def discretise_lifetimes(
    lifetime: Distribution[Duration],
    current_age: Distribution[Duration],
    kernels: KernelRegistry,
    grid: Grid,
    tail_tolerance: float,
) -> Lifetimes:
    """Put `lifetime` on `grid`, once as a new asset and once conditioned on `current_age`.

    `grid` must be a time grid starting at 0. The age is a distribution, so each age point
    on the grid gets the remaining life given survival past it, and the results are mixed by
    the age's probabilities. The age is discretised on the grid's step, so it is rounded up to
    the next grid point: exact on the grid, off by less than one step between points.
    Age 0 means a new asset: the first lifetime equals the later one.

    An age at which the survival probability is below `tail_tolerance` (older than
    essentially all the lifetime's mass) cannot be conditioned without dividing by almost
    zero. That asset is treated as failing at once: all its first-lifetime mass sits on the
    first grid point. Age probability beyond the points the age needed, up to
    `MAX_AGE_POINTS`, is below `tail_tolerance` or the call raises `ValueError`.
    """
    if grid.unit is not Unit.TIME or grid.start != 0.0:
        raise ValueError("lifetimes go on a TIME grid that starts at 0")
    lifetime_kernel: Kernel[Duration] = kernels.get(lifetime.family)
    age_kernel: Kernel[Duration] = kernels.get(current_age.family)

    age_size = grid.size
    while True:
        age_pmf = age_kernel.discretise(current_age, Grid(Unit.TIME, grid.step, age_size))
        if age_pmf.total >= 1 - tail_tolerance:
            break
        if age_size >= MAX_AGE_POINTS:
            raise ValueError(
                f"current_age has more than {tail_tolerance} of its probability beyond "
                f"{MAX_AGE_POINTS} grid points"
            )
        age_size = min(age_size * 2, MAX_AGE_POINTS)

    # One pass over ages 0 .. age_size - 1 and the `grid.size` steps after the oldest.
    wide = Grid(Unit.TIME, grid.step, age_size + grid.size)
    p = lifetime_kernel.discretise(lifetime, wide).probabilities
    later = Pmf(grid, p[: grid.size])

    weights = age_pmf.probabilities
    survival = 1.0 - np.cumsum(p[:age_size])  # P(L > age_k)
    first = np.zeros(grid.size)
    for k in np.flatnonzero(weights):
        if k == 0:
            first += weights[0] * p[: grid.size]  # a new asset: no conditioning
        elif survival[k] < tail_tolerance:
            first[0] += weights[k]  # essentially past all of its life: fails at once
        else:
            # cell i is P(L in cell k+i) / P(L > age); the remaining life of 0 has no mass
            first[1:] += weights[k] * p[k + 1 : k + grid.size] / survival[k]
    first /= weights.sum()  # the age mass beyond the grid (within tolerance) is spread out
    return Lifetimes(first=Pmf(grid, np.minimum(first, 1.0)), later=later)
