"""Every rental preset runs through `event_from` and the forecast service and gives sane numbers.

The goal is to catch a unit error (months read as years, a cost off by a factor of ten) or a
bad fit before a user sees it. Each preset is forecast alone, with quantity and current age
filled in, over a 10-year horizon.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from capex_engine.base.distribution import Distribution
from capex_engine.base.lookup import build_distribution
from capex_engine.base.values import Currency, Duration, Money
from capex_engine.composition.forecast_factory import (
    build_distribution_catalog,
    build_preset_catalog,
)
from capex_engine.forecast.application.inputs import EventDraft, PortfolioDraft
from capex_engine.forecast.domain.settings import ForecastSettings
from tests.forecast_support import in_process_forecaster

USD = Currency("USD")
QUANTITY = 2
AGE_YEARS = 5
SETTINGS = ForecastSettings(
    start=date(2027, 1, 1), horizon=Duration.from_years(10), currency=USD
)  # yearly periods, 2% economy inflation and no category offset from the factory defaults

# The expected spend in dollars for 2 units already 5 years old, as the (lowest, highest) we
# accept for years 1 to 5 and then for years 6 to 10. Each range runs from 25% or a little more
# below to 33% or a little more above what the engine gave when the pack shipped (rounded
# outward): wide enough for a refinement of the numerics, too narrow for a cost off by a factor
# of 10 or a lifetime scale read in the wrong unit. Two blocks catch a lifetime that moves spend
# from one half of the horizon to the other.
EXPECTED_SPEND_RANGE: dict[str, tuple[tuple[int, int], tuple[int, int]]] = {
    "rental.hvac-central-ac": ((1300, 2400), (2200, 4000)),
    "rental.hvac-heat-pump": ((2700, 4900), (4200, 7500)),
    "rental.hvac-gas-furnace": ((620, 1200), (1100, 2100)),
    "rental.water-heater-gas-storage": ((570, 1100), (770, 1400)),
    "rental.water-heater-electric-storage": ((420, 760), (540, 970)),
    "rental.water-heater-heat-pump": ((720, 1300), (930, 1700)),
    "rental.water-heater-gas-tankless": ((510, 920), (760, 1400)),
    "rental.dishwasher": ((220, 400), (310, 560)),
    "rental.clothes-washer-front-load": ((590, 1100), (800, 1500)),
    "rental.clothes-washer-top-load": ((370, 680), (500, 900)),
    "rental.clothes-dryer-electric": ((340, 620), (470, 850)),
    "rental.refrigerator-top-freezer": ((410, 750), (480, 860)),
    "rental.refrigerator-side-by-side": ((630, 1200), (730, 1300)),
    "rental.refrigerator-bottom-freezer": ((510, 920), (590, 1100)),
    "rental.freezer-chest": ((160, 300), (260, 470)),
    "rental.range-gas": ((170, 320), (1000, 1900)),
    "rental.range-electric": ((34, 62), (490, 880)),
    "rental.cooktop-gas": ((87, 160), (520, 930)),
    "rental.oven-gas": ((170, 320), (1000, 1900)),
    "rental.cooktop-electric": ((27, 50), (390, 710)),
    "rental.oven-electric": ((34, 62), (490, 880)),
    "rental.freezer-upright": ((200, 370), (320, 570)),
    "rental.water-heater-electric-tankless": ((140, 260), (210, 380)),
    "rental.clothes-dryer-gas": ((420, 760), (580, 1100)),
    "rental.roof-asphalt-shingle-hail-states": ((6700, 13000), (10000, 18000)),
    "rental.roof-asphalt-shingle-nv-az-ut": ((3200, 5900), (5500, 9800)),
    "rental.windows-vinyl-whole-house": ((740, 1400), (1700, 3200)),
    "rental.siding-vinyl": ((3400, 6200), (5000, 8900)),
    "rental.carpet": ((2700, 5000), (270, 490)),
    "rental.garage-door": ((0, 1), (17, 32)),
    "rental.paint-exterior": ((5500, 9800), (5100, 9200)),
    "rental.paint-interior": ((6000, 11000), (7800, 14000)),
}

# The largest misfit each fitted lifetime may have: a little above what it has today. The pack
# as a whole is held to 0.05 by tests/test_preset_sources.py; these are the tighter, stated bounds.
MAX_MISFIT: dict[str, float] = {
    "rental.carpet": 0.02,
    "rental.garage-door": 0.012,
    "rental.paint-exterior": 0.045,
    "rental.paint-interior": 0.02,
}

PRESET_IDS = [p.id for p in build_preset_catalog().presets("rental")]


def dirac(value: Duration) -> Distribution[Duration]:
    return build_distribution("dirac", {"value": value})


def with_quantity_and_age(draft: EventDraft) -> EventDraft:
    """Presets leave `quantity` and `current_age` empty; the caller fills them in."""
    return replace(draft, current_age=dirac(Duration.from_years(AGE_YEARS)), quantity=QUANTITY)


def test_every_preset_has_a_stated_range_and_every_range_a_preset() -> None:
    assert sorted(EXPECTED_SPEND_RANGE) == sorted(PRESET_IDS)


@pytest.mark.parametrize("preset_id", PRESET_IDS)
def test_a_preset_forecasts_over_ten_years_with_a_plausible_spend(preset_id: str) -> None:
    draft = with_quantity_and_age(build_preset_catalog().event_from(preset_id))
    forecast = in_process_forecaster().forecast(PortfolioDraft((draft,)), SETTINGS)

    assert len(forecast.per_period) == 10
    assert len(forecast.cumulative) == 10
    spends = [period.expected.amount for period in forecast.per_period]
    assert abs(sum(spends) - forecast.cumulative[-1].expected.amount) < Decimal("0.5")
    for years, spend, (low, high) in zip(
        ("1-5", "6-10"),
        (sum(spends[:5]), sum(spends[5:])),
        EXPECTED_SPEND_RANGE[preset_id],
        strict=True,
    ):
        assert low <= spend <= high, f"{preset_id}: years {years}: {spend:.0f} not in {low}-{high}"
    # The risk levels are queries on the result, and rise with the level.
    final = forecast.cumulative[-1]
    p50, p90, p95 = (final.quantile(p).amount for p in (0.5, 0.9, 0.95))
    assert 0 <= p50 <= p90 <= p95


def fitted_presets() -> list[Any]:
    return [p for p in build_preset_catalog().presets("rental") if p.origin.fitted_from]


def test_every_fitted_preset_has_a_stated_misfit_bound() -> None:
    assert sorted(p.id for p in fitted_presets()) == sorted(MAX_MISFIT)


@pytest.mark.parametrize("preset_id", sorted(MAX_MISFIT))
def test_a_fitted_lifetime_stays_close_to_its_published_percentiles(preset_id: str) -> None:
    preset = next(p for p in fitted_presets() if p.id == preset_id)
    quantiles = preset.origin.fitted_from["lifetime"]
    fit = build_distribution_catalog().fit(preset.lifetime.family, quantiles)
    assert fit is not None
    assert fit.misfit <= MAX_MISFIT[preset_id]


def test_a_cost_is_in_dollars_of_the_year_the_source_names() -> None:
    """A cost never reads as another currency, and `cost_as_of` is 1 January of a recent year."""
    for preset in build_preset_catalog().presets("rental"):
        cost = preset.cost.params()["value"]
        assert isinstance(cost, Money)
        assert cost.currency == USD
        assert preset.cost_as_of.month == preset.cost_as_of.day == 1
        assert 2015 <= preset.cost_as_of.year <= 2026
