from collections.abc import Mapping
from dataclasses import FrozenInstanceError, dataclass
from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from capex_engine.base.distribution import Param
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.forecast.application.inputs import (
    Defaults,
    EventDraft,
    InflationDraft,
    PortfolioDraft,
)
from capex_engine.forecast.domain.enums import Renewal


@dataclass(frozen=True)
class _Fixed[T]:
    """A stand-in distribution: one certain value."""

    value: T
    family: str = "fixed"

    def cdf(self, x: T) -> float:
        return 1.0

    def params(self) -> Mapping[str, Param]:
        return {}


USD = Currency("USD")


def make_draft(**changes: Any) -> EventDraft:
    fields: dict[str, Any] = {
        "id": "truck-1",
        "name": "Engine",
        "lifetime": _Fixed(Duration.from_years(7)),
        "cost": _Fixed(Money(Decimal(25000), USD)),
        "cost_as_of": date(2026, 1, 1),
    }
    return EventDraft(**(fields | changes))


def test_event_draft_needs_only_the_required_fields() -> None:
    draft = make_draft()
    assert draft.current_age is None
    assert draft.quantity is None
    assert draft.renewal is None
    assert draft.category is None
    assert draft.origin is None


@pytest.mark.parametrize("missing", ["id", "name", "lifetime", "cost", "cost_as_of"])
def test_event_draft_requires_the_five_fields(missing: str) -> None:
    fields: dict[str, Any] = {
        "id": "x",
        "name": "x",
        "lifetime": _Fixed(Duration.from_years(7)),
        "cost": _Fixed(Money(Decimal(1), USD)),
        "cost_as_of": date(2026, 1, 1),
    }
    del fields[missing]
    with pytest.raises(TypeError):
        EventDraft(**fields)


def test_event_draft_is_immutable() -> None:
    with pytest.raises(FrozenInstanceError):
        make_draft().name = "other"  # type: ignore[misc]


@pytest.mark.parametrize("quantity", [0, -1])
def test_event_draft_rejects_quantity_below_one(quantity: int) -> None:
    with pytest.raises(ValueError, match="quantity"):
        make_draft(quantity=quantity)


def test_inflation_draft_defaults_to_empty() -> None:
    draft = InflationDraft()
    assert draft.economy is None
    assert dict(draft.categories) == {}


def test_inflation_draft_allows_none_per_category() -> None:
    draft = InflationDraft(categories={"trucks": None})
    assert draft.categories["trucks"] is None


def test_inflation_draft_copies_and_locks_categories() -> None:
    source: dict[str, Any] = {"trucks": _Fixed(Rate("0.01"))}
    draft = InflationDraft(categories=source)
    source["homes"] = None
    assert "homes" not in draft.categories
    with pytest.raises(TypeError):
        draft.categories["homes"] = None  # type: ignore[index]


def test_inflation_draft_is_immutable() -> None:
    with pytest.raises(FrozenInstanceError):
        InflationDraft().economy = _Fixed(Rate("0.02"))  # type: ignore[misc]


def test_portfolio_draft_defaults_to_empty_inflation() -> None:
    draft = PortfolioDraft(events=(make_draft(),))
    assert draft.inflation == InflationDraft()


def test_portfolio_draft_is_immutable() -> None:
    with pytest.raises(FrozenInstanceError):
        PortfolioDraft(events=()).events = ()  # type: ignore[misc]


def make_defaults(**changes: Any) -> Defaults:
    fields: dict[str, Any] = {
        "economy_inflation": _Fixed(Rate("0.02")),
        "category_offset": _Fixed(Rate("0")),
        "current_age": _Fixed(Duration.from_years(0)),
        "quantity": 1,
        "renewal": Renewal.LIKE_NEW,
    }
    return Defaults(**(fields | changes))


def test_defaults_holds_every_fallback() -> None:
    defaults = make_defaults()
    assert defaults.quantity == 1
    assert defaults.renewal is Renewal.LIKE_NEW


def test_defaults_is_immutable() -> None:
    with pytest.raises(FrozenInstanceError):
        make_defaults().quantity = 2  # type: ignore[misc]


def test_defaults_rejects_quantity_below_one() -> None:
    with pytest.raises(ValueError, match="quantity"):
        make_defaults(quantity=0)
