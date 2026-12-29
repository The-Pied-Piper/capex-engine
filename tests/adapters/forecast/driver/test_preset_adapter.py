from __future__ import annotations

import pytest

from capex_engine.adapters.forecast.driver.preset_adapter import PresetAdapter
from capex_engine.api import dto
from capex_engine.base.values import Duration, Money, Rate
from capex_engine.composition.forecast_factory import build_preset_catalog
from capex_engine.forecast.application.ports.driver.presets import Presets
from capex_engine.forecast.application.services.preset_catalog import PresetCatalog
from capex_engine.forecast.domain.figures import Quantiles
from capex_engine.forecast.domain.presets import PackInfo, Preset
from tests.adapters.forecast.driver import support


def adapter() -> tuple[PresetAdapter, Presets]:
    catalog = build_preset_catalog()
    return PresetAdapter(catalog), catalog


def figures(q: Quantiles[Duration] | Quantiles[Money] | Quantiles[Rate]) -> dto.QuantilesDto:
    return dto.QuantilesDto(support.value(q.p10), support.value(q.p50), support.value(q.p90))


def test_the_packs_are_the_catalogs() -> None:
    preset_adapter, catalog = adapter()
    assert preset_adapter.packs() == tuple(dto.PackDto(p.name, p.version) for p in catalog.packs())
    assert {p.name for p in preset_adapter.packs()} >= {"general", "rental"}


def test_the_presets_of_every_pack_are_the_catalogs() -> None:
    preset_adapter, catalog = adapter()
    for pack in catalog.packs():
        listed = preset_adapter.presets(pack.name)
        wanted = catalog.presets(pack.name)
        assert len(listed) == len(wanted) > 0
        for got, preset in zip(listed, wanted, strict=True):
            origin = preset.origin
            assert got == dto.PresetDto(
                id=preset.id,
                name=preset.name,
                lifetime=support.distribution(preset.lifetime),
                cost=support.distribution(preset.cost),
                cost_as_of=preset.cost_as_of,
                renewal=preset.renewal.value,
                category=preset.category,
                origin=dto.OriginDto(
                    preset_id=origin.preset_id,
                    fitted_from=tuple(
                        dto.FittedFromDto(name, figures(q))
                        for name, q in origin.fitted_from.items()
                    ),
                    sources=tuple(
                        dto.SourceDto(s.title, s.url, s.retrieved, s.covers) for s in origin.sources
                    ),
                    estimates=tuple(dto.EstimateDto(k, v) for k, v in origin.estimates.items()),
                ),
            )


def test_a_fitted_preset_lists_the_figures_it_was_fitted_from() -> None:
    preset_adapter, _ = adapter()
    fitted = [p for pack in preset_adapter.packs() for p in preset_adapter.presets(pack.name)]
    with_figures = [p for p in fitted if p.origin.fitted_from]
    assert with_figures
    for preset in with_figures:
        for item in preset.origin.fitted_from:
            assert item.assumption in ("lifetime", "cost")
            assert item.figures.p10.kind in ("duration", "money")
    assert all(p.origin.sources for p in fitted)


def test_a_preset_is_an_event_entry_with_its_own_id_and_nothing_defaulted() -> None:
    preset_adapter, catalog = adapter()
    entry = preset_adapter.event_entry("rental.dishwasher")
    draft = catalog.event_from("rental.dishwasher")
    assert entry == support.entry(draft)
    assert entry.id == "rental.dishwasher"
    assert (entry.current_age, entry.quantity) == (None, None)
    assert entry.renewal == "like_new"


def test_an_unknown_pack_or_preset_is_invalid_request_naming_the_field() -> None:
    preset_adapter, _ = adapter()
    with pytest.raises(dto.InvalidRequestError, match="unknown pack 'nope'") as pack:
        preset_adapter.presets("nope")
    assert pack.value.field == "pack"
    with pytest.raises(dto.InvalidRequestError, match="unknown preset id") as preset:
        preset_adapter.event_entry("rental.nope")
    assert preset.value.field == "preset_id"


def test_the_catalog_refuses_an_unknown_pack_whatever_its_source_does() -> None:
    class Lenient:
        def packs(self) -> tuple[PackInfo, ...]:
            return (PackInfo("one", "1"),)

        def presets(self, pack: str) -> tuple[Preset, ...]:
            return ()

    catalog = PresetCatalog(Lenient())
    assert catalog.presets("one") == ()
    with pytest.raises(LookupError, match="unknown pack 'nope'; known: one"):
        catalog.presets("nope")
    with pytest.raises(dto.InvalidRequestError) as error:
        PresetAdapter(catalog).presets("nope")
    assert error.value.field == "pack"


def test_an_id_that_two_packs_offer_is_invalid_request() -> None:
    class Ambiguous:
        def event_from(self, preset_id: str) -> object:
            raise ValueError(f"preset id {preset_id!r} is offered by more than one pack")

    preset_adapter = PresetAdapter(Ambiguous())  # type: ignore[arg-type]
    with pytest.raises(dto.InvalidRequestError, match="more than one pack") as error:
        preset_adapter.event_entry("x")
    assert error.value.field == "preset_id"
