"""Step 2 of the forecast: how many replacements an asset has had by each time."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from capex_engine.domain.numerics.discretiser import Lifetimes
from capex_engine.domain.numerics.grid import Grid

MAX_REPLACEMENTS = 1000
"""The most replacements counted before `replacement_counts` gives up."""


@dataclass(frozen=True, slots=True)
class ReplacementCounts:
    """`at_least[n - 1, i]` is the probability of `n` or more replacements by grid point `i`.

    There is one row for each count `n` whose probability by the end of the grid is at least
    the tolerance the counts were built with; a count that is rarer than that is left out. An
    asset that will almost surely not fail inside the grid has no rows. The array is read-only.
    """

    grid: Grid
    at_least: NDArray[np.float64]


def replacement_counts(
    lifetimes: Lifetimes, tail_tolerance: float, row_limit: int | None = None
) -> ReplacementCounts:
    """P(at least n replacements by t), for each `n` and each point `t` of the lifetimes' grid.

    The time of the n-th replacement is the first lifetime plus `n - 1` later ones, so its
    probabilities are those of the first lifetime convolved with `n - 1` copies of the later
    one, and "at least n replacements by t" is the running total of those up to `t`. Each
    convolution is done with an FFT. Counting stops at the first `n` whose probability by the
    end of the grid is below `tail_tolerance`. A lifetime that can end at once (mass on grid
    point 0) can need very many counts; more than `MAX_REPLACEMENTS` raises `ValueError`.
    With a `row_limit`, counting stops quietly once that many rows are made, for a caller that
    uses no more; the limit is not checked against `MAX_REPLACEMENTS`.

    The lifetimes sit on grid points, so the n-th replacement time is a sum of `n` rounded
    values; the rounding is the `time_step` accuracy knob, and it adds up with `n`.
    """
    grid = lifetimes.first.grid
    if lifetimes.later.grid != grid:
        raise ValueError("the first and later lifetimes must sit on the same grid")
    size = grid.size
    # A linear convolution of two `size` arrays has `2 * size - 1` entries, and only the first
    # `size` are wanted. The FFT must be at least that long, or the rest wraps round onto them.
    fft_size = 1 << (2 * size - 1).bit_length()
    later_spectrum = np.fft.rfft(lifetimes.later.probabilities, fft_size)

    current = lifetimes.first.probabilities  # the time of replacement n, as probabilities
    rows: list[NDArray[np.float64]] = []
    while row_limit is None or len(rows) < row_limit:
        by_time = np.minimum(np.cumsum(current), 1.0)
        if by_time[-1] < tail_tolerance:
            break
        if row_limit is None and len(rows) >= MAX_REPLACEMENTS:
            raise ValueError(
                f"more than {MAX_REPLACEMENTS} replacements are possible inside the grid; "
                "the lifetime is too short for the time step"
            )
        rows.append(by_time)
        convolved = np.fft.irfft(np.fft.rfft(current, fft_size) * later_spectrum, fft_size)
        current = np.maximum(convolved[:size], 0.0)  # FFT rounding can leave -1e-17

    at_least = np.array(rows, dtype=np.float64).reshape(len(rows), size)
    at_least.flags.writeable = False
    return ReplacementCounts(grid=grid, at_least=at_least)
