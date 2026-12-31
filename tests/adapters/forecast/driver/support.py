"""Helpers for the driver adapter tests: domain values written as the request dataclasses, and
the forecast written as a response, each by plain code of its own (not the adapters' code)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from typing import Any

from capex_engine.api import dto
from capex_engine.base.distribution import Distribution, Param
from capex_engine.base.values import Duration, Money, Rate
from capex_engine.forecast.application.inputs import EventDraft, PortfolioDraft
from capex_engine.forecast.domain.forecast import PeriodDistribution, ReserveForecast
from capex_engine.forecast.domain.settings import ForecastSettings


def value(v: Param) -> dto.ValueDto:
    if isinstance(v, Duration):
        return dto.ValueDto("duration", text=str(v.days))
    if isinstance(v, Money):
        minor, code = v.to_plain()
        return dto.ValueDto("money", text=minor, currency=code)
    if isinstance(v, Rate):
        return dto.ValueDto("rate", number=float(v))
    return dto.ValueDto("number", number=float(v))


def distribution(
    d: Distribution[Duration] | Distribution[Money] | Distribution[Rate],
) -> dto.DistributionDto:
    return dto.DistributionDto(
        d.family, tuple(dto.NamedValueDto(n, value(v)) for n, v in d.params().items())
    )


def entry(e: EventDraft) -> dto.EventEntry:
    return dto.EventEntry(
        id=e.id,
        name=e.name,
        lifetime=distribution(e.lifetime),
        cost=distribution(e.cost),
        cost_as_of=e.cost_as_of,
        current_age=None if e.current_age is None else distribution(e.current_age),
        quantity=e.quantity,
        renewal=None if e.renewal is None else e.renewal.value,
        category=e.category,
    )


def settings_entry(s: ForecastSettings) -> dto.SettingsEntry:
    """Every field of `s` given."""
    return dto.SettingsEntry(
        start=s.start,
        horizon_days=str(s.horizon.days),
        currency=s.currency.code,
        report_period=s.report_period.value,
        views=tuple(sorted(v.value for v in s.views)),
        time_step=s.time_step.value,
        money_step=None if s.money_step is None else s.money_step.to_plain()[0],
        tail_tolerance=s.tail_tolerance,
        inflation_points=s.inflation_points,
        tail_trim=s.tail_trim,
        dated_money_points=s.dated_money_points,
        dated_bin_days=s.dated_bin_days,
    )


def request(draft: PortfolioDraft, settings: ForecastSettings) -> dto.ForecastRequest:
    """The request that means `draft` and `settings`, with only what the draft gives."""
    inflation = draft.inflation
    return dto.ForecastRequest(
        events=tuple(entry(e) for e in draft.events),
        settings=settings_entry(settings),
        inflation=dto.InflationEntry(
            economy=None if inflation.economy is None else distribution(inflation.economy),
            categories=tuple(
                dto.CategoryInflationDto(c, None if o is None else distribution(o))
                for c, o in inflation.categories.items()
            ),
        ),
    )


def period(p: PeriodDistribution) -> dto.PeriodDto:
    return dto.PeriodDto(
        start=p.start,
        end=p.end,
        currency=p.expected.currency.code,
        table=tuple(dto.TablePointDto(prob, m.to_plain()[0]) for prob, m in p.table),
        expected=p.expected.to_plain()[0],
        drivers=tuple(dto.DriverDto(k, m.to_plain()[0]) for k, m in p.drivers.items()),
    )


def response(f: ReserveForecast) -> dto.ForecastResponse:
    return dto.ForecastResponse(
        per_period=tuple(period(p) for p in f.per_period),
        cumulative=tuple(period(p) for p in f.cumulative),
    )


def with_event(r: dto.ForecastRequest, **changes: Any) -> dto.ForecastRequest:
    """`r` with its first event changed."""
    first, *rest = r.events
    return replace(r, events=(replace(first, **changes), *rest))


DATE = date(2030, 1, 1)
