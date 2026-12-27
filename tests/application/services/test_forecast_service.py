from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from capex_engine.application.inputs import Defaults, EventDraft, InflationDraft, PortfolioDraft
from capex_engine.application.services import ForecastService
from capex_engine.application.services import forecast_service as module
from capex_engine.base.families.dirac import Dirac
from capex_engine.compute.domain.kernel import KernelRegistry
from capex_engine.distributions.dirac.numerics import DiracKernel
from capex_engine.domain.model import (
    CategoryInflation,
    Currency,
    Duration,
    ForecastSettings,
    Money,
    Portfolio,
    PresetOrigin,
    Rate,
    Renewal,
    Source,
)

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


@pytest.fixture
def seen(monkeypatch: pytest.MonkeyPatch) -> list[Portfolio]:
    """The portfolios the service hands to the domain (the pipeline itself is not run)."""
    portfolios: list[Portfolio] = []

    def fake(portfolio: Portfolio, settings: ForecastSettings, kernels: KernelRegistry) -> str:
        portfolios.append(portfolio)
        return "forecast"

    monkeypatch.setattr(module, "forecast", fake)
    return portfolios


def resolve(seen: list[Portfolio], draft: PortfolioDraft) -> Portfolio:
    ForecastService(KernelRegistry(), DEFAULTS).forecast(draft, SETTINGS)
    return seen[0]


def test_empty_age_quantity_and_renewal_take_the_defaults(seen: list[Portfolio]) -> None:
    event = resolve(seen, PortfolioDraft((draft_event(),))).events[0]
    assert event.current_age == DEFAULTS.current_age
    assert event.quantity == 2
    assert event.renewal is Renewal.LIKE_NEW


def test_values_the_caller_gave_beat_the_defaults(seen: list[Portfolio]) -> None:
    age = Dirac(Duration.from_years(5))
    event = resolve(
        seen,
        PortfolioDraft((draft_event(current_age=age, quantity=7, renewal=Renewal.LIKE_NEW),)),
    ).events[0]
    assert (event.current_age, event.quantity, event.renewal) == (age, 7, Renewal.LIKE_NEW)


def test_other_fields_pass_through(seen: list[Portfolio]) -> None:
    draft = draft_event(category="roofing")
    event = resolve(seen, PortfolioDraft((draft,))).events[0]
    assert (event.id, event.name, event.lifetime, event.cost, event.cost_as_of) == (
        draft.id,
        draft.name,
        draft.lifetime,
        draft.cost,
        draft.cost_as_of,
    )
    assert event.category == "roofing"
    assert event.origin is None


def test_origin_passes_through(seen: list[Portfolio]) -> None:
    origin = PresetOrigin("roof", {}, (Source("Example", "https://example.com", date(2026, 1, 1)),))
    assert resolve(seen, PortfolioDraft((draft_event(origin=origin),))).events[0].origin == origin


def test_a_repeated_event_id_is_named() -> None:
    draft = PortfolioDraft((draft_event("roof"), draft_event("hvac"), draft_event("roof")))
    with pytest.raises(ValueError, match=r"event 'roof'.*\bid\b"):
        ForecastService(KernelRegistry(), DEFAULTS).forecast(draft, SETTINGS)


def test_a_bad_quantity_names_the_event_and_field() -> None:
    with pytest.raises(ValueError, match=r"event 'roof'.*quantity"):
        draft_event("roof", quantity=0)


def test_settings_reach_the_domain(monkeypatch: pytest.MonkeyPatch) -> None:
    got: list[ForecastSettings] = []
    monkeypatch.setattr(module, "forecast", lambda p, s, k: got.append(s))
    ForecastService(KernelRegistry(), DEFAULTS).forecast(PortfolioDraft((draft_event(),)), SETTINGS)
    assert got == [SETTINGS]


def test_categories_no_event_uses_are_kept(seen: list[Portfolio]) -> None:
    offset = Dirac(Rate(Decimal("0.03")))
    draft = PortfolioDraft((draft_event(),), InflationDraft(categories={"unused": offset}))
    assert resolve(seen, draft).inflation.categories == {"unused": CategoryInflation(offset)}


def test_economy_inflation_falls_back_to_the_default(seen: list[Portfolio]) -> None:
    assert resolve(seen, PortfolioDraft((draft_event(),))).inflation.economy == (
        DEFAULTS.economy_inflation
    )


def test_economy_inflation_from_the_caller_wins(seen: list[Portfolio]) -> None:
    economy = Dirac(Rate(Decimal("0.04")))
    portfolio = resolve(seen, PortfolioDraft((draft_event(),), InflationDraft(economy=economy)))
    assert portfolio.inflation.economy == economy


def test_used_category_missing_from_the_draft_gets_the_default_offset(
    seen: list[Portfolio],
) -> None:
    portfolio = resolve(seen, PortfolioDraft((draft_event(category="roofing"),)))
    assert portfolio.inflation.categories == {
        "roofing": CategoryInflation(DEFAULTS.category_offset)
    }


def test_used_category_mapped_to_none_gets_the_default_offset(seen: list[Portfolio]) -> None:
    draft = PortfolioDraft(
        (draft_event(category="roofing"),), InflationDraft(categories={"roofing": None})
    )
    assert resolve(seen, draft).inflation.categories["roofing"].offset == DEFAULTS.category_offset


def test_category_offset_from_the_caller_wins(seen: list[Portfolio]) -> None:
    offset = Dirac(Rate(Decimal("0.03")))
    draft = PortfolioDraft(
        (draft_event(category="roofing"), draft_event("hvac", category="hvac")),
        InflationDraft(categories={"roofing": offset}),
    )
    categories = resolve(seen, draft).inflation.categories
    assert categories["roofing"].offset == offset
    assert categories["hvac"].offset == DEFAULTS.category_offset


def test_an_event_without_a_category_adds_none(seen: list[Portfolio]) -> None:
    assert not resolve(seen, PortfolioDraft((draft_event(),))).inflation.categories


def test_the_draft_is_not_changed(seen: list[Portfolio]) -> None:
    draft = PortfolioDraft(
        (draft_event(category="roofing"),), InflationDraft(categories={"x": None})
    )
    events, economy, categories = (
        draft.events,
        draft.inflation.economy,
        dict(draft.inflation.categories),
    )
    resolve(seen, draft)
    assert draft.events == events
    assert draft.events[0].quantity is None
    assert draft.inflation.economy == economy
    assert dict(draft.inflation.categories) == categories
    assert dict(draft.inflation.categories) == {"x": None}


def test_the_service_returns_what_the_domain_returns(seen: list[Portfolio]) -> None:
    service = ForecastService(KernelRegistry(), DEFAULTS)
    assert service.forecast(PortfolioDraft((draft_event(),)), SETTINGS) == "forecast"  # type: ignore[comparison-overlap]


def test_end_to_end_with_the_real_pipeline() -> None:
    kernels = KernelRegistry()
    kernels.register("dirac", DiracKernel())
    result = ForecastService(kernels, DEFAULTS).forecast(
        PortfolioDraft((draft_event(category="roofing"),)), SETTINGS
    )
    assert len(result.per_period) == 3
