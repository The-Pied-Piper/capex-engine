"""The assembly: builds and validates the `ReserveForecast` from the stage 2 results."""

from __future__ import annotations

from collections.abc import Sequence

from capex_engine.forecast.domain.forecast import PeriodDistribution, ReserveForecast
from capex_engine.forecast.domain.work_units import (
    Stage2Result,
    Stage2Unit,
    WorkPeriodTable,
    WorkView,
)


def assemble(units: Sequence[Stage2Unit], results: Sequence[Stage2Result]) -> ReserveForecast:
    """The forecast from the stage 2 units and their results, in the same order.

    Each result goes to the series of its unit's view, in the order given. `ValueError` carries
    the reason of a failed result, and whatever `PeriodDistribution` rejects.
    """
    if len(units) != len(results):
        raise ValueError("every stage 2 unit needs its result")
    series: dict[WorkView, list[PeriodDistribution]] = {v: [] for v in WorkView}
    for unit, result in zip(units, results, strict=True):
        if result.period is None:
            raise ValueError(result.error or "a stage 2 result holds no table")
        series[unit.view].append(period_distribution(result.period))
    return ReserveForecast(
        per_period=tuple(series[WorkView.PER_PERIOD]),
        cumulative=tuple(series[WorkView.CUMULATIVE]),
    )


def period_distribution(table: WorkPeriodTable) -> PeriodDistribution:
    """A stage 2 table as the forecast model's `PeriodDistribution`."""
    return PeriodDistribution(
        start=table.start,
        end=table.end,
        table=table.table,
        expected=table.expected,
        drivers=dict(table.drivers),
    )
