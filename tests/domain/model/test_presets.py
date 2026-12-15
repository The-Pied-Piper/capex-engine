from collections.abc import Mapping
from dataclasses import FrozenInstanceError, dataclass
from datetime import date
from decimal import Decimal

import pytest

from capex_engine.domain.model import (
    Currency,
    Distribution,
    Duration,
    Money,
    PackInfo,
    Param,
    Preset,
    PresetOrigin,
    Quantiles,
    Renewal,
    Source,
)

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
        "origin": PresetOrigin("trucking.engine-overhaul", {"lifetime": LIFETIME_FIT}, SOURCE),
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
    origin = PresetOrigin("p", {"lifetime": LIFETIME_FIT}, SOURCE)
    assert origin.fitted_from["lifetime"] == LIFETIME_FIT
    assert PresetOrigin("p", {}, SOURCE).fitted_from == {}


def test_origin_keeps_its_own_read_only_copy_of_fitted_from() -> None:
    given = {"lifetime": LIFETIME_FIT}
    origin = PresetOrigin("p", given, SOURCE)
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
        "origin": PresetOrigin("x", {}, SOURCE),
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
