"""The request adapter: the engine's inbound adapter for forecasting.

It turns a `ForecastRequest` into the forecast inputs, calls the driver port for forecasting and
turns the forecast into a `ForecastResponse`. It copies and decides nothing: no defaults (a field
that is not given is left out, so the service fills it in), no unit conversion beyond the plain
forms in `capex_engine.api.dto`, no business rule. Each value is checked by its own type as it
is built, and what a type rejects is raised as `InvalidRequestError` naming the field.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from capex_engine.api.dto import (
    CategoryInflationDto,
    DistributionDto,
    DriverDto,
    EventEntry,
    ForecastFailedError,
    ForecastRequest,
    ForecastResponse,
    InflationEntry,
    InvalidRequestError,
    NamedValueDto,
    PeriodDto,
    SettingsEntry,
    TablePointDto,
    ValueDto,
)
from capex_engine.base.distribution import Distribution, Param
from capex_engine.base.kinds import Kind
from capex_engine.base.lookup import build_distribution, family_names
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.forecast.application.inputs import EventDraft, InflationDraft, PortfolioDraft
from capex_engine.forecast.application.ports.driver.forecasting import (
    ForecastFailedError as PortForecastFailedError,
)
from capex_engine.forecast.application.ports.driver.forecasting import (
    Forecasting,
    InputsRejectedError,
)
from capex_engine.forecast.domain.enums import Period, Renewal, Step, View
from capex_engine.forecast.domain.forecast import PeriodDistribution, ReserveForecast
from capex_engine.forecast.domain.settings import ForecastSettings

_SETTINGS_FIELD_OF_MESSAGE = {
    "horizon": "horizon_days",
    "views": "views",
    "money_step": "money_step",
    "tail_tolerance": "tail_tolerance",
    "inflation_points": "inflation_points",
    "tail_trim": "tail_trim",
    "dated_money_points": "dated_money_points",
    "dated_bin_days": "dated_bin_days",
}
"""The first word of what `ForecastSettings` says when it rejects a field, and that field."""


class RequestAdapter:
    """Forecasts a `ForecastRequest` through the driver port for forecasting."""

    def __init__(self, forecasting: Forecasting) -> None:
        self._forecasting = forecasting

    def forecast(self, request: ForecastRequest) -> ForecastResponse:
        """The forecast of `request`.

        Raises `InvalidRequestError` naming the field that its type rejects, or `request` when
        the forecast service rejects the inputs as a whole or a field is not of the type its
        dataclass declares, and `ForecastFailedError` if the
        forecast could not be computed.
        """
        try:
            draft = _draft(request)
            settings = _settings(request.settings)
        except (AttributeError, TypeError) as error:
            # a field that is not of the type its dataclass declares, such as `None` for a
            # distribution or a number where a tuple belongs
            raise InvalidRequestError(
                "request", f"the request is not made of the request dataclasses: {error}"
            ) from error
        try:
            forecast = self._forecasting.forecast(draft, settings)
        except InputsRejectedError as error:
            raise InvalidRequestError("request", str(error)) from error
        except PortForecastFailedError as error:
            raise ForecastFailedError(str(error)) from error
        return _response(forecast)


# ---- the request into the forecast inputs ----


def _building[R](field: str, build: Callable[[], R]) -> R:
    """What `build` builds; a value that its own type rejects raises `InvalidRequestError`."""
    try:
        return build()
    except (ValueError, TypeError, OverflowError, ArithmeticError) as error:
        raise InvalidRequestError(field, str(error)) from error


def _draft(request: ForecastRequest) -> PortfolioDraft:
    _is("request", request, ForecastRequest)
    events = tuple(
        _event(f"events[{i}]", _is(f"events[{i}]", entry, EventEntry))
        for i, entry in enumerate(_items("events", request.events))
    )
    inflation = request.inflation
    if inflation is not None:
        _is("inflation", inflation, InflationEntry)
    return PortfolioDraft(
        events=events,
        **({} if inflation is None else {"inflation": _inflation("inflation", inflation)}),
    )


def _event(path: str, entry: EventEntry) -> EventDraft:
    given: dict[str, Any] = {}
    if entry.current_age is not None:
        given["current_age"] = _distribution(
            f"{path}.current_age", entry.current_age, Kind.DURATION
        )
    if entry.quantity is not None:
        given["quantity"] = entry.quantity
    if entry.renewal is not None:
        renewal = entry.renewal
        given["renewal"] = _building(f"{path}.renewal", lambda: Renewal(renewal))
    lifetime: Distribution[Duration] = _distribution(
        f"{path}.lifetime", entry.lifetime, Kind.DURATION
    )
    cost: Distribution[Money] = _distribution(f"{path}.cost", entry.cost, Kind.MONEY)
    if entry.quantity is not None and (
        isinstance(entry.quantity, bool) or not isinstance(entry.quantity, int)
    ):
        raise InvalidRequestError(f"{path}.quantity", "must be a whole number")
    for name in ("id", "name"):
        _text(f"{path}.{name}", getattr(entry, name))
    if entry.category is not None:
        _text(f"{path}.category", entry.category)
    # `EventDraft` rejects one thing, a quantity below 1.
    return _building(
        f"{path}.quantity",
        lambda: EventDraft(
            id=entry.id,
            name=entry.name,
            lifetime=lifetime,
            cost=cost,
            cost_as_of=_date(f"{path}.cost_as_of", entry.cost_as_of),
            category=entry.category,
            **given,
        ),
    )


def _inflation(path: str, entry: InflationEntry) -> InflationDraft:
    economy: Distribution[Rate] | None = (
        None
        if entry.economy is None
        else _distribution(f"{path}.economy", entry.economy, Kind.RATE)
    )
    categories: dict[str, Distribution[Rate] | None] = {}
    for i, item in enumerate(_items(f"{path}.categories", entry.categories)):
        at = f"{path}.categories[{i}]"
        _is(at, item, CategoryInflationDto)
        _text(f"{at}.category", item.category)
        if item.category in categories:
            raise InvalidRequestError(f"{at}.category", f"{item.category!r} is given twice")
        categories[item.category] = _offset(at, item)
    return InflationDraft(economy=economy, categories=categories)


def _offset(path: str, item: CategoryInflationDto) -> Distribution[Rate] | None:
    if item.offset is None:
        return None
    return _distribution(f"{path}.offset", item.offset, Kind.RATE)


def _settings(entry: SettingsEntry) -> ForecastSettings:
    path = "settings"
    _is(path, entry, SettingsEntry)
    currency = _building(f"{path}.currency", lambda: Currency(entry.currency))
    given: dict[str, Any] = {}
    if entry.report_period is not None:
        period = entry.report_period
        given["report_period"] = _building(f"{path}.report_period", lambda: Period(period))
    if entry.views is not None:
        given["views"] = frozenset(
            _view(f"{path}.views[{i}]", view)
            for i, view in enumerate(_items(f"{path}.views", entry.views))
        )
    if entry.time_step is not None:
        time_step = entry.time_step
        given["time_step"] = _building(f"{path}.time_step", lambda: Step(time_step))
    if entry.money_step is not None:
        step = entry.money_step
        given["money_step"] = _building(
            f"{path}.money_step", lambda: Money.from_plain(step, currency.code)
        )
    for name in ("tail_tolerance", "tail_trim", "dated_bin_days"):
        value = getattr(entry, name)
        if value is not None:
            given[name] = _number(f"{path}.{name}", value)
    for name in ("inflation_points", "dated_money_points"):
        points = getattr(entry, name)
        if points is not None:
            if isinstance(points, bool) or not isinstance(points, int):
                raise InvalidRequestError(f"{path}.{name}", "must be a whole number")
            given[name] = points
    horizon = _building(f"{path}.horizon_days", lambda: Duration.from_plain(entry.horizon_days))
    try:
        return ForecastSettings(
            start=_date(f"{path}.start", entry.start),
            horizon=horizon,
            currency=currency,
            **given,
        )
    except (ValueError, TypeError) as error:
        # `ForecastSettings` begins what it says with the name of the field it rejects.
        first = str(error).split(maxsplit=1)[0] if str(error) else ""
        field = _SETTINGS_FIELD_OF_MESSAGE.get(first)
        raise InvalidRequestError(f"{path}.{field}" if field else path, str(error)) from error


def _view(field: str, value: str) -> View:
    return _building(field, lambda: View(value))


def _date(field: str, value: object) -> date:
    if not isinstance(value, date) or isinstance(value, datetime):
        raise InvalidRequestError(field, f"must be a date, got {type(value).__name__}")
    return value


def _number(field: str, value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise InvalidRequestError(field, f"must be a number, got {type(value).__name__}")
    return _building(field, lambda: float(value))


_SAMPLE: dict[Kind, Duration | Money | Rate] = {
    Kind.DURATION: Duration(Decimal(1)),
    Kind.MONEY: Money(Decimal(1), Currency("USD")),
    Kind.RATE: Rate("0.01"),
}
"""A value of each kind, to ask a definition whether it is a distribution of that kind."""


def _distribution[T](path: str, entry: DistributionDto, kind: Kind) -> Distribution[T]:
    """The distribution that `entry` writes, whose values are numbers or of `kind`."""
    _is(path, entry, DistributionDto)
    _text(f"{path}.family", entry.family)
    if entry.family not in family_names():
        known = ", ".join(family_names())
        raise InvalidRequestError(
            f"{path}.family", f"unknown family {entry.family!r}; known: {known}"
        )
    values: dict[str, Param] = {}
    for i, item in enumerate(_items(f"{path}.values", entry.values)):
        at = f"{path}.values[{i}]"
        _is(at, item, NamedValueDto)
        _text(f"{at}.name", item.name)
        if item.name in values:
            raise InvalidRequestError(f"{at}.name", f"{item.name!r} is given twice")
        values[item.name] = _value(f"{at}.value", item.value)
    built: Distribution[T] = _building(
        f"{path}.values", lambda: build_distribution(entry.family, values)
    )
    try:
        built.cdf(_SAMPLE[kind])  # type: ignore[arg-type]
    except TypeError as error:  # the definition says it is not a distribution of this kind
        raise InvalidRequestError(
            f"{path}.values", f"this field takes a {kind.value} distribution: {error}"
        ) from error
    except ValueError:
        pass  # of this kind, but not defined at the sample (money in another currency)
    return built


_USED_BY_KIND: dict[str, tuple[str, ...]] = {
    Kind.NUMBER.value: ("number",),
    Kind.RATE.value: ("number",),
    Kind.DURATION.value: ("text",),
    Kind.MONEY.value: ("text", "currency"),
}


def _value(path: str, value: ValueDto) -> Param:
    """The value that `value` writes; it checks that exactly the fields of its kind are given."""
    _is(path, value, ValueDto)
    _text(f"{path}.kind", value.kind)
    used = _USED_BY_KIND.get(value.kind)
    if used is None:
        known = ", ".join(_USED_BY_KIND)
        raise InvalidRequestError(f"{path}.kind", f"unknown kind {value.kind!r}; known: {known}")
    for name in ("number", "text", "currency"):
        given = getattr(value, name) is not None
        if name in used and not given:
            raise InvalidRequestError(f"{path}.{name}", f"is needed for a {value.kind}")
        if name not in used and given:
            raise InvalidRequestError(f"{path}.{name}", f"is not used by a {value.kind}")
    if value.kind == Kind.DURATION.value:
        return _building(
            f"{path}.text", lambda: Duration.from_plain(_text(f"{path}.text", value.text))
        )
    if value.kind == Kind.MONEY.value:
        code = _text(f"{path}.currency", value.currency)
        _building(f"{path}.currency", lambda: Currency(code))
        return _building(
            f"{path}.text", lambda: Money.from_plain(_text(f"{path}.text", value.text), code)
        )
    number = _number(f"{path}.number", value.number)
    if value.kind == Kind.RATE.value:
        return _building(f"{path}.number", lambda: Rate.from_plain(number))
    return number


def _is[T](path: str, value: object, kind: type[T]) -> T:
    """`value`, if it is a `kind`; otherwise `InvalidRequestError` naming the field."""
    if not isinstance(value, kind):
        raise InvalidRequestError(path, f"must be a {kind.__name__}, got {type(value).__name__}")
    return value


def _items(path: str, value: object) -> tuple[Any, ...] | list[Any]:
    """`value`, if it is a tuple (or list); otherwise `InvalidRequestError` naming the field."""
    if not isinstance(value, tuple | list):
        raise InvalidRequestError(path, f"must be a tuple, got {type(value).__name__}")
    return value


def _text(path: str, value: object) -> str:
    if not isinstance(value, str):
        raise InvalidRequestError(path, f"must be text, got {type(value).__name__}")
    return value


# ---- the forecast into the response ----


def _response(forecast: ReserveForecast) -> ForecastResponse:
    return ForecastResponse(
        per_period=tuple(_period(p) for p in forecast.per_period),
        cumulative=tuple(_period(p) for p in forecast.cumulative),
    )


def _period(period: PeriodDistribution) -> PeriodDto:
    currency = period.expected.currency.code
    return PeriodDto(
        start=period.start,
        end=period.end,
        currency=currency,
        table=tuple(TablePointDto(p, _minor(amount)) for p, amount in period.table),
        expected=_minor(period.expected),
        drivers=tuple(DriverDto(event, _minor(amount)) for event, amount in period.drivers.items()),
    )


def _minor(amount: Money) -> str:
    """The amount in the smallest unit of its currency, as text."""
    return amount.to_plain()[0]
