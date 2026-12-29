"""The shipped general pack: it loads, its numbers are those of the research note, it forecasts.

The source check (tests/test_preset_sources.py) covers sources, estimate notes and fits. These
tests cover what it cannot: that a typing slip in the YAML fails, that the fitted curve really
passes through the percentiles read from NHTSA's survival tables, and that the whole pack runs
through `in_process_forecaster()`.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from capex_engine.base.values import Currency, Duration, Money
from capex_engine.composition import forecast_registrations as registrations
from capex_engine.composition.forecast_factory import build_preset_catalog
from capex_engine.forecast.application.inputs import PortfolioDraft
from capex_engine.forecast.domain.enums import Renewal
from capex_engine.forecast.domain.presets import Preset
from capex_engine.forecast.domain.settings import ForecastSettings
from tests.forecast_support import in_process_forecaster

USD = Currency("USD")

# Written out again from docs/research/general-vehicles.md: (shape, scale in years), the
# percentiles read from NHTSA's survival tables (P10, P50, P90 in years) and the cost in USD.
VEHICLES = {
    "general.passenger-car": ((2.855, 14.78), (6.7, 13.1, 19.7), 33557),
    "general.light-truck-suv": ((1.757, 17.01), (4.7, 14.0, 27.1), 49144),
}


def general() -> dict[str, Preset]:
    return {p.id: p for p in build_preset_catalog().presets("general")}


def test_the_general_pack_is_registered_and_loads() -> None:
    assert "general" in [info.name for info in build_preset_catalog().packs()]
    assert "general" in [root.name for root in registrations.PACKS.roots()]


def test_the_pack_has_exactly_the_presets_listed_here() -> None:
    assert set(general()) == set(VEHICLES)


@pytest.mark.parametrize("preset_id", sorted(VEHICLES))
def test_a_fitted_weibull_matches_the_research_note(preset_id: str) -> None:
    (shape, scale), _, _ = VEHICLES[preset_id]
    params = general()[preset_id].lifetime.params()
    assert params["shape"] == shape
    assert params["scale"] == Duration.from_years(Decimal(str(scale)))
    assert params["delay"] == Duration.from_years(Decimal(0))


@pytest.mark.parametrize("preset_id", sorted(VEHICLES))
def test_the_curve_passes_through_the_percentiles_read_from_the_survival_table(
    preset_id: str,
) -> None:
    _, percentiles, _ = VEHICLES[preset_id]
    lifetime = general()[preset_id].lifetime
    for probability, years in zip((0.1, 0.5, 0.9), percentiles, strict=True):
        cdf = lifetime.cdf(Duration.from_years(Decimal(str(years))))
        assert cdf == pytest.approx(probability, abs=0.01)


@pytest.mark.parametrize("preset_id", sorted(VEHICLES))
def test_the_percentiles_the_note_reads_are_the_ones_stored_as_fitted_from(preset_id: str) -> None:
    _, percentiles, _ = VEHICLES[preset_id]
    fitted = general()[preset_id].origin.fitted_from["lifetime"]
    stored = (fitted.p10, fitted.p50, fitted.p90)
    assert stored == tuple(Duration.from_years(Decimal(str(y))) for y in percentiles)


@pytest.mark.parametrize("preset_id", sorted(VEHICLES))
def test_a_vehicle_is_a_light_vehicle_with_a_dated_us_dollar_cost(preset_id: str) -> None:
    preset = general()[preset_id]
    assert preset.category == "light-vehicles"
    assert preset.renewal is Renewal.LIKE_NEW
    assert preset.cost.params()["value"] == Money(Decimal(VEHICLES[preset_id][2]), USD)
    assert preset.cost_as_of == date(2025, 12, 1)


@pytest.mark.parametrize("preset_id", sorted(VEHICLES))
def test_both_assumptions_are_labelled_estimates_and_each_has_its_own_source(
    preset_id: str,
) -> None:
    origin = general()[preset_id].origin
    assert set(origin.estimates) == {"lifetime", "cost"}
    assert sorted(tuple(s.covers) for s in origin.sources) == [("cost",), ("lifetime",)]


def test_the_whole_pack_forecasts_through_the_factory() -> None:
    catalog = build_preset_catalog()
    drafts = tuple(catalog.event_from(preset_id) for preset_id in sorted(general()))
    settings = ForecastSettings(
        start=date(2026, 1, 1), horizon=Duration.from_years(30), currency=USD
    )
    result = in_process_forecaster().forecast(PortfolioDraft(events=drafts), settings)
    assert result.per_period
    assert result.cumulative[-1].expected.amount > 0
