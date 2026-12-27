"""Today's `forecast()` entry, until ticket 5 replaces it: it builds the compute requests from a
`Portfolio` and `ForecastSettings` and runs the three stages in turn through the compute service,
with an in-memory store. There is one calculation: the stages.

TEMPORARY. This is the one module of the compute hexagon that imports the forecast model
(`capex_engine.domain.model`), and it sits beside the hexagon's two layers, not in either.
Ticket 5 (#106) makes `ForecastService` break the work down itself and removes this module.
"""

from __future__ import annotations

from capex_engine.compute.application.ports.driven.stage_results import (
    StageResultNotFound,
    StoredStage,
)
from capex_engine.compute.application.services.compute_service import ComputeService
from capex_engine.compute.domain.kernel import KernelRegistry
from capex_engine.compute.domain.periods import timeline
from capex_engine.compute.domain.requests import (
    AssetRequest,
    CategoryOffset,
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

_RUN = "forecast"


class _MemoryStore:
    """Keeps stage results in a dict, for the one call of `forecast()`."""

    def __init__(self) -> None:
        self._kept: dict[tuple[str, str], StoredStage] = {}

    def save(self, run_id: str, key: str, stored: StoredStage) -> None:
        self._kept[run_id, key] = stored

    def load(self, run_id: str, key: str) -> StoredStage:
        try:
            return self._kept[run_id, key]
        except KeyError:
            raise StageResultNotFound(f"nothing is kept for run {run_id!r} under {key!r}") from None

    def remove_run(self, run_id: str) -> None:
        self._kept = {k: v for k, v in self._kept.items() if k[0] != run_id}


def forecast(
    portfolio: Portfolio, settings: ForecastSettings, kernels: KernelRegistry
) -> ReserveForecast:
    """The spend distribution of `portfolio` per reporting period and cumulatively.

    Runs stage 0, stage 1 once for each inflation point (with every asset in one bundle) and
    stage 2 for each report period and view, and builds the `ReserveForecast` from the tables.
    `ValueError` is raised for a portfolio without events, two events with one id, and for
    whatever the stages report (a grid too big, a rate of -100%).
    """
    service = ComputeService(kernels, _MemoryStore())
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
    sized = service.size_grids(Stage0Request(_RUN, stage_settings, assets, inflation))
    if sized.grids is None:
        raise ValueError(sized.error)
    grids = sized.grids
    parts: list[Stage1Part] = []
    for index, point in enumerate(grids.points):
        priced = service.price_assets(
            Stage1Request(_RUN, stage_settings, assets, grids.factors, grids.money, point)
        )
        if priced.key is None:
            raise ValueError(priced.error)
        parts.append(Stage1Part(priced.key, index, point.weight, tuple(a.id for a in assets)))
    totals: dict[View, list[PeriodDistribution]] = {view: [] for view in stage_settings.views}
    for view in totals:
        for period in range(len(timeline(stage_settings).periods)):
            total = service.total_report_date(
                Stage2Request(
                    _RUN,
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
