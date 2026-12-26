"""Steps 5 and 6 of the forecast: assets combined by convolution, blended over scenarios,
with each event's expected share (the drivers).
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from capex_engine.domain.numerics.dollars import AssetSpend
from capex_engine.domain.numerics.grid import Grid, Unit
from capex_engine.domain.numerics.pmf import Pmf
from capex_engine.domain.numerics.window import SpendWindow, fft_length

WEIGHT_TOLERANCE = 1e-9
"""How far the scenario weights may be from adding up to 1."""


@dataclass(frozen=True, slots=True)
class ScenarioSpend:
    """One quadrature point: its weight and the inflated spend of every event in it.

    `spends[i]` is event `i`'s spend for one unit (`inflate_spend`), the same order and the
    same periods in every scenario.
    """

    weight: float
    spends: tuple[AssetSpend, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "spends", tuple(self.spends))


@dataclass(frozen=True, slots=True)
class PortfolioSpend:
    """The portfolio's spend on the money grid, per reporting period and cumulatively.

    Each `Pmf` sums to at most 1; the rest is the cost tail left out of the money grid. A view
    the spends did not have is an empty tuple, with its drivers.
    """

    per_period: tuple[Pmf, ...]
    cumulative: tuple[Pmf, ...]
    drivers: tuple[tuple[float, ...], ...]
    """`drivers[j][i]` is event `i`'s expected spend in period `j`, in the money grid's units
    (the currency's smallest unit), for all its `quantity` units. The scenarios are blended."""
    cumulative_drivers: tuple[tuple[float, ...], ...] = ()
    """`cumulative_drivers[j][i]` is event `i`'s expected spend from the start to the end of
    period `j`, in the same units. It is the mean of the event's cumulative spend, which
    equals the sum of `drivers` up to period `j` (the two views agree, architecture.md step 4)."""


def combine_spend(scenarios: Sequence[ScenarioSpend], quantities: Sequence[int]) -> PortfolioSpend:
    """Convolve the events' spend in each scenario, then blend the scenarios by weight.

    Within a scenario the events are independent, so the spend of the portfolio is the
    convolution of theirs (`convolve_windows`), and an event's `quantity` identical units are
    its one-unit spend convolved that many times. What passes the end of the money grid is
    dropped (the grid is built so that only the cost tail within `tail_tolerance` per
    replacement can). Event order cannot matter.

    `drivers` are each event's expected spend per period. `ValueError` is raised for no
    scenario or no event, weights that are negative or do not add up to 1, a `quantity` below 1,
    or spends that do not match in event count, period count and money grid. This takes every
    scenario's spends at once; `forecast()` combines one period and scenario at a time, as
    windows, to keep the memory small.
    """
    if not scenarios:
        raise ValueError("at least one scenario is needed")
    events = len(quantities)
    if events == 0:
        raise ValueError("at least one event is needed")
    if any(quantity < 1 for quantity in quantities):
        raise ValueError(f"quantity must be at least 1, got {min(quantities)}")
    weights = np.array([scenario.weight for scenario in scenarios], dtype=np.float64)
    if not np.all(np.isfinite(weights)) or np.any(weights < 0):
        raise ValueError("scenario weights must be finite and not negative")
    if abs(float(weights.sum()) - 1.0) > WEIGHT_TOLERANCE:
        raise ValueError(f"scenario weights add up to {float(weights.sum())}, not 1")
    grid, periods, has_per_period, has_cumulative = _common_grid(scenarios, events)
    size = grid.size
    points = grid.points()

    def blend(pick: str) -> tuple[Pmf, ...]:
        results = []
        for j in range(periods):
            total = np.zeros(size)
            for weight, scenario in zip(weights, scenarios, strict=True):
                windows = [SpendWindow.of(getattr(spend, pick)[j]) for spend in scenario.spends]
                joined = convolve_windows(windows, quantities, size)
                total[joined.start : joined.start + joined.probabilities.size] += (
                    weight * joined.probabilities
                )
            results.append(Pmf(grid, np.clip(total, 0.0, 1.0)))
        return tuple(results)

    def expected(pick: str) -> tuple[tuple[float, ...], ...]:
        return tuple(
            tuple(
                quantity
                * math.fsum(
                    float(weight) * _mean(getattr(scenario.spends[i], pick)[j], points)
                    for weight, scenario in zip(weights, scenarios, strict=True)
                )
                for i, quantity in enumerate(quantities)
            )
            for j in range(periods)
        )

    return PortfolioSpend(
        per_period=blend("per_period") if has_per_period else (),
        cumulative=blend("cumulative") if has_cumulative else (),
        drivers=expected("per_period") if has_per_period else (),
        cumulative_drivers=expected("cumulative") if has_cumulative else (),
    )


def convolve_windows(
    windows: Sequence[SpendWindow], quantities: Sequence[int], size: int, trim: float = 0.0
) -> SpendWindow:
    """The spend of independent events with spends `windows` (`quantities[i]` identical units
    of event `i`), as a window of a money grid of `size` points; what is past the grid is dropped.

    An event's units are its spend convolved that many times, by repeated squaring, and the
    events are then convolved two at a time, the two shortest first, each convolution an FFT just
    long enough for the two windows (so it cannot wrap round), and each result is cut at the end
    of the grid. The cost is that of the windows' lengths, not the grid's. `trim` cuts
    that much probability from each end of every event's window before it is convolved, and
    from each square and product of an event's units (0 cuts only what is exactly 0). What an
    event's units lose is carried into every unit, so the probability lost is at most
    `4 * trim * sum(quantities)`, in the tails (measured, `test_window.py`).
    """
    pieces = [
        _units(window.trimmed(trim), quantity, size, trim)
        for window, quantity in zip(windows, quantities, strict=True)
    ]
    heap = [(piece.probabilities.size, k, piece) for k, piece in enumerate(pieces)]
    heapq.heapify(heap)
    counter = len(heap)
    while len(heap) > 1:
        _, _, left = heapq.heappop(heap)
        _, _, right = heapq.heappop(heap)
        joined = _convolve(left, right, size)
        heapq.heappush(heap, (joined.probabilities.size, counter, joined))
        counter += 1
    _, _, result = heap[0]
    room = size - result.start
    return SpendWindow(result.start, result.probabilities[: max(room, 0)])


def _units(window: SpendWindow, quantity: int, size: int, trim: float) -> SpendWindow:
    """`quantity` units: the one-unit spend convolved that many times, by squaring."""
    result: SpendWindow | None = None
    square = window
    while True:
        if quantity & 1:
            result = square if result is None else _convolve(result, square, size).trimmed(trim)
        quantity >>= 1
        if not quantity:
            break
        square = _convolve(square, square, size).trimmed(trim)
    assert result is not None
    return result


def _convolve(left: SpendWindow, right: SpendWindow, size: int) -> SpendWindow:
    """The sum of two independent spends: a window `len(left) + len(right) - 1` long, cut at the
    end of the money grid of `size` points (so a long chain of units cannot grow without end)."""
    a, b = left.probabilities, right.probabilities
    if a.size == 0 or b.size == 0:
        return SpendWindow(left.start + right.start, a[:0])
    start = left.start + right.start
    length = min(a.size + b.size - 1, max(size - start, 0))
    if length == 0:
        return SpendWindow(start, a[:0])
    fft_size = fft_length(a.size + b.size - 1)  # long enough that nothing wraps round
    joined = np.fft.irfft(np.fft.rfft(a, fft_size) * np.fft.rfft(b, fft_size), fft_size)
    cut = np.maximum(joined[:length], 0.0)
    # FFT rounding adds a hair to the total, and a long chain of units adds up to more than
    # `Pmf` allows; the total cannot exceed what the two spends had (nor 1), so scale it down
    limit = min(1.0, float(a.sum()) * float(b.sum()))
    total = float(cut.sum())
    return SpendWindow(start, cut * (limit / total) if total > limit else cut)


def _mean(pmf: Pmf, points: NDArray[np.float64]) -> float:
    return float(np.dot(pmf.probabilities, points))


def _common_grid(scenarios: Sequence[ScenarioSpend], events: int) -> tuple[Grid, int, bool, bool]:
    """The money grid every spend sits on, the number of periods and which views the spends
    have, after checking the spends fit together. A view is either in every spend or in none."""
    grid: Grid | None = None
    if not scenarios[0].spends:
        raise ValueError("at least one period is needed")
    first = scenarios[0].spends[0]
    has_per_period = bool(first.per_period)
    has_cumulative = bool(first.cumulative)
    periods = len(first.cumulative) if has_cumulative else len(first.per_period)
    for scenario in scenarios:
        if len(scenario.spends) != events:
            raise ValueError(f"expected {events} events in every scenario")
        for spend in scenario.spends:
            for built, wanted in (
                (spend.per_period, has_per_period),
                (spend.cumulative, has_cumulative),
            ):
                if len(built) != (periods if wanted else 0):
                    raise ValueError(f"expected {periods} periods in every spend")
            for pmf in (*spend.per_period, *spend.cumulative):
                grid = grid or pmf.grid
                if pmf.grid != grid:
                    raise ValueError("every spend must sit on the same money grid")
    if grid is None:
        raise ValueError("at least one period is needed")
    if grid.unit is not Unit.MONEY or grid.start != 0.0:
        raise ValueError("the spend goes on a MONEY grid that starts at 0")
    return grid, periods, has_per_period, has_cumulative
