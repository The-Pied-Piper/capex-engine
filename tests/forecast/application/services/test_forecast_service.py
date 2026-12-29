from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from capex_engine.base.families.dirac import Dirac
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.compute.domain.kernel import KernelRegistry
from capex_engine.distributions.dirac.numerics import DiracKernel
from capex_engine.forecast.application.inputs import (
    Defaults,
    EventDraft,
    InflationDraft,
    PortfolioDraft,
)
from capex_engine.forecast.application.ports.driven.work_computing import WorkComputingError
from capex_engine.forecast.application.ports.driver.forecasting import (
    ForecastFailedError,
    InputsRejectedError,
)
from capex_engine.forecast.application.services.forecast_service import ForecastService
from capex_engine.forecast.domain.enums import Renewal
from capex_engine.forecast.domain.events import PresetOrigin, Source
from capex_engine.forecast.domain.inflation import CategoryInflation
from capex_engine.forecast.domain.portfolio import Portfolio
from capex_engine.forecast.domain.settings import ForecastSettings
from capex_engine.forecast.domain.work_breakdown import work_settings
from capex_engine.forecast.domain.work_units import (
    Stage0Result,
    Stage0Unit,
    Stage1Result,
    Stage1Unit,
    Stage2Unit,
)
from tests.forecast_support import InProcessDispatcher, forecast_service, in_process

USD = Currency("USD")
SETTINGS = ForecastSettings(start=date(2030, 1, 1), horizon=Duration.from_years(3), currency=USD)

DEFAULTS = Defaults(
    economy_inflation=Dirac(Rate(Decimal("0.02"))),
    category_offset=Dirac(Rate(Decimal("0.005"))),
    current_age=Dirac(Duration.from_years(1)),
    quantity=2,
    renewal=Renewal.LIKE_NEW,
)


def draft_event(event_id: str = "roof", **changes: Any) -> EventDraft:
    fields: dict[str, Any] = {
        "id": event_id,
        "name": event_id.title(),
        "lifetime": Dirac(Duration.from_years(2)),
        "cost": Dirac(Money(Decimal(1000), USD)),
        "cost_as_of": date(2030, 1, 1),
    }
    return EventDraft(**(fields | changes))


class FakeWork:
    """A `WorkComputing` that records every unit it is given. Every unit comes back failed, so a
    forecast stops after stage 0 with its reason."""

    def __init__(self) -> None:
        self.units: list[Any] = []

    def begin(self) -> str:
        return "run"

    def compute(self, run: str, units: Sequence[Any]) -> tuple[Any, ...]:
        self.units.extend(units)
        return tuple(Stage0Result(error="stopped") for _ in units)

    def end(self, run: str) -> None:
        pass


def service(work: Any = None) -> ForecastService:
    return ForecastService(work or FakeWork(), DEFAULTS, 1)


def resolve(draft: PortfolioDraft) -> Portfolio:
    return service()._resolve(draft)


def test_empty_age_quantity_and_renewal_take_the_defaults() -> None:
    event = resolve(PortfolioDraft((draft_event(),))).events[0]
    assert event.current_age == DEFAULTS.current_age
    assert event.quantity == 2
    assert event.renewal is Renewal.LIKE_NEW


def test_values_the_caller_gave_beat_the_defaults() -> None:
    age = Dirac(Duration.from_years(5))
    event = resolve(
        PortfolioDraft((draft_event(current_age=age, quantity=7, renewal=Renewal.LIKE_NEW),)),
    ).events[0]
    assert (event.current_age, event.quantity, event.renewal) == (age, 7, Renewal.LIKE_NEW)


def test_other_fields_pass_through() -> None:
    draft = draft_event(category="roofing")
    event = resolve(PortfolioDraft((draft,))).events[0]
    assert (event.id, event.name, event.lifetime, event.cost, event.cost_as_of) == (
        draft.id,
        draft.name,
        draft.lifetime,
        draft.cost,
        draft.cost_as_of,
    )
    assert event.category == "roofing"
    assert event.origin is None


def test_origin_passes_through() -> None:
    origin = PresetOrigin("roof", {}, (Source("Example", "https://example.com", date(2026, 1, 1)),))
    assert resolve(PortfolioDraft((draft_event(origin=origin),))).events[0].origin == origin


def test_a_repeated_event_id_is_named() -> None:
    draft = PortfolioDraft((draft_event("roof"), draft_event("hvac"), draft_event("roof")))
    with pytest.raises(InputsRejectedError, match=r"event 'roof'.*\bid\b"):
        service().forecast(draft, SETTINGS)


def test_a_bad_quantity_names_the_event_and_field() -> None:
    with pytest.raises(ValueError, match=r"event 'roof'.*quantity"):
        draft_event("roof", quantity=0)


def test_categories_no_event_uses_are_kept() -> None:
    offset = Dirac(Rate(Decimal("0.03")))
    draft = PortfolioDraft((draft_event(),), InflationDraft(categories={"unused": offset}))
    assert resolve(draft).inflation.categories == {"unused": CategoryInflation(offset)}


