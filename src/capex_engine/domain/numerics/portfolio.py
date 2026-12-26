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

    Each `Pmf` sums to at most 1; the rest is the cost tail left out of the money grid.
    """

    per_period: tuple[Pmf, ...]
    cumulative: tuple[Pmf, ...]
    drivers: tuple[tuple[float, ...], ...]
    """`drivers[j][i]` is event `i`'s expected spend in period `j`, in the money grid's units
    (the currency's smallest unit), for all its `quantity` units. The scenarios are blended."""


def combine_spend(scenarios: Sequence[ScenarioSpend], quantities: Sequence[int]) -> PortfolioSpend:
    """Convolve the events' spend in each scenario, then blend the scenarios by weight.

    Within a scenario the events are independent, so the spend of the portfolio is the
    convolution of theirs, and an event's `quantity` identical units are its one-unit spend
    convolved that many times. Convolution is a product of spectra, so the product, the weighted
    sum over scenarios and one inverse transform per period give the same result as blending the
    scenarios' own distributions. Event order cannot matter. The FFT is long enough that the sum
    of spends never wraps round onto small spends; what passes the end of the money grid is
    dropped (the grid is built so that only the cost tail within `tail_tolerance` can).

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
    periods = len(scenarios[0].spends[0].per_period) if scenarios[0].spends else 0
    grid = _common_grid(scenarios, events, periods)
    fft_size = 1 << (2 * grid.size - 2).bit_length() if grid.size > 1 else 1
    points = grid.points()

    def blend(views: list[list[Pmf]]) -> tuple[Pmf, ...]:
        """`views[j][s * events + i]`: scenario `s`, event `i`, period `j`."""
        results = []
        for pmfs in views:
            total = np.zeros(fft_size // 2 + 1, dtype=np.complex128)
            for s, weight in enumerate(weights):
                product = np.ones_like(total)
                for i, quantity in enumerate(quantities):
                    spectrum = np.fft.rfft(pmfs[s * events + i].probabilities, fft_size)
                    product *= spectrum**quantity
                total += weight * product
            spent = np.fft.irfft(total, fft_size)[: grid.size]
            results.append(Pmf(grid, np.clip(spent, 0.0, 1.0)))
        return tuple(results)

    def view(pick: str) -> list[list[Pmf]]:
        return [
            [getattr(spend, pick)[j] for scenario in scenarios for spend in scenario.spends]
            for j in range(periods)
        ]

    drivers = tuple(
        tuple(
            quantity
            * math.fsum(
                float(weight) * _mean(scenario.spends[i].per_period[j], points)
                for weight, scenario in zip(weights, scenarios, strict=True)
            )
            for i, quantity in enumerate(quantities)
        )
        for j in range(periods)
    )
    return PortfolioSpend(
        per_period=blend(view("per_period")),
        cumulative=blend(view("cumulative")),
        drivers=drivers,
    )


def _mean(pmf: Pmf, points: NDArray[np.float64]) -> float:
    return float(np.dot(pmf.probabilities, points))


def _common_grid(scenarios: Sequence[ScenarioSpend], events: int, periods: int) -> Grid:
    """The money grid every spend sits on, after checking the spends fit together."""
    grid: Grid | None = None
    for scenario in scenarios:
        if len(scenario.spends) != events:
            raise ValueError(f"expected {events} events in every scenario")
        for spend in scenario.spends:
            if len(spend.per_period) != periods or len(spend.cumulative) != periods:
                raise ValueError(f"expected {periods} periods in every spend")
            for pmf in (*spend.per_period, *spend.cumulative):
                grid = grid or pmf.grid
                if pmf.grid != grid:
                    raise ValueError("every spend must sit on the same money grid")
    if grid is None:
        raise ValueError("at least one period is needed")
    if grid.unit is not Unit.MONEY or grid.start != 0.0:
        raise ValueError("the spend goes on a MONEY grid that starts at 0")
    return grid
