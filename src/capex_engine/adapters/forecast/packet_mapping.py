"""The forecast side's packet mapping: library code that the forecast outbound adapters share.

It turns one work unit into exactly one packet and one packet result into one work unit result, a
refusal into the driven port's error, and the end of a run into the discard message. It decides
nothing: it never groups units, and it copies field for field. It does not read or write the byte
form (`packets.wire`): the adapters do.

A packet result that says the packet was well formed but a value in it was rejected
(`FailedPacketResult`) becomes the result of the unit's own kind with its `error` set.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from capex_engine.base.distribution import Distribution, kinds_of
from capex_engine.base.values import Duration, Money, Rate
from capex_engine.forecast.application.ports.driven.work_computing import WorkComputingError
from capex_engine.forecast.domain.work_units import (
    Stage0Result,
    Stage0Unit,
    Stage1Result,
    Stage1Unit,
    Stage2Result,
    Stage2Unit,
    WorkAsset,
    WorkAssetFactors,
    WorkGridDescription,
    WorkInflationPoint,
    WorkMoneyGrid,
    WorkPeriodTable,
    WorkResult,
    WorkSettings,
    WorkUnit,
)
from capex_engine.packets import dto


def to_packet(run: str, unit: WorkUnit[object]) -> dto.Packet:
    """The one packet that `unit` becomes, for the run `run`."""
    match unit:
        case Stage0Unit():
            return dto.Stage0Packet(
                run_id=run,
                settings=_settings(unit.settings),
                assets=tuple(_asset(a) for a in unit.assets),
                inflation=dto.InflationDto(
                    economy=_distribution(unit.inflation.economy),
                    categories=tuple(
                        dto.CategoryOffsetDto(c.category, _distribution(c.offset))
                        for c in unit.inflation.categories
                    ),
                ),
            )
        case Stage1Unit():
            return dto.Stage1Packet(
                run_id=run,
                settings=_settings(unit.settings),
                assets=tuple(_asset(a) for a in unit.assets),
                factors=tuple(_factors(f) for f in unit.factors),
                money=_money_grid(unit.money),
                point=_point(unit.point),
            )
        case Stage2Unit():
            return dto.Stage2Packet(
                run_id=run,
                settings=_settings(unit.settings),
                money=_money_grid(unit.money),
                replacements=unit.replacements,
                period=unit.period,
                view=unit.view.value,
                parts=tuple(
                    dto.Stage1PartDto(p.key, p.point, p.weight, p.asset_ids) for p in unit.parts
                ),
            )
    raise TypeError(f"{type(unit).__name__} is not a work unit")


def to_discard_packet(run: str) -> dto.DiscardPacket:
    """The discard message that ends `run`."""
    return dto.DiscardPacket(run)


def to_result(unit: WorkUnit[object], answer: dto.PacketResult | dto.Refusal) -> WorkResult:
    """The result of `unit` that the packet result `answer` stands for.

    Raises `WorkComputingError` for a refusal, and for an answer of another kind than the unit's.
    """
    _refused(answer)
    match unit:
        case Stage0Unit():
            if isinstance(answer, dto.FailedPacketResult):
                return Stage0Result(error=answer.error)
            if isinstance(answer, dto.Stage0PacketResult):
                return Stage0Result(_grids(answer.grids), answer.error)
        case Stage1Unit():
            if isinstance(answer, dto.FailedPacketResult):
                return Stage1Result(error=answer.error)
            if isinstance(answer, dto.Stage1PacketResult):
                return Stage1Result(answer.key, answer.error)
        case Stage2Unit():
            if isinstance(answer, dto.FailedPacketResult):
                return Stage2Result(error=answer.error)
            if isinstance(answer, dto.Stage2PacketResult):
                return Stage2Result(_period(answer.period), answer.error)
    raise WorkComputingError(f"a {type(unit).__name__} was answered with a {type(answer).__name__}")


def check_discarded(answer: dto.PacketResult | dto.Refusal) -> None:
    """Return if `answer` says the run was discarded.

    Raises `WorkComputingError` for a refusal, a failed result, an answer of another kind, and a
    discard that reports an error.
    """
    _refused(answer)
    if isinstance(answer, dto.DiscardPacketResult):
        if answer.error is not None:
            raise WorkComputingError(f"the run could not be discarded: {answer.error}")
        return
    if isinstance(answer, dto.FailedPacketResult):
        raise WorkComputingError(f"the discard message was rejected: {answer.error}")
    raise WorkComputingError(f"the discard message was answered with a {type(answer).__name__}")


def to_results(
    units: Sequence[WorkUnit[object]], answers: Sequence[dto.PacketResult | dto.Refusal]
) -> tuple[WorkResult, ...]:
    """The result of each unit, from its answer, in the same order."""
    if len(units) != len(answers):
        raise WorkComputingError(f"{len(units)} units were sent and {len(answers)} came back")
    return tuple(to_result(u, a) for u, a in zip(units, answers, strict=True))


def _refused(answer: dto.PacketResult | dto.Refusal) -> None:
    if isinstance(answer, dto.Refusal):
        raise WorkComputingError(
            f"the worker refused the packet (it reads version {answer.version}): {answer.reason}"
        )


# ---- Work units to packets ----


def _money(m: Money) -> dto.MoneyDto:
    return dto.MoneyDto(*m.to_plain())


def _distribution(
    d: Distribution[Duration] | Distribution[Money] | Distribution[Rate],
) -> dto.DistributionDto:
    kinds = kinds_of(d)
    params: list[dto.ParamDto] = []
    for name, value in d.params().items():
        plain: float | str | dto.MoneyDto
        if isinstance(value, Duration):
            plain = value.to_plain()
        elif isinstance(value, Money):
            plain = _money(value)
        elif isinstance(value, Rate):
            plain = value.to_plain()
        else:
            plain = float(value)
        params.append(dto.ParamDto(name, kinds[name].value, plain))
    return dto.DistributionDto(d.family, tuple(params))


def _settings(s: WorkSettings) -> dto.SettingsDto:
    return dto.SettingsDto(
        start=s.start.isoformat(),
        horizon_days=s.horizon.to_plain(),
        currency=s.currency.code,
        report_period=s.report_period.value,
        views=tuple(sorted(v.value for v in s.views)),
        time_step=s.time_step.value,
        money_step=None if s.money_step is None else _money(s.money_step),
        tail_tolerance=s.tail_tolerance,
        inflation_points=s.inflation_points.__index__(),
        tail_trim=s.tail_trim,
        dated_money_points=s.dated_money_points.__index__(),
        dated_bin_days=s.dated_bin_days,
    )


def _asset(a: WorkAsset) -> dto.AssetDto:
    return dto.AssetDto(
        a.id,
        _distribution(a.lifetime),
        _distribution(a.cost),
        a.cost_as_of.isoformat(),
        _distribution(a.current_age),
        a.quantity.__index__(),
        a.category,
    )


def _money_grid(g: WorkMoneyGrid) -> dto.MoneyGridDto:
    return dto.MoneyGridDto(g.step, g.size)


def _point(p: WorkInflationPoint) -> dto.InflationPointDto:
    return dto.InflationPointDto(
        p.weight, p.economy, tuple(dto.OffsetDto(c, o) for c, o in p.offsets)
    )


def _factors(f: WorkAssetFactors) -> dto.AssetFactorsDto:
    return dto.AssetFactorsDto(f.smallest, f.largest, f.largest_from_start)


# ---- Packet results to work unit results ----


def _money_back(m: dto.MoneyDto) -> Money:
    return Money.from_plain(m.minor, m.currency)


def _grids(g: dto.GridDescriptionDto | None) -> WorkGridDescription | None:
    if g is None:
        return None
    return WorkGridDescription(
        money=WorkMoneyGrid(g.money.step, g.money.size),
        points=tuple(
            WorkInflationPoint(
                p.weight, p.economy, tuple((o.category, o.offset) for o in p.offsets)
            )
            for p in g.points
        ),
        factors=tuple(
            WorkAssetFactors(f.smallest, f.largest, f.largest_from_start) for f in g.factors
        ),
        replacements=g.replacements,
        periods=g.periods,
    )


def _period(t: dto.PeriodTableDto | None) -> WorkPeriodTable | None:
    if t is None:
        return None
    return WorkPeriodTable(
        start=date.fromisoformat(t.start),
        end=date.fromisoformat(t.end),
        table=tuple((q.probability, _money_back(q.amount)) for q in t.table),
        expected=_money_back(t.expected),
        drivers=tuple((d.asset_id, _money_back(d.amount)) for d in t.drivers),
    )