def test_economy_inflation_falls_back_to_the_default() -> None:
    assert resolve(PortfolioDraft((draft_event(),))).inflation.economy == (
        DEFAULTS.economy_inflation
    )


def test_economy_inflation_from_the_caller_wins() -> None:
    economy = Dirac(Rate(Decimal("0.04")))
    portfolio = resolve(PortfolioDraft((draft_event(),), InflationDraft(economy=economy)))
    assert portfolio.inflation.economy == economy


def test_used_category_missing_from_the_draft_gets_the_default_offset() -> None:
    portfolio = resolve(PortfolioDraft((draft_event(category="roofing"),)))
    assert portfolio.inflation.categories == {
        "roofing": CategoryInflation(DEFAULTS.category_offset)
    }


def test_used_category_mapped_to_none_gets_the_default_offset() -> None:
    draft = PortfolioDraft(
        (draft_event(category="roofing"),), InflationDraft(categories={"roofing": None})
    )
    assert resolve(draft).inflation.categories["roofing"].offset == DEFAULTS.category_offset


def test_category_offset_from_the_caller_wins() -> None:
    offset = Dirac(Rate(Decimal("0.03")))
    draft = PortfolioDraft(
        (draft_event(category="roofing"), draft_event("hvac", category="hvac")),
        InflationDraft(categories={"roofing": offset}),
    )
    categories = resolve(draft).inflation.categories
    assert categories["roofing"].offset == offset
    assert categories["hvac"].offset == DEFAULTS.category_offset


def test_an_event_without_a_category_adds_none() -> None:
    assert not resolve(PortfolioDraft((draft_event(),))).inflation.categories


def test_the_draft_is_not_changed() -> None:
    draft = PortfolioDraft(
        (draft_event(category="roofing"),), InflationDraft(categories={"x": None})
    )
    events, economy, categories = (
        draft.events,
        draft.inflation.economy,
        dict(draft.inflation.categories),
    )
    resolve(draft)
    assert draft.events == events
    assert draft.events[0].quantity is None
    assert draft.inflation.economy == economy
    assert dict(draft.inflation.categories) == categories
    assert dict(draft.inflation.categories) == {"x": None}


def test_end_to_end_with_the_real_pipeline() -> None:
    kernels = KernelRegistry()
    kernels.register("dirac", DiracKernel())
    result = forecast_service(kernels, DEFAULTS).forecast(
        PortfolioDraft((draft_event(category="roofing"),)), SETTINGS
    )
    assert len(result.per_period) == 3


# ---- The staged flow ----


class Scripted(InProcessDispatcher):
    """An in-process dispatcher that can fail at a chosen batch."""

    def __init__(self, fail_batch: int | None = None, fail_end: bool = False) -> None:
        inner = in_process()
        super().__init__(inner._stages)
        self.fail_batch = fail_batch
        self.fail_end = fail_end

    def compute(self, run: str, units: Sequence[Any]) -> tuple[Any, ...]:
        if self.fail_batch == len(self.batches):
            self.batches.append(len(units))
            raise WorkComputingError("the workers are gone")
        return super().compute(run, units)

    def end(self, run: str) -> None:
        super().end(run)
        if self.fail_end:
            raise WorkComputingError("could not discard")


def two_events_draft() -> PortfolioDraft:
    return PortfolioDraft(
        (draft_event("a", category="roofing"), draft_event("b"), draft_event("c")),
        InflationDraft(categories={"roofing": Dirac(Rate(Decimal("0.01")))}),
    )


def test_a_run_is_begun_computed_in_three_batches_and_ended() -> None:
    work = Scripted()
    result = ForecastService(work, DEFAULTS, 2).forecast(two_events_draft(), SETTINGS)
    # stage 0: one unit; stage 1: one point and two bundles (2 + 1 assets); stage 2: two views
    # and three yearly periods
    assert work.batches == [1, 2, 6]
    assert len(work.begun) == 1
    assert work.ended == work.begun
    assert len(result.per_period) == len(result.cumulative) == 3


def test_the_run_is_ended_when_a_unit_fails() -> None:
    class Failing(FakeWork):
        def __init__(self) -> None:
            super().__init__()
            self.ended: list[str] = []

        def end(self, run: str) -> None:
            self.ended.append(run)

    work = Failing()
    with pytest.raises(ForecastFailedError, match="stopped"):
        ForecastService(work, DEFAULTS, 1).forecast(PortfolioDraft((draft_event(),)), SETTINGS)
    assert work.ended == ["run"]
    assert isinstance(work.units[0], Stage0Unit)
    assert work.units[0].settings == work_settings(SETTINGS)


@pytest.mark.parametrize("batch", [0, 1, 2])
def test_the_run_is_ended_when_the_workers_fail_and_the_error_is_theirs(batch: int) -> None:
    work = Scripted(fail_batch=batch, fail_end=True)
    with pytest.raises(ForecastFailedError, match="the workers are gone"):
        ForecastService(work, DEFAULTS, 2).forecast(two_events_draft(), SETTINGS)
    assert work.ended == work.begun


