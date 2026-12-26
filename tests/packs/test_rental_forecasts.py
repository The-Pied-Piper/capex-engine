"""Every rental preset runs through `event_from` and `build_forecaster()` and gives sane numbers.

The goal is to catch a unit error (months read as years, a cost off by a factor of ten) or a
bad fit before a user sees it. Each preset is forecast alone, with quantity and current age
filled in, over a 10-year horizon.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from capex_engine.application.inputs import EventDraft, PortfolioDraft
from capex_engine.distributions.dirac.model import Dirac
from capex_engine.domain.model import (
    Currency,
    DistributionFamily,
    Duration,
    ForecastSettings,
    Money,
)
from capex_engine.factory import build_families, build_forecaster, build_preset_catalog

USD = Currency("USD")
QUANTITY = 2
AGE_YEARS = 5
SETTINGS = ForecastSettings(
    start=date(2027, 1, 1), horizon=Duration.from_years(10), currency=USD
)  # yearly periods, 2% economy inflation and no category offset from the factory defaults

# The expected spend over the 10 years for 2 units already 5 years old, in dollars, as
# (lowest, highest) we accept. Each preset's range is about 25% below and 33% above what the
# engine gave when the pack shipped (rounded outward): wide enough for a refinement of the
# numerics, far too narrow for a unit error (a factor of 10 or 12) or a cost typed with a slip.
EXPECTED_SPEND_RANGE: dict[str, tuple[int, int]] = {
    "rental.water-heater-gas-storage": (1300, 2400),
    "rental.water-heater-electric-storage": (970, 1800),
    "rental.water-heater-heat-pump": (1600, 3000),
    "rental.water-heater-gas-tankless": (1200, 2300),
    "rental.dishwasher": (530, 960),
    "rental.clothes-washer-front-load": (1300, 2500),
    "rental.clothes-washer-top-load": (880, 1600),
    "rental.clothes-dryer-electric": (820, 1500),
    "rental.refrigerator-top-freezer": (900, 1700),
    "rental.refrigerator-side-by-side": (1300, 2500),
    "rental.refrigerator-bottom-freezer": (1100, 2000),
    "rental.freezer-chest": (430, 770),
    "rental.range-gas": (1200, 2200),
    "rental.range-electric": (530, 950),
    "rental.roof-asphalt-shingle-hail-states": (16000, 31000),
    "rental.roof-asphalt-shingle-nv-az-ut": (8700, 16000),
    "rental.windows-vinyl-whole-house": (2500, 4500),
    "rental.siding-vinyl": (8400, 15000),
    "rental.carpet": (3000, 5400),
    "rental.paint-exterior": (10000, 19000),
    "rental.paint-interior": (13000, 25000),
}

# The largest misfit each fitted lifetime may have: a little above what it has today. The pack
# as a whole is held to 0.05 by tests/test_preset_sources.py; these are the tighter, stated bounds.
MAX_MISFIT: dict[str, float] = {
    "rental.carpet": 0.02,
    "rental.paint-exterior": 0.045,
    "rental.paint-interior": 0.02,
}

PRESET_IDS = [p.id for p in build_preset_catalog().presets("rental")]


def with_quantity_and_age(draft: EventDraft) -> EventDraft:
    """Presets leave `quantity` and `current_age` empty; the caller fills them in."""
    return EventDraft(
        id=draft.id,
        name=draft.name,
        lifetime=draft.lifetime,
        cost=draft.cost,
        cost_as_of=draft.cost_as_of,
        current_age=Dirac(Duration.from_years(AGE_YEARS)),
        quantity=QUANTITY,
        renewal=draft.renewal,
        category=draft.category,
        origin=draft.origin,
    )


def test_every_preset_has_a_stated_range_and_every_range_a_preset() -> None:
    assert sorted(EXPECTED_SPEND_RANGE) == sorted(PRESET_IDS)


@pytest.mark.parametrize("preset_id", PRESET_IDS)
def test_a_preset_forecasts_over_ten_years_with_a_plausible_spend(preset_id: str) -> None:
    draft = with_quantity_and_age(build_preset_catalog().event_from(preset_id))
    forecast = build_forecaster().forecast(PortfolioDraft((draft,)), SETTINGS)

    assert len(forecast.per_period) == 10
    assert len(forecast.cumulative) == 10
    spend = sum(period.expected.amount for period in forecast.per_period)
    assert abs(spend - forecast.cumulative[-1].expected.amount) < Decimal("0.5")
    low, high = EXPECTED_SPEND_RANGE[preset_id]
    assert low <= spend <= high, f"{preset_id}: expected spend {spend:.0f} is outside {low}-{high}"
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
    family: DistributionFamily[Duration] = build_families().get(preset.lifetime.family)
    fit = family.fit_quantiles(quantiles)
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
