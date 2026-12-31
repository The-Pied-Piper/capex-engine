from __future__ import annotations

import dataclasses
from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pytest

from capex_engine.adapters.forecast.driver.preset_adapter import PresetAdapter
from capex_engine.adapters.forecast.driver.request_adapter import RequestAdapter
from capex_engine.api import dto
from capex_engine.base.families.dirac import Dirac
from capex_engine.base.families.weibull import Weibull
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.composition.forecast_factory import build_preset_catalog
from capex_engine.forecast.application.inputs import (
    EventDraft,
    InflationDraft,
    PortfolioDraft,
)
from capex_engine.forecast.application.ports.driver.forecasting import (
    ForecastFailedError as PortForecastFailedError,
)
from capex_engine.forecast.application.ports.driver.forecasting import (
    Forecasting,
    InputsRejectedError,
)
from capex_engine.forecast.domain.enums import Period, Step, View
from capex_engine.forecast.domain.forecast import ReserveForecast
from capex_engine.forecast.domain.settings import ForecastSettings
from tests.adapters.forecast.driver import support
from tests.forecast_support import in_process_forecaster
from tests.packs.test_rental_examples import SETTINGS as RENTAL_SETTINGS
from tests.packs.test_rental_examples import landlord, owner_occupied

USD = Currency("USD")
YEARS = Duration.from_years


def settings(**changes: Any) -> ForecastSettings:
    return ForecastSettings(start=date(2030, 1, 1), horizon=YEARS(6), currency=USD, **changes)


def small_draft(**changes: Any) -> PortfolioDraft:
    return PortfolioDraft(
        events=(
            EventDraft(
                id="roof",
                name="Roof",
                lifetime=Weibull(3.0, YEARS(8)),
                cost=Dirac(Money(Decimal("10000.50"), USD)),
                cost_as_of=date(2030, 1, 1),
                current_age=Dirac(YEARS(2)),
                quantity=2,
                category="roofing",
                **changes,
            ),
            EventDraft(
                id="van",
                name="Van",
                lifetime=Weibull(2.0, YEARS(5), YEARS(1)),
                cost=Dirac(Money(Decimal(30000), USD)),
                cost_as_of=date(2030, 1, 1),
            ),
        ),
        inflation=InflationDraft(
            economy=Dirac(Rate("0.025")), categories={"roofing": Dirac(Rate("0.01"))}
        ),
    )


# ---- the same numbers as the driver port ----


class Cases:
    """The golden cases: the two rental examples of the walk-through, and a small portfolio."""

    @staticmethod
    def all() -> list[tuple[str, PortfolioDraft, ForecastSettings]]:
        return [
            ("landlord", landlord(), RENTAL_SETTINGS),
            ("owner_occupied", owner_occupied(), RENTAL_SETTINGS),
            ("small", small_draft(), settings(report_period=Period.QUARTER)),
        ]


@pytest.mark.parametrize(
    ("name", "draft", "forecast_settings"), Cases.all(), ids=[c[0] for c in Cases.all()]
)
def test_a_request_gives_the_same_numbers_as_the_driver_port(
    name: str, draft: PortfolioDraft, forecast_settings: ForecastSettings
) -> None:
    port = in_process_forecaster()
    expected = support.response(port.forecast(draft, forecast_settings))
    actual = RequestAdapter(port).forecast(support.request(draft, forecast_settings))
    assert actual == expected
    assert actual.per_period and actual.cumulative


class RecordingPort:
    """A driver port that records what it was called with."""

    def __init__(self, result: ReserveForecast | None = None, raises: Exception | None = None):
        self.calls: list[tuple[PortfolioDraft, ForecastSettings]] = []
        self._raises = raises
        self._result = result

    def forecast(self, draft: PortfolioDraft, settings: ForecastSettings) -> ReserveForecast:
        self.calls.append((draft, settings))
        if self._raises is not None:
            raise self._raises
        assert self._result is not None
        return self._result


def test_the_adapter_builds_the_inputs_field_for_field() -> None:
    draft, wanted = small_draft(), settings(time_step=Step.WEEK, views=frozenset({View.CUMULATIVE}))
    port = RecordingPort(in_process_forecaster().forecast(draft, wanted))
    RequestAdapter(port).forecast(support.request(draft, wanted))
    [(built, built_settings)] = port.calls
    assert built == draft
    assert built_settings == wanted