def test_a_failed_end_is_an_error_when_the_forecast_itself_worked() -> None:
    work = Scripted(fail_end=True)
    with pytest.raises(ForecastFailedError, match="could not discard"):
        ForecastService(work, DEFAULTS, 2).forecast(two_events_draft(), SETTINGS)


def test_a_stage_1_unit_that_failed_stops_the_forecast_with_its_reason() -> None:
    class Stage1Fails(Scripted):
        def compute(self, run: str, units: Sequence[Any]) -> tuple[Any, ...]:
            results = super().compute(run, units)
            if isinstance(units[0], Stage1Unit):
                return (Stage1Result(error="out of memory"), *results[1:])
            return results

    work = Stage1Fails()
    with pytest.raises(ForecastFailedError, match="out of memory"):
        ForecastService(work, DEFAULTS, 2).forecast(two_events_draft(), SETTINGS)
    assert work.ended == work.begun


def test_a_stage_2_unit_that_failed_stops_the_forecast_with_its_reason() -> None:
    class Stage2Fails(Scripted):
        def compute(self, run: str, units: Sequence[Any]) -> tuple[Any, ...]:
            results = super().compute(run, units)
            if isinstance(units[0], Stage2Unit):
                return tuple(type(r)(error="bad table") for r in results)
            return results

    work = Stage2Fails()
    with pytest.raises(ForecastFailedError, match="bad table"):
        ForecastService(work, DEFAULTS, 2).forecast(two_events_draft(), SETTINGS)
    assert work.ended == work.begun


def test_a_bundle_size_below_one_is_refused() -> None:
    with pytest.raises(ValueError, match="bundle_size"):
        ForecastService(FakeWork(), DEFAULTS, 0)


def test_the_bundle_size_does_not_change_the_forecast_beyond_rounding() -> None:
    one = ForecastService(in_process(), DEFAULTS, 100).forecast(two_events_draft(), SETTINGS)
    split = ForecastService(in_process(), DEFAULTS, 1).forecast(two_events_draft(), SETTINGS)
    for a, b in zip(one.cumulative, split.cumulative, strict=True):
        assert float(b.expected.amount) == pytest.approx(float(a.expected.amount), rel=1e-9)
        for (_, x), (_, y) in zip(a.table, b.table, strict=True):
            assert float(y.amount) == pytest.approx(float(x.amount), rel=1e-6, abs=1.0)


def test_a_run_that_cannot_begin_is_a_failed_forecast() -> None:
    class CannotBegin(Scripted):
        def begin(self) -> str:
            raise WorkComputingError("no folder")

    with pytest.raises(ForecastFailedError, match="no folder"):
        ForecastService(CannotBegin(), DEFAULTS, 2).forecast(two_events_draft(), SETTINGS)


def test_the_port_errors_are_the_only_ones_a_caller_needs_to_handle() -> None:
    assert issubclass(InputsRejectedError, ValueError)
    assert not issubclass(ForecastFailedError, ValueError)
    assert not issubclass(ForecastFailedError, WorkComputingError)


def test_a_portfolio_without_events_is_rejected_before_a_run_begins() -> None:
    work = Scripted()
    with pytest.raises(InputsRejectedError, match="no events"):
        ForecastService(work, DEFAULTS, 2).forecast(PortfolioDraft(()), SETTINGS)
    assert work.begun == []


@pytest.mark.parametrize("days", [0, -5])
def test_a_lifetime_of_zero_or_less_is_rejected_before_a_run_begins(days: int) -> None:
    bad = PortfolioDraft((replace(draft_event("a"), lifetime=Dirac(Duration(Decimal(days)))),))
    work = Scripted()
    with pytest.raises(InputsRejectedError, match="event 'a': lifetime must be longer"):
        ForecastService(work, DEFAULTS, 2).forecast(bad, SETTINGS)
    assert work.begun == []


def test_a_cost_in_another_currency_is_rejected_before_a_run_begins() -> None:
    yen = Money(Decimal(1000), Currency("JPY"))
    bad = PortfolioDraft((replace(draft_event("a"), cost=Dirac(yen)),))
    work = Scripted()
    with pytest.raises(InputsRejectedError, match="JPY"):
        ForecastService(work, DEFAULTS, 2).forecast(bad, SETTINGS)
    assert work.begun == []


def test_a_faulty_answer_from_the_work_is_a_failed_forecast() -> None:
    class Faulty(Scripted):
        def compute(self, run: str, units: Sequence[Any]) -> tuple[Any, ...]:
            raise ValueError("stage 0 gave the factors of a different number of assets")

    work = Faulty()
    with pytest.raises(ForecastFailedError, match="different number"):
        ForecastService(work, DEFAULTS, 2).forecast(two_events_draft(), SETTINGS)
    assert work.ended == work.begun
