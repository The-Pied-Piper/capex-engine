"""What stage 1 keeps: the spend of a bundle of assets at one inflation point, as windows of the
money grid. It writes and reads its own bytes, so no array crosses a port."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from capex_engine.compute.domain.requests import View
from capex_engine.compute.domain.window import SpendWindow

_VIEWS = (View.PER_PERIOD, View.CUMULATIVE)


@dataclass(frozen=True, slots=True)
class Stage1Output:
    """The priced bundle: for each view and report-period end `k` (an index into the time
    grid's period ends), the bundle's joint spend as a window of the money grid and the mean
    spend of each asset in grid steps, one for each asset of the bundle in order. `quantities`
    are the units of each asset."""

    quantities: NDArray[np.float64]
    windows: dict[tuple[View, int], SpendWindow]
    means: dict[tuple[View, int], NDArray[np.float64]]

    def items(self) -> Iterator[tuple[View, int, Stage1Output]]:
        """The output split into one output for each view and period end, which is how it is
        kept: each holds the bundle's quantities and the one window and mean of its view and
        period end, so a reader that needs one period and view reads only that."""
        for (view, k), window in self.windows.items():
            yield (
                view,
                k,
                Stage1Output(
                    self.quantities, {(view, k): window}, {(view, k): self.means[view, k]}
                ),
            )

    def to_plain(self) -> tuple[tuple[int, ...], bytes]:
        """The output as one flat array of 64-bit floats: its shape and its bytes. Whole numbers
        are held exactly, so reading it back gives the same values."""
        pieces: list[NDArray[np.float64]] = [
            np.array([self.quantities.size, len(self.windows)], dtype=np.float64),
            self.quantities,
        ]
        for (view, k), window in self.windows.items():
            pieces.append(
                np.array(
                    [_VIEWS.index(view), k, window.start, window.probabilities.size],
                    dtype=np.float64,
                )
            )
            pieces.append(self.means[view, k])
            pieces.append(window.probabilities)
        flat = np.ascontiguousarray(np.concatenate(pieces), dtype=np.float64)
        return flat.shape, flat.tobytes()

    @staticmethod
    def from_plain(shape: tuple[int, ...], data: bytes) -> Stage1Output:
        """The output that `to_plain` wrote. `ValueError` if the bytes are not one."""
        flat = np.frombuffer(data, dtype=np.float64)  # a view: nothing is copied
        if flat.shape != shape or flat.size < 2:
            raise ValueError("stored stage 1 result does not match its shape")
        assets, entries = int(flat[0]), int(flat[1])
        at = 2 + assets
        quantities = flat[2:at]
        windows: dict[tuple[View, int], SpendWindow] = {}
        means: dict[tuple[View, int], NDArray[np.float64]] = {}
        for _ in range(entries):
            view, k, start, length = (int(x) for x in flat[at : at + 4])
            at += 4
            means[_VIEWS[view], k] = flat[at : at + assets]
            at += assets
            windows[_VIEWS[view], k] = SpendWindow(start, flat[at : at + length])
            at += length
        if at != flat.size:
            raise ValueError("stored stage 1 result does not match its shape")
        return Stage1Output(quantities, windows, means)