def test_a_field_that_is_not_given_is_left_to_the_service_and_the_settings_default() -> None:
    port = RecordingPort(in_process_forecaster().forecast(small_draft(), settings()))
    minimal = dto.ForecastRequest(
        events=(
            dto.EventEntry(
                id="e",
                name="E",
                lifetime=support.distribution(Weibull(3.0, YEARS(8))),
                cost=support.distribution(Dirac(Money(Decimal(100), USD))),
                cost_as_of=date(2030, 1, 1),
            ),
        ),
        settings=dto.SettingsEntry(date(2030, 1, 1), str(YEARS(6).days), "USD"),
    )
    RequestAdapter(port).forecast(minimal)
    [(draft, built)] = port.calls
    [event] = draft.events
    assert (event.current_age, event.quantity, event.renewal, event.category) == (
        None,
        None,
        None,
        None,
    )
    assert event.origin is None
    assert draft.inflation == InflationDraft()
    assert built == settings()  # the settings' own defaults


def test_money_in_the_smallest_unit_and_a_money_step() -> None:
    port = RecordingPort(in_process_forecaster().forecast(small_draft(), settings()))
    request = support.request(small_draft(), settings(money_step=Money(Decimal("25.5"), USD)))
    RequestAdapter(port).forecast(request)
    assert port.calls[0][1].money_step == Money(Decimal("25.5"), USD)
    assert Decimal(request.settings.money_step or "") == 2550
    assert Decimal(support.value(Money(Decimal("10000.50"), USD)).text or "") == 1000050


# ---- every field of the response is plain ----

PLAIN = (str, int, float, bool, date, type(None))


def walk(value: object, path: str = "response") -> list[tuple[str, object]]:
    found: list[tuple[str, object]] = []
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        for field in dataclasses.fields(value):
            found += walk(getattr(value, field.name), f"{path}.{field.name}")
    elif isinstance(value, tuple):
        for i, item in enumerate(value):
            found += walk(item, f"{path}[{i}]")
    else:
        found.append((path, value))
    return found


def test_every_field_of_the_response_is_plain() -> None:
    port = in_process_forecaster()
    actual = RequestAdapter(port).forecast(support.request(small_draft(), settings()))
    leaves = walk(actual)
    assert len(leaves) > 100
    for path, leaf in leaves:
        assert type(leaf) in PLAIN, f"{path} is {type(leaf).__name__}"
        assert not isinstance(leaf, datetime), path
    assert isinstance(actual.per_period[0].table[0].amount, str)
    assert actual.per_period[0].currency == "USD"
    assert {d.event_id for d in actual.cumulative[-1].drivers} == {"roof", "van"}


def test_every_request_and_response_dataclass_is_frozen() -> None:
    for cls in vars(dto).values():
        if isinstance(cls, type) and dataclasses.is_dataclass(cls):
            assert cls.__dataclass_params__.frozen, cls.__name__  # type: ignore[attr-defined]


# ---- invalid fields name themselves ----

REQUEST = support.request(small_draft(), settings())
GOOD_WEIBULL = support.distribution(Weibull(3.0, YEARS(8)))


def named(distribution: dto.DistributionDto, **changes: object) -> dto.DistributionDto:
    return replace(distribution, **changes)  # type: ignore[arg-type]


def with_value(
    distribution: dto.DistributionDto, index: int, **changes: object
) -> dto.DistributionDto:
    values = list(distribution.values)
    values[index] = replace(values[index], value=replace(values[index].value, **changes))  # type: ignore[arg-type]
    return named(distribution, values=tuple(values))


def event(**changes: object) -> Callable[[dto.ForecastRequest], dto.ForecastRequest]:
    return lambda r: support.with_event(r, **changes)


def event_at(index: int, **changes: object) -> Callable[[dto.ForecastRequest], dto.ForecastRequest]:
    def change(r: dto.ForecastRequest) -> dto.ForecastRequest:
        events = list(r.events)
        events[index] = replace(events[index], **changes)  # type: ignore[arg-type]
        return replace(r, events=tuple(events))

    return change


def setting(**changes: object) -> Callable[[dto.ForecastRequest], dto.ForecastRequest]:
    return lambda r: replace(r, settings=replace(r.settings, **changes))  # type: ignore[arg-type]


