"""`SpendWindow`: the stretch of the money grid where a spend has probability.

A spend on a 1.24-million-point money grid is non-zero on a few thousand points, so steps 3 to 5
carry just that stretch and its place on the grid (architecture.md, step 3, "Windows"). It is
the memory and the time that a full-grid `Pmf` would waste.
"""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from capex_engine.domain.numerics.grid import Grid
from capex_engine.domain.numerics.pmf import Pmf


@dataclass(frozen=True, slots=True)
class SpendWindow:
    """`probabilities[k]` is the probability of money grid point `start + k`.

    Everywhere else on the grid the probability is 0. The window may be empty (no probability).
    """

    start: int
    probabilities: NDArray[np.float64]

    @property
    def total(self) -> float:
        return float(self.probabilities.sum())

    def mean_index(self) -> float:
        """The mean, in grid steps from point 0 (the mean of the money is this times the step)."""
        indices = self.start + np.arange(self.probabilities.size, dtype=np.float64)
        return float(np.dot(self.probabilities, indices))

    def trimmed(self, trim: float) -> SpendWindow:
        """The window without the ends that hold at most `trim` of probability each.

        With `trim` 0 only the points that are exactly 0 go. The mass cut is at most `trim` from
        each end, never a floor per point, so a long thin tail is kept down to the cut.
        """
        probabilities = self.probabilities
        if probabilities.size == 0:
            return self
        if trim <= 0.0:
            nonzero = np.flatnonzero(probabilities)
            if nonzero.size == 0:
                return SpendWindow(self.start, probabilities[:0])
            first, last = int(nonzero[0]), int(nonzero[-1])
        else:
            below = np.cumsum(probabilities)
            first = int(np.searchsorted(below, trim, side="right"))
            above = np.cumsum(probabilities[::-1])
            last = probabilities.size - 1 - int(np.searchsorted(above, trim, side="right"))
            if first > last:  # all the probability is within the cut
                return SpendWindow(self.start, probabilities[:0])
        return SpendWindow(self.start + first, probabilities[first : last + 1])

    def to_pmf(self, grid: Grid) -> Pmf:
        """The window as a `Pmf` on `grid` (zero outside it); what is past the grid is dropped."""
        dense = np.zeros(grid.size)
        room = grid.size - self.start
        if room > 0:
            dense[self.start : self.start + min(room, self.probabilities.size)] = (
                self.probabilities[:room]
            )
        return Pmf(grid, dense)

    @staticmethod
    def of(pmf: Pmf) -> SpendWindow:
        """The window of a whole `Pmf`, without the points that are exactly 0 at the ends."""
        return SpendWindow(0, pmf.probabilities).trimmed(0.0)


def _smooth_lengths() -> list[int]:
    found = []
    two = 1
    while two < 1 << 30:
        three = two
        while three < 1 << 30:
            five = three
            while five < 1 << 30:
                found.append(five)
                five *= 5
            three *= 3
        two *= 2
    return sorted(found)


_FFT_LENGTHS = _smooth_lengths()


def fft_length(n: int) -> int:
    """The smallest length of at least `n` that has no prime factor above 5: a length the FFT is
    fast on, at most about a fifth above `n`, against up to double for the next power of two."""
    return _FFT_LENGTHS[bisect_left(_FFT_LENGTHS, max(n, 1))]
