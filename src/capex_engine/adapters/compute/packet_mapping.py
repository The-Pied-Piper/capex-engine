"""The compute side's packet mapping: library code that the compute inbound adapters share.

It turns one packet into one compute request and one compute result into one packet result. It
builds each distribution through the shared base's lookup, and it decides nothing else. A value
that the shared base or a request type rejects as it is built does not raise: the mapping
returns a `FailedPacketResult` that carries the error, so every compute inbound adapter answers
the same way and none needs to import the shared base.

It does not read or write the byte form (`packets.wire`): the adapters do.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from capex_engine.base.distribution import Distribution, Param
from capex_engine.base.kinds import Kind
from capex_engine.base.lookup import build_distribution
from capex_engine.base.values import Currency, Duration, Money, Rate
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
from capex_engine.compute.domain.results import (
    AssetFactors,
    DiscardResult,
    GridDescription,
    InflationPoint,
    MoneyGrid,
    PeriodTable,
    Stage0Result,
    Stage1Result,
    Stage2Result,
)
from capex_engine.packets import dto

_DURATION = Duration(Decimal(0))
_MONEY = Money(Decimal(0), Currency("USD"))
_RATE = Rate(0)

type ComputeRequest = Stage0Request | Stage1Request | Stage2Request | DiscardRequest
type ComputeResult = Stage0Result | Stage1Result | Stage2Result | DiscardResult


def to_request(packet: dto.Packet) -> ComputeRequest | dto.FailedPacketResult:
    """The compute request that `packet` asks for, or a failed result if a value in it is
    rejected as the request is built."""
    try:
        return _request(packet)
    except (ValueError, TypeError) as error:
        return dto.FailedPacketResult(str(error))


def to_packet_result(result: ComputeResult) -> dto.PacketResult:
    """The packet result for a compute result."""
    match result:
        case Stage0Result():
            return dto.Stage0PacketResult(_grids_dto(result.grids), result.error)
        case Stage1Result():
            return dto.Stage1PacketResult(result.key, result.error)
        case Stage2Result():
            return dto.Stage2PacketResult(_period_dto(result.period), result.error)
        case DiscardResult():
            return dto.DiscardPacketResult(result.error)


# ---- Packets to compute requests ----


def _request(packet: dto.Packet) -> ComputeRequest:
    match packet:
        case dto.Stage0Packet():
            return Stage0Request(
                run_id=packet.run_id,
                settings=_settings(packet.settings),
                assets=tuple(_asset(a) for a in packet.assets),
                inflation=InflationRequest(
                    economy=_distribution(packet.inflation.economy, _RATE),
                    categories=tuple(
                        CategoryOffset(c.category, _distribution(c.offset, _RATE))
                        for c in packet.inflation.categories
                    ),
                ),
            )
        case dto.Stage1Packet():
            return Stage1Request(
                run_id=packet.run_id,
                settings=_settings(packet.settings),
                assets=tuple(_asset(a) for a in packet.assets),
                factors=tuple(_factors(f) for f in packet.factors),
                money=_money_grid(packet.money),
                point=_point(packet.point),
            )
        case dto.Stage2Packet():
            return Stage2Request(
                run_id=packet.run_id,
                settings=_settings(packet.settings),
                money=_money_grid(packet.money),
                replacements=packet.replacements,
                period=packet.period,
                view=View(packet.view),
                parts=tuple(
                    Stage1Part(p.key, p.point, p.weight, p.asset_ids) for p in packet.parts
                ),
            )
        case dto.DiscardPacket():
            return DiscardRequest(packet.run_id)


def _settings(s: dto.SettingsDto) -> StageSettings:
    return StageSettings(
        start=date.fromisoformat(s.start),
        horizon=Duration.from_plain(s.horizon_days),
        currency=Currency(s.currency),
        report_period=ReportPeriod(s.report_period),
        views=frozenset(View(v) for v in s.views),
        time_step=TimeStep(s.time_step),
        money_step=None if s.money_step is None else _money(s.money_step),
        tail_tolerance=s.tail_tolerance,
        inflation_points=s.inflation_points,
        tail_trim=s.tail_trim,
        dated_money_points=s.dated_money_points,
        dated_bin_days=s.dated_bin_days,
    )


def _asset(a: dto.AssetDto) -> AssetRequest:
    return AssetRequest(
        id=a.id,
        lifetime=_distribution(a.lifetime, _DURATION),
        cost=_distribution(a.cost, _MONEY),
        cost_as_of=date.fromisoformat(a.cost_as_of),
        current_age=_distribution(a.current_age, _DURATION),
        quantity=a.quantity,
        category=a.category,
    )


def _money(m: dto.MoneyDto) -> Money:
    return Money.from_plain(m.minor, m.currency)


def _money_grid(g: dto.MoneyGridDto) -> MoneyGrid:
    return MoneyGrid(g.step, g.size)


def _factors(f: dto.AssetFactorsDto) -> AssetFactors:
    return AssetFactors(f.smallest, f.largest, f.largest_from_start)


def _point(p: dto.InflationPointDto) -> InflationPoint:
    return InflationPoint(p.weight, p.economy, tuple((o.category, o.offset) for o in p.offsets))


def _distribution[T](d: dto.DistributionDto, of: T) -> Distribution[T]:
    """The distribution that `d` names, built through the shared base's lookup. It must be a
    distribution of values like `of` (a duration, an amount of money or a rate): the
    definition itself says so, by refusing a value of another type."""
    params: dict[str, Param] = {}
    for p in d.params:
        if p.name in params:
            raise ValueError(f"{d.family}: parameter {p.name!r} is given twice")
        params[p.name] = _param(p)
    distribution: Distribution[T] = build_distribution(d.family, params)
    try:
        distribution.cdf(of)
    except TypeError:
        raise ValueError(
            f"{d.family} is not a distribution of {type(of).__name__} values"
        ) from None
    except ValueError:
        pass  # a value of the right type that the distribution cannot compare, such as money of
        # another currency: the type is right
    return distribution


def _param(p: dto.ParamDto) -> Param:
    kind = Kind(p.kind)  # an unknown kind is a ValueError
    value = p.value
    match kind:
        case Kind.NUMBER if isinstance(value, float):
            return value
        case Kind.RATE if isinstance(value, float):
            return Rate.from_plain(value)
        case Kind.DURATION if isinstance(value, str):
            return Duration.from_plain(value)
        case Kind.MONEY if isinstance(value, dto.MoneyDto):
            return _money(value)
    raise ValueError(
        f"parameter {p.name!r} is a {kind.value}, which cannot be written as {value!r}"
    )


# ---- Compute results to packet results ----


def _money_dto(money: Money) -> dto.MoneyDto:
    return dto.MoneyDto(*money.to_plain())


def _grids_dto(grids: GridDescription | None) -> dto.GridDescriptionDto | None:
    if grids is None:
        return None
    return dto.GridDescriptionDto(
        money=dto.MoneyGridDto(grids.money.step, grids.money.size),
        points=tuple(
            dto.InflationPointDto(
                p.weight, p.economy, tuple(dto.OffsetDto(c, o) for c, o in p.offsets)
            )
            for p in grids.points
        ),
        factors=tuple(
            dto.AssetFactorsDto(f.smallest, f.largest, f.largest_from_start) for f in grids.factors
        ),
        replacements=grids.replacements,
        periods=grids.periods,
    )


def _period_dto(period: PeriodTable | None) -> dto.PeriodTableDto | None:
    if period is None:
        return None
    return dto.PeriodTableDto(
        start=period.start.isoformat(),
        end=period.end.isoformat(),
        table=tuple(dto.QuantileDto(p, _money_dto(m)) for p, m in period.table),
        expected=_money_dto(period.expected),
        drivers=tuple(dto.DriverDto(a, _money_dto(m)) for a, m in period.drivers),
    )