INVALID: list[tuple[str, Callable[[dto.ForecastRequest], dto.ForecastRequest], str]] = [
    ("quantity", event(quantity=0), "events[0].quantity"),
    ("quantity-bool", event(quantity=True), "events[0].quantity"),
    ("quantity-text", event(quantity="2"), "events[0].quantity"),
    ("renewal", event(renewal="overhaul"), "events[0].renewal"),
    ("cost-as-of", event(cost_as_of="2030-01-01"), "events[0].cost_as_of"),
    ("family", event(lifetime=named(GOOD_WEIBULL, family="gamma")), "events[0].lifetime.family"),
    (
        "missing-value",
        event(lifetime=named(GOOD_WEIBULL, values=GOOD_WEIBULL.values[:1])),
        "events[0].lifetime.values",
    ),
    (
        "extra-value",
        event(
            lifetime=named(
                GOOD_WEIBULL,
                values=(
                    *GOOD_WEIBULL.values,
                    dto.NamedValueDto("bogus", dto.ValueDto("number", 1.0)),
                ),
            )
        ),
        "events[0].lifetime.values",
    ),
    (
        "repeated-value",
        event(lifetime=named(GOOD_WEIBULL, values=(*GOOD_WEIBULL.values, GOOD_WEIBULL.values[0]))),
        "events[0].lifetime.values[3].name",
    ),
    (
        "negative-shape",
        event(lifetime=with_value(GOOD_WEIBULL, 0, number=-1.0)),
        "events[0].lifetime.values",
    ),
    (
        "huge-shape",
        event(lifetime=with_value(GOOD_WEIBULL, 0, number=1e999)),
        "events[0].lifetime.values",
    ),
    (
        "shape-as-text",
        event(lifetime=with_value(GOOD_WEIBULL, 0, number=None, text="3")),
        "events[0].lifetime.values[0].value.number",
    ),
    (
        "shape-bool",
        event(lifetime=with_value(GOOD_WEIBULL, 0, number=True)),
        "events[0].lifetime.values[0].value.number",
    ),
    (
        "scale-not-a-number",
        event(lifetime=with_value(GOOD_WEIBULL, 1, text="eight")),
        "events[0].lifetime.values[1].value.text",
    ),
    (
        "scale-with-a-currency",
        event(lifetime=with_value(GOOD_WEIBULL, 1, currency="USD")),
        "events[0].lifetime.values[1].value.currency",
    ),
    (
        "kind",
        event(lifetime=with_value(GOOD_WEIBULL, 1, kind="years")),
        "events[0].lifetime.values[1].value.kind",
    ),
    (
        "scale-of-the-wrong-kind",
        event(lifetime=with_value(GOOD_WEIBULL, 1, kind="number", number=3.0, text=None)),
        "events[0].lifetime.values",
    ),
    (
        "currency",
        event(
            cost=with_value(support.distribution(Dirac(Money(Decimal(5), USD))), 0, currency="XXX")
        ),
        "events[0].cost.values[0].value.currency",
    ),
    (
        "lifetime-in-money",
        event(lifetime=support.distribution(Dirac(Money(Decimal(5), USD)))),
        "events[0].lifetime.values",
    ),
    (
        "cost-in-time",
        event(cost=GOOD_WEIBULL),
        "events[0].cost.values",
    ),
    ("id-not-text", event(id=5), "events[0].id"),
    ("category-not-text", event(category=5), "events[0].category"),
    (
        "inflation-category-not-text",
        lambda r: replace(
            r,
            inflation=dto.InflationEntry(categories=(dto.CategoryInflationDto(5),)),  # type: ignore[arg-type]
        ),
        "inflation.categories[0].category",
    ),
    ("cost-as-of-datetime", event(cost_as_of=datetime(2030, 1, 1)), "events[0].cost_as_of"),
    ("start-datetime", setting(start=datetime(2030, 1, 1)), "settings.start"),
    (
        "second-event",
        event_at(1, lifetime=named(GOOD_WEIBULL, family="gamma")),
        "events[1].lifetime.family",
    ),
    (
        "current-age",
        event(current_age=named(GOOD_WEIBULL, family="x")),
        "events[0].current_age.family",
    ),
    ("start", setting(start="2030-01-01"), "settings.start"),
    ("horizon-text", setting(horizon_days="soon"), "settings.horizon_days"),
    ("horizon-zero", setting(horizon_days="0"), "settings.horizon_days"),
    (
        "horizon-past-last-date",
        setting(start=date(9999, 6, 1), horizon_days="4380"),
        "settings.horizon_days",
    ),
    ("currency", setting(currency="XXX"), "settings.currency"),
    ("report-period", setting(report_period="decade"), "settings.report_period"),
    ("views-unknown", setting(views=("total",)), "settings.views[0]"),
    ("views-empty", setting(views=()), "settings.views"),
    ("time-step", setting(time_step="hour"), "settings.time_step"),
    ("money-step", setting(money_step="a lot"), "settings.money_step"),
    ("money-step-zero", setting(money_step="0"), "settings.money_step"),
    ("tail-tolerance", setting(tail_tolerance=2.0), "settings.tail_tolerance"),
    ("tail-tolerance-text", setting(tail_tolerance="0.1"), "settings.tail_tolerance"),
    ("tail-trim", setting(tail_trim=0.5), "settings.tail_trim"),
    ("dated-money-points", setting(dated_money_points=1), "settings.dated_money_points"),
    ("dated-money-points-float", setting(dated_money_points=2.5), "settings.dated_money_points"),
    ("dated-bin-days", setting(dated_bin_days=-1.0), "settings.dated_bin_days"),
    ("dated-bin-days-text", setting(dated_bin_days="91"), "settings.dated_bin_days"),
    ("inflation-points", setting(inflation_points=0), "settings.inflation_points"),
    ("inflation-points-float", setting(inflation_points=2.5), "settings.inflation_points"),
    (
        "economy",
        lambda r: replace(r, inflation=dto.InflationEntry(economy=named(GOOD_WEIBULL, family="x"))),
        "inflation.economy.family",
    ),
    (
        "category-twice",
        lambda r: replace(
            r,
            inflation=dto.InflationEntry(
                categories=(dto.CategoryInflationDto("a"), dto.CategoryInflationDto("a"))
            ),
        ),
        "inflation.categories[1].category",
    ),
]


