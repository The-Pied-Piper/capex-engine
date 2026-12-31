"""Test support for the forecast side: the in-process dispatcher, and `forecast()` over it.

`InProcessDispatcher` implements the driven port `WorkComputing` in one process, so most tests
spawn no worker. It is the one place that imports both hexagons. It calls the compute hexagon's
driver port through the forecast-side mapping, the JSON text and the compute-side mapping, as a
worker process would, so what it computes is what a worker would. It uses no compute inbound
adapter: it calls the driver port itself.

A family that exists only in a test (the oracle's Weibull cost, say) is not in the shared base's
lookup and cannot be written into a packet. For such a portfolio the dispatcher is built with
`through_packets=False`: it then turns each unit into the compute request field for field, in
this file, and calls the driver port directly. `forecast()` picks the way by the families the
portfolio uses.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from decimal import Decimal
from typing import cast

from capex_engine.adapters.compute import packet_mapping as compute_mapping
from capex_engine.adapters.forecast import packet_mapping
from capex_engine.base.distribution import Distribution
from capex_engine.base.families.dirac import Dirac
from capex_engine.base.lookup import family_names
from capex_engine.base.values import Duration, Rate
from capex_engine.composition import compute_registrations
from capex_engine.composition import forecast_registrations as registrations
from capex_engine.compute.application.ports.driver.stage_computing import StageComputing
from capex_engine.compute.application.services.compute_service import ComputeService
from capex_engine.compute.domain import requests as req
from capex_engine.compute.domain import results as res
from capex_engine.compute.domain.kernel import KernelRegistry
from capex_engine.forecast.application.inputs import (
    Defaults,
    EventDraft,
    InflationDraft,
    PortfolioDraft,
)
from capex_engine.forecast.application.services.forecast_service import ForecastService
from capex_engine.forecast.domain import work_units as wu
from capex_engine.forecast.domain.enums import Renewal
from capex_engine.forecast.domain.forecast import ReserveForecast
from capex_engine.forecast.domain.portfolio import Portfolio
from capex_engine.forecast.domain.settings import ForecastSettings
from capex_engine.packets import dto, wire
from tests.compute.memory_stage_store import MemoryStageStore

ONE_BUNDLE = 1_000_000
"""A bundle size that puts every asset of a test portfolio in one stage 1 unit."""


class InProcessDispatcher:
    """Implements `WorkComputing` by calling `stages` in this process."""

    def __init__(self, stages: StageComputing, through_packets: bool = True) -> None:
        self._stages = stages
        self._through_packets = through_packets
        self.packets: list[str] = []
        """The JSON text of every packet sent, in order (empty when not `through_packets`)."""
        self.begun: list[str] = []
        self.ended: list[str] = []
        self.batches: list[int] = []
        """The number of units of each `compute` call."""

    def begin(self) -> str:
        run = uuid.uuid4().hex
        self.begun.append(run)
        return run

    def compute[R](self, run: str, units: Sequence[wu.WorkUnit[R]]) -> tuple[R, ...]:
        self.batches.append(len(units))
        results = [self._one(run, unit) for unit in units]
        return cast("tuple[R, ...]", tuple(results))

    def end(self, run: str) -> None:
        self.ended.append(run)
        if self._through_packets:
            text = self._answer(wire.encode(packet_mapping.to_discard_packet(run)))
            packet_mapping.check_discarded(wire.decode_result(text))
        else:
            self._stages.discard_run(req.DiscardRequest(run))

    def _answer(self, text: str) -> str:
        """The JSON text of the answer to a packet: the compute mapping, the driver port, the
        compute mapping back."""
        request = compute_mapping.to_request(wire.decode_packet(text))
        if isinstance(request, dto.FailedPacketResult):
            return wire.encode(request)
        match request:
            case req.Stage0Request():
                result: compute_mapping.ComputeResult = self._stages.size_grids(request)
            case req.Stage1Request():
                result = self._stages.price_assets(request)
            case req.Stage2Request():
                result = self._stages.total_report_date(request)
            case req.DiscardRequest():
                result = self._stages.discard_run(request)
        return wire.encode(compute_mapping.to_packet_result(result))

    def _one(self, run: str, unit: wu.WorkUnit[object]) -> wu.WorkResult:
        if not self._through_packets:
            return _direct(self._stages, run, unit)
        text = wire.encode(packet_mapping.to_packet(run, unit))
        self.packets.append(text)
        return packet_mapping.to_result(unit, wire.decode_result(self._answer(text)))


def in_process(
    kernels: KernelRegistry | None = None, through_packets: bool = True
) -> InProcessDispatcher:
    """A dispatcher over a new compute service that keeps its stage results in memory."""
    if kernels is None:
        kernels = compute_registrations.kernels()
    return InProcessDispatcher(ComputeService(kernels, MemoryStageStore()), through_packets)


def defaults() -> Defaults:
    """Defaults that no test depends on (the helpers below give every field)."""
    return Defaults(
        economy_inflation=Dirac(Rate(Decimal("0.02"))),
        category_offset=Dirac(Rate(Decimal(0))),
        current_age=Dirac(Duration(Decimal(0))),
        quantity=1,
        renewal=Renewal.LIKE_NEW,
    )


def forecast_service(
    kernels: KernelRegistry,
    defaults: Defaults,
    bundle_size: int = ONE_BUNDLE,
    through_packets: bool = True,
) -> ForecastService:
    """A `ForecastService` over an in-process dispatcher with `kernels`."""
    return ForecastService(in_process(kernels, through_packets), defaults, bundle_size)


def in_process_forecaster() -> ForecastService:
    """What `build_forecaster()` builds, over an in-process dispatcher and the registered
    defaults, with every asset in one stage 1 unit."""
    return ForecastService(in_process(), registrations.defaults(), ONE_BUNDLE)


def forecast(
    portfolio: Portfolio,
    settings: ForecastSettings,
    kernels: KernelRegistry,
    bundle_size: int = ONE_BUNDLE,
) -> ReserveForecast:
    """The forecast of `portfolio`, through the service and an in-process dispatcher over
    `kernels`. The units go through the packets unless the portfolio uses a family that only
    a test knows."""
    names = set(family_names())
    through_packets = _families(portfolio) <= names
    service = forecast_service(kernels, defaults(), bundle_size, through_packets)
    return service.forecast(to_draft(portfolio), settings)


def to_draft(portfolio: Portfolio) -> PortfolioDraft:
    """The draft that means `portfolio`: every field given, so no default applies."""
    return PortfolioDraft(
        events=tuple(
            EventDraft(
                id=e.id,
                name=e.name,
                lifetime=e.lifetime,
                cost=e.cost,
                cost_as_of=e.cost_as_of,
                current_age=e.current_age,
                quantity=e.quantity,
                renewal=e.renewal,
                category=e.category,
                origin=e.origin,
            )
            for e in portfolio.events
        ),
        inflation=InflationDraft(
            economy=portfolio.inflation.economy,
            categories={c: v.offset for c, v in portfolio.inflation.categories.items()},
        ),
    )


def _families(portfolio: Portfolio) -> set[str]:
    found: set[str] = set()
    distributions: list[Distribution[Duration] | Distribution[object] | object] = []
    for e in portfolio.events:
        distributions += [e.lifetime, e.cost, e.current_age]
    distributions.append(portfolio.inflation.economy)
    distributions += [c.offset for c in portfolio.inflation.categories.values()]
    for d in distributions:
        found.add(cast("Distribution[object]", d).family)
    return found


# ---- A unit as the compute request it stands for, written field by field ----


def _settings(s: wu.WorkSettings) -> req.StageSettings:
    return req.StageSettings(
        start=s.start,
        horizon=s.horizon,
        currency=s.currency,
        report_period=req.ReportPeriod(s.report_period.value),
        views=frozenset(req.View(v.value) for v in s.views),
        time_step=req.TimeStep(s.time_step.value),
        money_step=s.money_step,
        tail_tolerance=s.tail_tolerance,
        inflation_points=s.inflation_points,
        tail_trim=s.tail_trim,
        dated_money_points=s.dated_money_points,
        dated_bin_days=s.dated_bin_days,
    )


def _asset(a: wu.WorkAsset) -> req.AssetRequest:
    return req.AssetRequest(
        a.id, a.lifetime, a.cost, a.cost_as_of, a.current_age, a.quantity, a.category
    )


def _direct(stages: StageComputing, run: str, unit: wu.WorkUnit[object]) -> wu.WorkResult:
    match unit:
        case wu.Stage0Unit():
            sized = stages.size_grids(
                req.Stage0Request(
                    run,
                    _settings(unit.settings),
                    tuple(_asset(a) for a in unit.assets),
                    req.InflationRequest(
                        unit.inflation.economy,
                        tuple(
                            req.CategoryOffset(c.category, c.offset)
                            for c in unit.inflation.categories
                        ),
                    ),
                )
            )
            g = sized.grids
            return wu.Stage0Result(
                None
                if g is None
                else wu.WorkGridDescription(
                    wu.WorkMoneyGrid(g.money.step, g.money.size),
                    tuple(wu.WorkInflationPoint(p.weight, p.economy, p.offsets) for p in g.points),
                    tuple(
                        wu.WorkAssetFactors(f.smallest, f.largest, f.largest_from_start)
                        for f in g.factors
                    ),
                    g.replacements,
                    g.periods,
                ),
                sized.error,
            )
        case wu.Stage1Unit():
            priced = stages.price_assets(
                req.Stage1Request(
                    run,
                    _settings(unit.settings),
                    tuple(_asset(a) for a in unit.assets),
                    tuple(
                        res.AssetFactors(f.smallest, f.largest, f.largest_from_start)
                        for f in unit.factors
                    ),
                    res.MoneyGrid(unit.money.step, unit.money.size),
                    res.InflationPoint(unit.point.weight, unit.point.economy, unit.point.offsets),
                )
            )
            return wu.Stage1Result(priced.key, priced.error)
        case wu.Stage2Unit():
            total = stages.total_report_date(
                req.Stage2Request(
                    run,
                    _settings(unit.settings),
                    res.MoneyGrid(unit.money.step, unit.money.size),
                    unit.replacements,
                    unit.period,
                    req.View(unit.view.value),
                    tuple(
                        req.Stage1Part(p.key, p.point, p.weight, p.asset_ids) for p in unit.parts
                    ),
                )
            )
            t = total.period
            return wu.Stage2Result(
                None
                if t is None
                else wu.WorkPeriodTable(t.start, t.end, t.table, t.expected, t.drivers),
                total.error,
            )
    raise TypeError(f"{type(unit).__name__} is not a work unit")
