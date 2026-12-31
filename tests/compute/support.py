"""Compute requests for the tests of the stages: a small portfolio, and the three stages run
through any `StageComputing`."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from capex_engine.base.families.dirac import Dirac
from capex_engine.base.families.weibull import Weibull
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.compute.application.ports.driver.stage_computing import StageComputing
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

USD = Currency("USD")
START = date(2030, 1, 1)
RUN = "run-1"


def years(n: int) -> Duration:
    return Duration.from_years(n)


def asset(
    id_: str, shape: float = 3.0, scale: int = 6, cost: int = 1000, quantity: int = 1,
    category: str | None = None,
) -> AssetRequest:  # fmt: skip
    return AssetRequest(
        id=id_,
        lifetime=Weibull(shape, years(scale)),
        cost=Dirac(Money(Decimal(cost), USD)),
        cost_as_of=START,
        current_age=Dirac(Duration(Decimal(0))),
        quantity=quantity,
        category=category,
    )


def inflation(rate: str = "0.03", offsets: tuple[CategoryOffset, ...] = ()) -> InflationRequest:
    return InflationRequest(Dirac(Rate(Decimal(rate))), offsets)


def settings(
    horizon: int = 10,
    views: frozenset[View] = frozenset(View),
    report_period: ReportPeriod = ReportPeriod.YEAR,
    inflation_points: int = 16,
) -> StageSettings:
    return StageSettings(
        start=START,
        horizon=years(horizon),
        currency=USD,
        report_period=report_period,
        views=views,
        time_step=TimeStep.DAY,
        money_step=None,
        tail_tolerance=1e-9,
        inflation_points=inflation_points,
        dated_money_points=262_144,
        dated_bin_days=91.3125,
    )


def run_stages(
    service: StageComputing,
    assets: tuple[AssetRequest, ...],
    inflation_: InflationRequest,
    settings_: StageSettings,
    bundle_size: int | None = None,
) -> dict[View, list[PeriodTable]]:
    """The three stages through the driver port, the assets in bundles of `bundle_size`
    (all in one bundle if `None`). Returns the tables of each view, by period."""
    sized = service.size_grids(Stage0Request(RUN, settings_, assets, inflation_))
    assert sized.grids is not None, sized.error
    grids = sized.grids
    size = bundle_size or len(assets)
    parts: list[Stage1Part] = []
    for index, point in enumerate(grids.points):
        for first in range(0, len(assets), size):
            bundle = assets[first : first + size]
            priced = service.price_assets(
                Stage1Request(
                    RUN, settings_, bundle, grids.factors[first : first + size], grids.money, point
                )
            )
            assert priced.key is not None, priced.error
            parts.append(Stage1Part(priced.key, index, point.weight, tuple(a.id for a in bundle)))
    out: dict[View, list[PeriodTable]] = {}
    for view in sorted(settings_.views, key=lambda v: v.value):
        out[view] = []
        for period in range(len(timeline(settings_).periods)):
            total = service.total_report_date(
                Stage2Request(
                    RUN, settings_, grids.money, grids.replacements, period, view, tuple(parts)
                )
            )
            assert total.period is not None, total.error
            out[view].append(total.period)
    return out