@pytest.mark.parametrize(
    ("change", "field"),
    [(c, f) for _, c, f in INVALID],
    ids=[name for name, _, _ in INVALID],
)
def test_an_invalid_field_raises_invalid_request_naming_it(
    change: Callable[[dto.ForecastRequest], dto.ForecastRequest], field: str
) -> None:
    port = RecordingPort(in_process_forecaster().forecast(small_draft(), settings()))
    with pytest.raises(dto.InvalidRequestError) as raised:
        RequestAdapter(port).forecast(change(REQUEST))
    assert raised.value.field == field
    assert field in str(raised.value)
    assert port.calls == [], "the port is never called with a request that is invalid"


def test_the_whole_request_of_a_hexagon_rejection_is_named_request() -> None:
    twice = replace(REQUEST, events=(REQUEST.events[0], REQUEST.events[0]))
    with pytest.raises(dto.InvalidRequestError) as raised:
        RequestAdapter(in_process_forecaster()).forecast(twice)
    assert raised.value.field == "request"
    assert "event 'roof'" in raised.value.reason
    with pytest.raises(dto.InvalidRequestError, match="request"):
        RequestAdapter(in_process_forecaster()).forecast(replace(REQUEST, events=()))


def test_inputs_the_hexagon_rejects_are_invalid_request() -> None:
    port = RecordingPort(raises=InputsRejectedError("event 'roof': a cost in another currency"))
    with pytest.raises(dto.InvalidRequestError, match="another currency") as raised:
        RequestAdapter(port).forecast(REQUEST)
    assert raised.value.field == "request"


def test_a_forecast_that_failed_is_forecast_failed() -> None:
    port = RecordingPort(raises=PortForecastFailedError("the workers are gone"))
    with pytest.raises(dto.ForecastFailedError, match="the workers are gone"):
        RequestAdapter(port).forecast(REQUEST)


def test_no_domain_exception_reaches_a_caller() -> None:
    """Whatever the request holds, the only errors out are the two of `capex_engine.api.dto`."""
    port: Forecasting = in_process_forecaster()
    for _, change, _ in INVALID:
        with pytest.raises(dto.InvalidRequestError):
            RequestAdapter(port).forecast(change(REQUEST))
    assert not issubclass(dto.InvalidRequestError, ValueError)
    assert not issubclass(dto.ForecastFailedError, ValueError)


# ---- a preset, sent back ----


