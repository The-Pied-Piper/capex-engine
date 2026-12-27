"""Runs a forecast through the compute hexagon's driver port, as the three stages.

TEMPORARY, until ticket #106: it builds the compute requests from the forecast model and runs
stage 0, stage 1 (every asset in one bundle, one request for each inflation point) and stage 2
(each report period and view) in turn. Ticket #106 replaces it with the forecast hexagon's own
work port and the packets. It is the one place where the forecast side touches the compute
side, which `forecast-adapters-never-touch-compute` allows by name.
"""

from __future__ import annotations

import uuid

from capex_engine.compute.application.ports.driver.stage_computing import StageComputing
from capex_engine.compute.domain.periods import timeline
from capex_engine.compute.domain.requests import (
    AssetRequest,
    CategoryOffset,
    DiscardRequest,
    InflationRequest,
    ReportPeriod,
    Stage0Request,
    Stage1Part,
    Stage1Request,
    Stage2Request,
    StageSettings,
    TimeStep,
    View,
)
from capex_engine.compute.domain.results import PeriodTable
from capex_engine.domain.model import (
    ForecastSettings,
    PeriodDistribution,
    Portfolio,
    ReserveForecast,
)


class StageForecastRunner:
    """Implements `ForecastRunner` on a `StageComputing` port."""

    def __init__(self, stages: StageComputing) -> None:
        self._stages = stages

    def run(self, portfolio: Portfolio, settings: ForecastSettings) -> ReserveForecast:
        """The spend distribution of `portfolio` per reporting period and cumulatively.

        `ValueError` carries the `error` of the first stage that failed.
        """
        run = uuid.uuid4().hex
        try:
            return self._run(run, portfolio, settings)
        finally:
            self._stages.discard_run(DiscardRequest(run))

    def _run(self, run: str, portfolio: Portfolio, settings: ForecastSettings) -> ReserveForecast:
        stages = self._stages
        stage_settings = _settings(settings)
        assets = tuple(
            AssetRequest(
                id=e.id,
                lifetime=e.lifetime,
                cost=e.cost,
                cost_as_of=e.cost_as_of,
                current_age=e.current_age,
                quantity=e.quantity,
                category=e.category,
            )
            for e in portfolio.events
        )
        inflation = InflationRequest(
            portfolio.inflation.economy,
            tuple(
                CategoryOffset(name, category.offset)
                for name, category in portfolio.inflation.categories.items()
            ),
        )
        sized = stages.size_grids(Stage0Request(run, stage_settings, assets, inflation))
        if sized.grids is None:
            raise ValueError(sized.error)
        grids = sized.grids
        parts: list[Stage1Part] = []
        for index, point in enumerate(grids.points):
            priced = stages.price_assets(
                Stage1Request(run, stage_settings, assets, grids.factors, grids.money, point)
            )
            if priced.key is None:
                raise ValueError(priced.error)
            parts.append(Stage1Part(priced.key, index, point.weight, tuple(a.id for a in assets)))
        totals: dict[View, list[PeriodDistribution]] = {v: [] for v in stage_settings.views}
        for view in totals:
            for period in range(len(timeline(stage_settings).periods)):
                total = stages.total_report_date(
                    Stage2Request(
                        run,
                        stage_settings,
                        grids.money,
                        grids.replacements,
                        period,
                        view,
                        tuple(parts),
                    )
                )
                if total.period is None:
                    raise ValueError(total.error)
                totals[view].append(period_distribution(total.period))
        return ReserveForecast(
            per_period=tuple(totals.get(View.PER_PERIOD, ())),
            cumulative=tuple(totals.get(View.CUMULATIVE, ())),
        )


def _settings(settings: ForecastSettings) -> StageSettings:
    return StageSettings(
        start=settings.start,
        horizon=settings.horizon,
        currency=settings.currency,
        report_period=ReportPeriod(settings.report_period.value),
        views=frozenset(View(v.value) for v in settings.views),
        time_step=TimeStep(settings.time_step.value),
        money_step=settings.money_step,
        tail_tolerance=settings.tail_tolerance,
        inflation_points=settings.inflation_points,
        tail_trim=settings.tail_trim,
    )


def period_distribution(table: PeriodTable) -> PeriodDistribution:
    """A stage 2 table as the forecast model's `PeriodDistribution`."""
    return PeriodDistribution(
        start=table.start,
        end=table.end,
        table=table.table,
        expected=table.expected,
        drivers=dict(table.drivers),
    )
