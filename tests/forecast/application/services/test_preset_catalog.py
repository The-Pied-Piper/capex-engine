from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import pytest

from capex_engine.base.distribution import Param
from capex_engine.base.values import Currency, Duration, Money
from capex_engine.forecast.application.ports.driver.presets import UnknownPresetError
from capex_engine.forecast.application.services.preset_catalog import PresetCatalog
from capex_engine.forecast.domain.enums import Renewal
from capex_engine.forecast.domain.figures import PresetOrigin, Source
from capex_engine.forecast.domain.presets import PackInfo, Preset


@dataclass(frozen=True)
class _Fixed:
    value: object
    family: str = "fixed"

    def cdf(self, x: object) -> float:
        return 1.0

    def params(self) -> Mapping[str, Param]:
        return {}


SOURCE = Source("ATRI 2025", "https://example.com/atri", date(2026, 11, 20))


def make_preset(preset_id: str, **changes: object) -> Preset:
    fields: dict[str, object] = {
        "id": preset_id,
        "name": f"Preset {preset_id}",
        "lifetime": _Fixed(Duration.from_years(6)),
        "cost": _Fixed(Money(Decimal(25000), Currency("USD"))),
        "cost_as_of": date(2026, 1, 1),
        "renewal": Renewal.LIKE_NEW,
        "origin": PresetOrigin(preset_id, {}, (SOURCE,)),
    }
    return Preset(**(fields | changes))  # type: ignore[arg-type]


class FakeSource:
    """An in-memory `PresetSource`: no file access."""

    def __init__(self, packs: Mapping[PackInfo, tuple[Preset, ...]]) -> None:
        self._packs = dict(packs)

    def packs(self) -> tuple[PackInfo, ...]:
        return tuple(self._packs)

    def presets(self, pack: str) -> tuple[Preset, ...]:
        for info, presets in self._packs.items():
            if info.name == pack:
                return presets
        return ()


GENERAL = PackInfo("general", "2026.10")
TRUCKING = PackInfo("trucking", "2026.10")
ROOF = make_preset("general.roof", category="roofing")
ENGINE = make_preset("trucking.engine")


def make_catalog() -> PresetCatalog:
    return PresetCatalog(FakeSource({GENERAL: (ROOF,), TRUCKING: (ENGINE,)}))


def test_packs_and_presets_come_from_the_source() -> None:
    catalog = make_catalog()
    assert catalog.packs() == (GENERAL, TRUCKING)
    assert catalog.presets("trucking") == (ENGINE,)


def test_event_from_fills_the_preset_fields() -> None:
    draft = make_catalog().event_from("general.roof")
    assert draft.id == "general.roof"
    assert draft.name == ROOF.name
    assert draft.lifetime is ROOF.lifetime
    assert draft.cost is ROOF.cost
    assert draft.cost_as_of == ROOF.cost_as_of
    assert draft.renewal is Renewal.LIKE_NEW
    assert draft.category == "roofing"
    assert draft.origin is ROOF.origin


def test_event_from_carries_the_estimates_to_the_draft() -> None:
    note = {"lifetime": "range read as P10 and P90"}
    origin = PresetOrigin("trucking.engine", {}, (SOURCE,), note)
    engine = make_preset("trucking.engine", origin=origin)
    catalog = PresetCatalog(FakeSource({TRUCKING: (engine,)}))
    draft = catalog.event_from("trucking.engine")
    assert draft.origin is not None
    assert draft.origin.estimates == note


def test_event_from_leaves_current_age_and_quantity_empty() -> None:
    draft = make_catalog().event_from("trucking.engine")
    assert draft.current_age is None
    assert draft.quantity is None
    assert draft.category is None


def test_an_unknown_preset_id_raises_a_clear_error() -> None:
    with pytest.raises(UnknownPresetError, match="unknown preset id: 'nope'"):
        make_catalog().event_from("nope")


def test_an_id_offered_by_two_packs_is_ambiguous() -> None:
    catalog = PresetCatalog(
        FakeSource({GENERAL: (make_preset("x.same"),), TRUCKING: (make_preset("x.same"),)})
    )
    with pytest.raises(ValueError, match="more than one pack"):
        catalog.event_from("x.same")
