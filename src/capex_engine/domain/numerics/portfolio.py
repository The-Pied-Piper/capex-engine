"""Steps 5 and 6 of the forecast: assets combined by convolution, blended over scenarios,
with each event's expected share (the drivers).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from capex_engine.domain.numerics.dollars import AssetSpend
from capex_engine.domain.numerics.grid import Grid, Unit
from capex_engine.domain.numerics.pmf import Pmf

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
    convolution of theirs, and an event's `quantity` identical units are its one-unit spend
    convolved that many times (by repeated squaring). Each convolution is an FFT and is cut back
    to the money grid at once, so a sum never wraps round onto small spends however many units
    there are; what passes the end of the grid is dropped (the grid is built so that only the
    cost tail within `tail_tolerance` per replacement can). Event order cannot matter.

    `drivers` are each event's expected spend per period. `ValueError` is raised for no
    scenario or no event, weights that are negative or do not add up to 1, a `quantity` below 1,
    or spends that do not match in event count, period count and money grid.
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
    fft_size = 1 << (2 * size - 2).bit_length() if size > 1 else 1
    points = grid.points()

    def convolve(left: NDArray[np.float64], right: NDArray[np.float64]) -> NDArray[np.float64]:
        """The sum of two independent spends, cut back to the grid. Two spends fit in an FFT
        of `2 * size - 1` points without wrapping, and the part past the grid is dropped here,
        before the next convolution, so a long chain of units cannot wrap either."""
        joined = np.fft.irfft(np.fft.rfft(left, fft_size) * np.fft.rfft(right, fft_size), fft_size)
        cut = np.maximum(joined[:size], 0.0)
        # FFT rounding adds a hair to the total, and a long chain of units adds up to more than
        # `Pmf` allows; the total cannot exceed what the two spends had (nor 1), so scale it down
        limit = min(1.0, float(left.sum()) * float(right.sum()))
        total = float(cut.sum())
        return cut * (limit / total) if total > limit else cut

    def units(one_unit: NDArray[np.float64], quantity: int) -> NDArray[np.float64]:
        """`quantity` units: the one-unit spend convolved that many times, by squaring."""
        result: NDArray[np.float64] | None = None
        square = one_unit
        while True:
            if quantity & 1:
                result = square if result is None else convolve(result, square)
            quantity >>= 1
            if not quantity:
                break
            square = convolve(square, square)
        assert result is not None
        return result

    def blend(views: list[list[Pmf]]) -> tuple[Pmf, ...]:
        """`views[j][s * events + i]`: scenario `s`, event `i`, period `j`."""
        results = []
        for pmfs in views:
            total = np.zeros(size)
            for s, weight in enumerate(weights):
                product: NDArray[np.float64] | None = None
                for i, quantity in enumerate(quantities):
                    spend = units(pmfs[s * events + i].probabilities, quantity)
                    product = spend if product is None else convolve(product, spend)
                assert product is not None
                total += weight * product
            results.append(Pmf(grid, np.clip(total, 0.0, 1.0)))
        return tuple(results)

    def view(pick: str) -> list[list[Pmf]]:
        return [
            [getattr(spend, pick)[j] for scenario in scenarios for spend in scenario.spends]
            for j in range(periods)
        ]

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
        per_period=blend(view("per_period")) if has_per_period else (),
        cumulative=blend(view("cumulative")) if has_cumulative else (),
        drivers=expected("per_period") if has_per_period else (),
        cumulative_drivers=expected("cumulative") if has_cumulative else (),
    )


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
