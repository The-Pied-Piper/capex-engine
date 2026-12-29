from collections.abc import Mapping
from dataclasses import FrozenInstanceError, dataclass, replace
from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from capex_engine.base.distribution import Distribution, Param
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.forecast.domain.enums import Renewal
from capex_engine.forecast.domain.events import CapexEvent, PresetOrigin, Source
from capex_engine.forecast.domain.inflation import CategoryInflation, InflationModel
from capex_engine.forecast.domain.portfolio import Portfolio


def _amount(value: Any) -> Any:
    return value.days if isinstance(value, Duration) else value


@dataclass(frozen=True)
class _Fixed[T]:
    """A stand-in distribution: one certain value."""

    value: T
    family: str = "fixed"

    def cdf(self, x: T) -> float:
        return 1.0 if _amount(x) >= _amount(self.value) else 0.0

    def params(self) -> Mapping[str, Param]:
        return {}


USD = Currency("USD")


def make_event(**changes: Any) -> CapexEvent:
    event = CapexEvent(
        id="truck-1",
        name="Engine",
        lifetime=_Fixed(Duration.from_years(7)),
        cost=_Fixed(Money(Decimal(25000), USD)),
        cost_as_of=date(2026, 1, 1),
        current_age=_Fixed(Duration.from_years(0)),
        quantity=1,
        category="trucks",
        renewal=Renewal.LIKE_NEW,
        origin=None,
    )
    return replace(event, **changes)


def make_inflation(*categories: str) -> InflationModel:
    zero = _Fixed(Rate("0"))
    return InflationModel(
        economy=_Fixed(Rate("0.02")),
        categories={name: CategoryInflation(offset=zero) for name in categories},
    )


def test_a_complete_event_and_portfolio_build() -> None:
    portfolio = Portfolio(events=(make_event(),), inflation=make_inflation("trucks"))
    assert portfolio.events[0].quantity == 1
    assert isinstance(portfolio.events[0].lifetime, Distribution)


def test_leaving_out_an_assumption_is_a_runtime_error() -> None:
    with pytest.raises(TypeError):
        CapexEvent(id="x", name="x", cost_as_of=date(2026, 1, 1), quantity=1, category=None)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        InflationModel(economy=_Fixed(Rate("0.02")))  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        CategoryInflation()  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        Portfolio(events=(make_event(),))  # type: ignore[call-arg]


@pytest.mark.parametrize("quantity", [0, -3])
def test_quantity_must_be_at_least_one(quantity: int) -> None:
    with pytest.raises(ValueError, match="at least 1"):
        make_event(quantity=quantity)


@pytest.mark.parametrize("quantity", [2.0, 2.5])
def test_quantity_must_be_a_whole_number(quantity: float) -> None:
    with pytest.raises(ValueError, match="quantity must be a whole number"):
        make_event(quantity=quantity)


def test_an_event_may_have_no_category() -> None:
    Portfolio(events=(make_event(category=None),), inflation=make_inflation())


def test_a_category_missing_from_the_inflation_model_is_rejected() -> None:
    with pytest.raises(ValueError, match="'trucks'.*missing"):
        Portfolio(events=(make_event(),), inflation=make_inflation("trailers"))


def test_instances_are_immutable() -> None:
    inflation = make_inflation("trucks")
    portfolio = Portfolio(events=(make_event(),), inflation=inflation)
    for obj, field in [
        (portfolio, "events"),
        (portfolio.events[0], "quantity"),
        (inflation, "economy"),
        (inflation.categories["trucks"], "offset"),
    ]:
        with pytest.raises(FrozenInstanceError):
            setattr(obj, field, None)


def test_the_category_mapping_is_a_read_only_copy() -> None:
    categories = {"trucks": CategoryInflation(offset=_Fixed(Rate("0")))}
    inflation = InflationModel(economy=_Fixed(Rate("0.02")), categories=categories)
    categories["trailers"] = CategoryInflation(offset=_Fixed(Rate("0")))
    assert set(inflation.categories) == {"trucks"}
    with pytest.raises(TypeError):
        inflation.categories["x"] = CategoryInflation(offset=_Fixed(Rate("0")))  # type: ignore[index]


def test_an_event_may_carry_the_origin_of_its_preset() -> None:
    origin = PresetOrigin(
        "engine", {}, (Source("ATRI", "https://example.com", date(2026, 11, 20)),)
    )
    assert make_event(origin=origin).origin == origin
    assert make_event().origin is None


@pytest.mark.parametrize("days", ["0", "-5"])
def test_a_certain_lifetime_of_zero_or_less_is_refused_by_event_id(days: str) -> None:
    with pytest.raises(ValueError, match="event 'truck-1': lifetime must be longer than zero"):
        make_event(lifetime=_Fixed(Duration(Decimal(days))))