def test_a_preset_as_an_event_entry_forecasts_the_same_as_event_from() -> None:
    catalog = build_preset_catalog()
    adapter = PresetAdapter(catalog)
    port = in_process_forecaster()
    wanted = settings(report_period=Period.YEAR)
    for preset_id in (
        "rental.roof-asphalt-shingle-hail-states",
        "rental.dishwasher",
        "general.light-truck-suv",
    ):
        draft = PortfolioDraft(events=(catalog.event_from(preset_id),))
        request = dto.ForecastRequest(
            events=(adapter.event_entry(preset_id),), settings=support.settings_entry(wanted)
        )
        assert RequestAdapter(port).forecast(request) == support.response(
            port.forecast(draft, wanted)
        ), preset_id


@pytest.mark.parametrize("days", ["0", "-5"])
def test_a_lifetime_of_zero_or_less_is_invalid_request_before_any_work_is_sent(days: str) -> None:
    zero = support.distribution(Dirac(Duration(Decimal(days))))
    with pytest.raises(
        dto.InvalidRequestError, match="lifetime must be longer than zero"
    ) as raised:
        RequestAdapter(in_process_forecaster()).forecast(support.with_event(REQUEST, lifetime=zero))
    assert raised.value.field == "request"
    assert "event 'roof'" in raised.value.reason


def test_a_work_unit_that_fails_is_a_failed_forecast_not_an_invalid_request() -> None:
    """A grid that is too big fails in a work unit: the request was valid, the forecast failed."""
    huge = replace(
        REQUEST, settings=replace(REQUEST.settings, money_step="1", tail_tolerance=1e-12)
    )
    huge = with_cost_of(huge, "100000000000000")
    with pytest.raises(dto.ForecastFailedError):
        RequestAdapter(in_process_forecaster()).forecast(huge)


def with_cost_of(request: dto.ForecastRequest, minor: str) -> dto.ForecastRequest:
    cost = support.distribution(Dirac(Money(Decimal(1), USD)))
    value = replace(cost.values[0].value, text=minor)
    return support.with_event(
        request, cost=replace(cost, values=(replace(cost.values[0], value=value),))
    )


MALFORMED: list[tuple[str, Callable[[dto.ForecastRequest], Any], str]] = [
    ("lifetime-none", event(lifetime=None), "events[0].lifetime"),
    ("cost-none", event(cost=None), "events[0].cost"),
    ("values-none", event(lifetime=named(GOOD_WEIBULL, values=None)), "events[0].lifetime.values"),
    (
        "value-none",
        event(lifetime=with_value(GOOD_WEIBULL, 0, kind=["x"])),
        "events[0].lifetime.values[0].value.kind",
    ),
    ("settings-none", lambda r: replace(r, settings=None), "settings"),  # type: ignore[arg-type]
    ("events-none", lambda r: replace(r, events=None), "events"),  # type: ignore[arg-type]
    ("views-int", setting(views=5), "settings.views"),
    (
        "categories-none",
        lambda r: replace(r, inflation=dto.InflationEntry(categories=None)),  # type: ignore[arg-type]
        "inflation.categories",
    ),
]


@pytest.mark.parametrize(("name", "change", "field"), MALFORMED, ids=[n for n, _, _ in MALFORMED])
def test_a_field_of_the_wrong_type_is_named_not_a_python_error(
    name: str, change: Callable[[dto.ForecastRequest], Any], field: str
) -> None:
    with pytest.raises(dto.InvalidRequestError) as raised:
        RequestAdapter(in_process_forecaster()).forecast(change(REQUEST))
    assert raised.value.field == field


def test_an_error_from_the_work_keeps_its_own_cause() -> None:
    """The service re-raises a `ForecastFailedError` as it is, not from itself."""
    from capex_engine.forecast.application.ports.driver.forecasting import ForecastFailedError
    from capex_engine.forecast.application.services.forecast_service import ForecastService
    from tests.forecast.application.services.test_forecast_service import (
        DEFAULTS,
        Scripted,
        two_events_draft,
    )

    class Failing(Scripted):
        def compute(self, run: str, units: Any) -> Any:
            raise ForecastFailedError("a unit failed")

    with pytest.raises(ForecastFailedError, match="a unit failed") as raised:
        ForecastService(Failing(), DEFAULTS, 2).forecast(two_events_draft(), settings())
    assert raised.value.__cause__ is not raised.value
