from collections.abc import Mapping
from dataclasses import FrozenInstanceError, dataclass
from datetime import date
from decimal import Decimal

import pytest

from capex_engine.base.distribution import Distribution, Param
from capex_engine.base.values import Currency, Duration, Money
from capex_engine.forecast.domain.enums import Renewal
from capex_engine.forecast.domain.events import PresetOrigin, Source
from capex_engine.forecast.domain.figures import Quantiles
from capex_engine.forecast.domain.presets import PackInfo, Preset

SOURCE = Source("ATRI 2025", "https://example.com/atri", date(2026, 11, 20))


@dataclass(frozen=True)
class _Fixed:
    value: object
    family: str = "fixed"

    def cdf(self, x: object) -> float:
        return 1.0

    def params(self) -> Mapping[str, Param]:
        return {}


def years(n: int) -> Duration:
    return Duration.from_years(n)


LIFETIME_FIT = Quantiles(years(4), years(6), years(9))
LIFETIME: Distribution[Duration] = _Fixed(years(6))
COST: Distribution[Money] = _Fixed(Money(Decimal(25000), Currency("USD")))


def make_preset(**overrides: object) -> Preset:
    fields: dict[str, object] = {
        "id": "trucking.engine-overhaul",
        "name": "Diesel engine overhaul",
        "lifetime": LIFETIME,
        "cost": COST,
        "cost_as_of": date(2026, 1, 1),
        "renewal": Renewal.LIKE_NEW,
        "origin": PresetOrigin("trucking.engine-overhaul", {"lifetime": LIFETIME_FIT}, (SOURCE,)),
    }
    fields.update(overrides)
    return Preset(**fields)  # type: ignore[arg-type]


def test_a_source_requires_title_url_and_retrieved_date() -> None:
    with pytest.raises(TypeError):
        Source("title", "https://example.com")  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        Source(title="title", retrieved=date(2026, 1, 1))  # type: ignore[call-arg]
    assert SOURCE.retrieved == date(2026, 11, 20)


@pytest.mark.parametrize("title, url", [("", "https://example.com"), ("title", "  ")])
def test_a_source_rejects_a_blank_title_or_url(title: str, url: str) -> None:
    with pytest.raises(ValueError):
        Source(title, url, date(2026, 1, 1))


def test_fitted_from_maps_an_assumption_name_to_quantiles() -> None:
    origin = PresetOrigin("p", {"lifetime": LIFETIME_FIT}, (SOURCE,))
    assert origin.fitted_from["lifetime"] == LIFETIME_FIT
    assert PresetOrigin("p", {}, (SOURCE,)).fitted_from == {}


def test_origin_keeps_its_own_read_only_copy_of_fitted_from() -> None:
    given = {"lifetime": LIFETIME_FIT}
    origin = PresetOrigin("p", given, (SOURCE,))
    given.clear()
    assert "lifetime" in origin.fitted_from
    with pytest.raises(TypeError):
        origin.fitted_from["cost"] = LIFETIME_FIT  # type: ignore[index]


def test_a_preset_requires_renewal() -> None:
    fields = {
        "id": "x",
        "name": "x",
        "lifetime": LIFETIME,
        "cost": COST,
        "cost_as_of": date(2026, 1, 1),
        "origin": PresetOrigin("x", {}, (SOURCE,)),
    }
    with pytest.raises(TypeError, match="renewal"):
        Preset(**fields)  # type: ignore[arg-type]


def test_a_preset_treats_category_as_optional() -> None:
    assert make_preset().category is None
    assert make_preset(category="heavy-trucks").category == "heavy-trucks"


def test_presets_are_immutable() -> None:
    with pytest.raises(FrozenInstanceError):
        make_preset().name = "other"  # type: ignore[misc]


def test_pack_info_keeps_the_version_as_a_string() -> None:
    assert PackInfo("trucking", "2026.10").version == "2026.10"


