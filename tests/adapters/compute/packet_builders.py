"""Test helper: the packet for a compute request, written out field by field. It stands in for
the forecast side's packet mapping, which a later ticket adds."""

from __future__ import annotations

from capex_engine.base.distribution import Distribution, kinds_of
from capex_engine.base.kinds import Kind
from capex_engine.base.values import Duration, Money, Rate
from capex_engine.compute.domain.requests import (
    AssetRequest,
    DiscardRequest,
    InflationRequest,
    Stage0Request,
    Stage1Request,
    Stage2Request,
    StageSettings,
)
from capex_engine.compute.domain.results import AssetFactors, InflationPoint, MoneyGrid
from capex_engine.packets import dto


def money(m: Money) -> dto.MoneyDto:
    return dto.MoneyDto(*m.to_plain())


def distribution(
    d: Distribution[Duration] | Distribution[Money] | Distribution[Rate],
) -> dto.DistributionDto:
    kinds = kinds_of(d)
    params = []
    for name, value in d.params().items():
        kind = kinds[name]
        plain: float | str | dto.MoneyDto
        if isinstance(value, Duration):
            plain = value.to_plain()
        elif isinstance(value, Money):
            plain = money(value)
        elif isinstance(value, Rate):
            plain = value.to_plain()
        else:
            plain = float(value)
        assert kind in Kind
        params.append(dto.ParamDto(name, kind.value, plain))
    return dto.DistributionDto(d.family, tuple(params))


def settings(s: StageSettings) -> dto.SettingsDto:
    return dto.SettingsDto(
        start=s.start.isoformat(),
        horizon_days=s.horizon.to_plain(),
        currency=s.currency.code,
        report_period=s.report_period.value,
        views=tuple(sorted(v.value for v in s.views)),
        time_step=s.time_step.value,
        money_step=None if s.money_step is None else money(s.money_step),
        tail_tolerance=s.tail_tolerance,
        inflation_points=s.inflation_points,
        tail_trim=s.tail_trim,
    )


def asset(a: AssetRequest) -> dto.AssetDto:
    return dto.AssetDto(
        a.id,
        distribution(a.lifetime),
        distribution(a.cost),
        a.cost_as_of.isoformat(),
        distribution(a.current_age),
        a.quantity,
        a.category,
    )


def inflation(i: InflationRequest) -> dto.InflationDto:
    return dto.InflationDto(
        distribution(i.economy),
        tuple(dto.CategoryOffsetDto(c.category, distribution(c.offset)) for c in i.categories),
    )


def money_grid(g: MoneyGrid) -> dto.MoneyGridDto:
    return dto.MoneyGridDto(g.step, g.size)


def point(p: InflationPoint) -> dto.InflationPointDto:
    return dto.InflationPointDto(
        p.weight, p.economy, tuple(dto.OffsetDto(c, o) for c, o in p.offsets)
    )


def factors(f: AssetFactors) -> dto.AssetFactorsDto:
    return dto.AssetFactorsDto(f.smallest, f.largest, f.largest_from_start)


def packet(
    request: Stage0Request | Stage1Request | Stage2Request | DiscardRequest,
) -> dto.Packet:
    match request:
        case Stage0Request():
            return dto.Stage0Packet(
                request.run_id,
                settings(request.settings),
                tuple(asset(a) for a in request.assets),
                inflation(request.inflation),
            )
        case Stage1Request():
            return dto.Stage1Packet(
                request.run_id,
                settings(request.settings),
                tuple(asset(a) for a in request.assets),
                tuple(factors(f) for f in request.factors),
                money_grid(request.money),
                point(request.point),
            )
        case Stage2Request():
            return dto.Stage2Packet(
                request.run_id,
                settings(request.settings),
                money_grid(request.money),
                request.replacements,
                request.period,
                request.view.value,
                tuple(
                    dto.Stage1PartDto(p.key, p.point, p.weight, p.asset_ids) for p in request.parts
                ),
            )
        case DiscardRequest():
            return dto.DiscardPacket(request.run_id)