@dataclass(frozen=True)
class _WithParams:
    values: Mapping[str, Param]
    family: str = "fixed"

    def cdf(self, x: object) -> float:
        return 1.0

    def params(self) -> Mapping[str, Param]:
        return self.values


def usd(n: int) -> Money:
    return Money(Decimal(n), Currency("USD"))


def test_fitted_from_must_not_decrease() -> None:
    with pytest.raises(ValueError, match="must not decrease"):
        PresetOrigin("p", {"lifetime": Quantiles(years(9), years(6), years(4))}, (SOURCE,))
    with pytest.raises(ValueError, match="must not decrease"):
        PresetOrigin("p", {"cost": Quantiles(usd(3), usd(2), usd(5))}, (SOURCE,))
    PresetOrigin("p", {"cost": Quantiles(usd(2), usd(2), usd(5))}, (SOURCE,))


def test_fitted_from_must_be_in_one_currency() -> None:
    eur = Money(Decimal(2), Currency("EUR"))
    with pytest.raises(ValueError, match="one currency"):
        PresetOrigin("p", {"cost": Quantiles(usd(1), eur, usd(5))}, (SOURCE,))


def test_a_preset_lifetime_is_in_time_and_its_cost_in_money() -> None:
    with pytest.raises(ValueError, match="lifetime must be in time"):
        make_preset(lifetime=_WithParams({"value": usd(1)}))
    with pytest.raises(ValueError, match="cost must be in money"):
        make_preset(cost=_WithParams({"value": years(1)}))


def test_a_preset_cost_and_its_fit_share_a_currency() -> None:
    eur = Money(Decimal(2), Currency("EUR"))
    origin = PresetOrigin("p", {"cost": Quantiles(eur, eur, eur)}, (SOURCE,))
    with pytest.raises(ValueError, match="one currency"):
        make_preset(cost=_WithParams({"value": usd(25000)}), origin=origin)


def test_estimates_default_to_empty_and_are_read_only() -> None:
    assert PresetOrigin("p", {}, (SOURCE,)).estimates == {}
    given = {"lifetime": "range read as P10 and P90"}
    origin = PresetOrigin("p", {}, (SOURCE,), given)
    given.clear()
    assert origin.estimates == {"lifetime": "range read as P10 and P90"}
    with pytest.raises(TypeError):
        origin.estimates["cost"] = "x"  # type: ignore[index]


def test_an_estimate_needs_a_note() -> None:
    for note in ("", "   "):
        with pytest.raises(ValueError, match="needs a note"):
            PresetOrigin("p", {}, (SOURCE,), {"lifetime": note})


def test_an_estimate_must_name_lifetime_or_cost() -> None:
    PresetOrigin("p", {}, (SOURCE,), {"lifetime": "a", "cost": "b"})
    with pytest.raises(ValueError, match="'price'"):
        PresetOrigin("p", {}, (SOURCE,), {"price": "a"})


def test_a_source_covers_lifetime_and_cost_unless_told_otherwise() -> None:
    assert SOURCE.covers == ("lifetime", "cost")
    assert Source("t", "https://example.com", date(2026, 1, 1), ("cost",)).covers == ("cost",)


@pytest.mark.parametrize("covers", [(), ("price",)])
def test_a_source_rejects_covering_nothing_or_an_unknown_assumption(
    covers: tuple[str, ...],
) -> None:
    with pytest.raises(ValueError):
        Source("t", "https://example.com", date(2026, 1, 1), covers)


def test_an_origin_needs_sources_that_cover_the_lifetime_and_the_cost() -> None:
    life = Source("DOE", "https://example.com/doe", date(2026, 1, 1), ("lifetime",))
    price = Source("EIA", "https://example.com/eia", date(2026, 1, 1), ("cost",))
    assert PresetOrigin("p", {}, (life, price)).sources == (life, price)
    with pytest.raises(ValueError, match="cost"):
        PresetOrigin("p", {}, (life,))
    with pytest.raises(ValueError, match="lifetime"):
        PresetOrigin("p", {}, (price,))
    with pytest.raises(ValueError):
        PresetOrigin("p", {}, ())
