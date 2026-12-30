"""The shipped rental and homeowner pack: it loads, and the numbers we derived are right.

The source check (tests/test_preset_sources.py) covers sources, estimate notes and fits. These
tests cover what it cannot: that a scale we solved for a borrowed shape really gives the
published average, and that the pack is registered.
"""

from __future__ import annotations

import math
import tomllib
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from capex_engine.base.values import Currency, Duration, Money
from capex_engine.composition import forecast_registrations as registrations
from capex_engine.composition.forecast_factory import build_preset_catalog
from capex_engine.forecast.domain.enums import Renewal
from capex_engine.forecast.domain.presets import Preset

ROOT = Path(__file__).parents[2]


def rental() -> dict[str, Preset]:
    return {p.id: p for p in build_preset_catalog().presets("rental")}


def weibull_mean(preset: Preset) -> float:
    """Mean life in years of a Weibull preset: delay + scale * Gamma(1 + 1/shape)."""
    params = preset.lifetime.params()
    shape, scale, delay = params["shape"], params["scale"], params["delay"]
    assert isinstance(shape, float)
    assert isinstance(scale, Duration)
    assert isinstance(delay, Duration)
    years = (float(scale.days) * math.gamma(1 + 1 / shape) + float(delay.days)) / 365.25
    return years


def test_the_rental_pack_is_registered_and_loads() -> None:
    assert "rental" in [info.name for info in build_preset_catalog().packs()]
    assert "rental" in [root.name for root in registrations.PACKS.roots()]
    assert len(rental()) > 0


def test_the_packs_independent_contract_covers_every_pack_by_wildcard() -> None:
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    contract = next(
        c for c in config["tool"]["importlinter"]["contracts"] if c["id"] == "packs-independent"
    )
    assert contract["modules"] == ["capex_engine.packs.*"]


def test_every_preset_is_in_one_category_with_like_new_renewal() -> None:
    for preset in rental().values():
        assert preset.id.startswith("rental.")
        assert preset.category == "residential-building"
        assert preset.renewal is Renewal.LIKE_NEW


def test_names_are_neutral_between_landlords_and_homeowners() -> None:
    for preset in rental().values():
        assert "landlord" not in preset.name.lower()
        assert "tenant" not in preset.name.lower()


@pytest.mark.parametrize(
    "preset_id, average",
    [
        ("rental.roof-asphalt-shingle-hail-states", 15),
        ("rental.roof-asphalt-shingle-nv-az-ut", 22),
        ("rental.siding-vinyl", 25),
        ("rental.clothes-washer-front-load", 13.4),
        ("rental.clothes-washer-top-load", 13.4),
        ("rental.clothes-dryer-electric", 14),
        ("rental.clothes-dryer-gas", 14),
    ],
)
def test_a_borrowed_shape_gives_the_published_average(preset_id: str, average: float) -> None:
    """Form (d): the scale was solved so the mean equals the single published average."""
    preset = rental()[preset_id]
    assert "lifetime" in preset.origin.estimates
    assert weibull_mean(preset) == pytest.approx(average, rel=0.005)


def test_windows_pass_through_the_published_quartiles() -> None:
    """Form (c): the Swiss P25 26 and P75 48 years fix the Weibull."""
    windows = rental()["rental.windows-vinyl-whole-house"].lifetime
    assert windows.cdf(Duration.from_years(Decimal(26))) == pytest.approx(0.25, abs=0.002)
    assert windows.cdf(Duration.from_years(Decimal(48))) == pytest.approx(0.75, abs=0.002)
    assert "lifetime" not in rental()["rental.windows-vinyl-whole-house"].origin.estimates


def test_the_garage_door_passes_through_the_opinion_range_read_as_p10_p50_p90() -> None:
    """InterNACHI's 20 to 25 years: P10 20, P50 22.5, P90 25 (our reading, labelled an estimate)."""
    preset = rental()["rental.garage-door"]
    for years, share in ((20, 0.1), (22.5, 0.5), (25, 0.9)):
        cdf = preset.lifetime.cdf(Duration.from_years(Decimal(str(years))))
        assert cdf == pytest.approx(share, abs=0.07)  # a Weibull cannot match all three exactly
    assert preset.origin.fitted_from["lifetime"].p10 == Duration.from_years(Decimal(20))
    assert preset.origin.fitted_from["lifetime"].p50 == Duration.from_years(Decimal("22.5"))
    assert preset.origin.fitted_from["lifetime"].p90 == Duration.from_years(Decimal(25))
    assert "cost" not in preset.origin.estimates


def test_the_garage_door_name_says_the_opener_is_not_in_the_cost() -> None:
    """The cost is a job that reuses the existing opener, so the name must say so."""
    assert "opener not included" in rental()["rental.garage-door"].name


def test_a_published_weibull_is_stored_as_printed() -> None:
    dishwasher = rental()["rental.dishwasher"].lifetime.params()
    assert dishwasher["shape"] == 1.8
    assert dishwasher["scale"] == Duration.from_years(Decimal("15.9"))
    assert dishwasher["delay"] == Duration.from_years(Decimal(1))
    assert not rental()["rental.dishwasher"].origin.estimates


def test_life_and_cost_sources_are_both_named_where_they_differ() -> None:
    windows = rental()["rental.windows-vinyl-whole-house"].origin.sources
    assert {name for source in windows for name in source.covers} == {"lifetime", "cost"}
    assert len(windows) == 2


# Every preset's printed numbers, written out again from the research notes, so a typing slip in
# the YAML fails here. (Weibull shape, scale in years, delay in years) and cost in USD.
PRINTED = {
    "rental.hvac-central-ac": ((2.094, 21.49, 0), 5320),
    "rental.hvac-heat-pump": ((2, 15.88, 1), 6880),
    "rental.hvac-gas-furnace": ((2.218, 26.68, 0), 4130),
    "rental.water-heater-gas-storage": ((1.76, 15.1, 1), 1215),
    "rental.water-heater-electric-storage": ((1.57, 15.7, 1), 905),
    "rental.water-heater-heat-pump": ((1.57, 15.7, 1), 1550),
    "rental.water-heater-gas-tankless": ((1.76, 21.3, 1), 1890),
    "rental.dishwasher": ((1.8, 15.9, 1), 520),
    "rental.refrigerator-top-freezer": ((1.28, 10.26, 5.13), 750),
    "rental.refrigerator-side-by-side": ((1.28, 10.26, 5.13), 1130),
    "rental.refrigerator-bottom-freezer": ((1.28, 10.26, 5.13), 920),
    "rental.freezer-chest": ((1.83, 21.96, 1), 680),
    "rental.range-gas": ((5.73, 14.56, 0), 920),
    "rental.range-electric": ((6.99, 16.88, 0), 770),
    "rental.cooktop-gas": ((5.73, 14.56, 0), 460),
    "rental.oven-gas": ((5.73, 14.56, 0), 920),
    "rental.cooktop-electric": ((6.99, 16.88, 0), 620),
    "rental.oven-electric": ((6.99, 16.88, 0), 770),
    "rental.freezer-upright": ((1.83, 21.96, 1), 830),
    "rental.water-heater-electric-tankless": ((1.76, 21.3, 1), 520),
}
COSTS = {
    "rental.clothes-washer-front-load": 1130,
    "rental.clothes-washer-top-load": 715,
    "rental.clothes-dryer-electric": 710,
    "rental.clothes-dryer-gas": 870,
    "rental.garage-door": 4672,
    "rental.roof-asphalt-shingle-hail-states": 17631,
    "rental.roof-asphalt-shingle-nv-az-ut": 17631,
    "rental.windows-vinyl-whole-house": 22073,
    "rental.siding-vinyl": 17950,
    "rental.carpet": 1780,
    "rental.paint-exterior": 5500,
    "rental.paint-interior": 8000,
}


@pytest.mark.parametrize("preset_id", sorted(PRINTED))
def test_a_printed_weibull_matches_the_research_notes(preset_id: str) -> None:
    (shape, scale, delay), _ = PRINTED[preset_id]
    preset = rental()[preset_id]
    params = preset.lifetime.params()
    assert params["shape"] == shape
    assert params["scale"] == Duration.from_years(Decimal(str(scale)))
    assert params["delay"] == Duration.from_years(Decimal(str(delay)))


@pytest.mark.parametrize("preset_id", sorted({**{k: v[1] for k, v in PRINTED.items()}, **COSTS}))
def test_every_cost_matches_the_research_notes(preset_id: str) -> None:
    expected = {**{k: v[1] for k, v in PRINTED.items()}, **COSTS}[preset_id]
    assert rental()[preset_id].cost.params()["value"].amount == Decimal(expected)  # type: ignore[union-attr]


def test_the_pack_has_exactly_the_presets_listed_here() -> None:
    listed = set(PRINTED) | set(COSTS)
    assert set(rental()) == listed


# Form (d) and (c) presets: the shape (and delay) that was borrowed or solved. The mean test above
# cannot see a wrong shape, because Gamma(1 + 1/shape) is nearly flat from about 1.7 to 3.
SHAPES = {
    "rental.clothes-washer-front-load": (1.8, 1),
    "rental.clothes-washer-top-load": (1.8, 1),
    "rental.clothes-dryer-electric": (1.8, 1),
    "rental.clothes-dryer-gas": (1.8, 1),
    "rental.roof-asphalt-shingle-hail-states": (2.04, 0),
    "rental.roof-asphalt-shingle-nv-az-ut": (2.04, 0),
    "rental.siding-vinyl": (1.68, 0),
    "rental.windows-vinyl-whole-house": (2.565, 0),
}
LIFETIME_ESTIMATES = {
    "rental.clothes-washer-front-load",
    "rental.clothes-washer-top-load",
    "rental.clothes-dryer-electric",
    "rental.clothes-dryer-gas",
    "rental.garage-door",
    "rental.roof-asphalt-shingle-hail-states",
    "rental.roof-asphalt-shingle-nv-az-ut",
    "rental.siding-vinyl",
    "rental.carpet",
    "rental.paint-exterior",
    "rental.paint-interior",
}
COST_ESTIMATES = {
    "rental.water-heater-gas-storage",
    "rental.water-heater-electric-storage",
    "rental.water-heater-heat-pump",
    "rental.water-heater-gas-tankless",
    "rental.roof-asphalt-shingle-hail-states",
    "rental.roof-asphalt-shingle-nv-az-ut",
    "rental.windows-vinyl-whole-house",
    "rental.siding-vinyl",
    "rental.carpet",
    "rental.paint-exterior",
    "rental.paint-interior",
}
COST_YEARS = {
    "rental.roof-asphalt-shingle-hail-states": 2025,
    "rental.roof-asphalt-shingle-nv-az-ut": 2025,
    "rental.windows-vinyl-whole-house": 2025,
    "rental.siding-vinyl": 2025,
    "rental.carpet": 2025,
    "rental.garage-door": 2025,
    "rental.paint-exterior": 2026,
    "rental.paint-interior": 2026,
}  # every other preset's cost is in 2022 dollars (EIA)


@pytest.mark.parametrize("preset_id", sorted(SHAPES))
def test_a_borrowed_or_solved_shape_is_the_one_named_in_the_note(preset_id: str) -> None:
    shape, delay = SHAPES[preset_id]
    params = rental()[preset_id].lifetime.params()
    assert params["shape"] == shape
    assert params["delay"] == Duration.from_years(Decimal(delay))


def test_estimates_are_labelled_on_exactly_the_assumptions_that_need_one() -> None:
    for preset_id, preset in rental().items():
        estimates = set(preset.origin.estimates)
        assert ("lifetime" in estimates) == (preset_id in LIFETIME_ESTIMATES), preset_id
        assert ("cost" in estimates) == (preset_id in COST_ESTIMATES), preset_id


def test_every_cost_is_in_us_dollars_and_dated_to_its_source_year() -> None:
    expected = {**{k: v[1] for k, v in PRINTED.items()}, **COSTS}
    for preset_id, preset in rental().items():
        assert preset.cost.params()["value"] == Money(Decimal(expected[preset_id]), Currency("USD"))
        year = COST_YEARS.get(preset_id, 2022)
        assert preset.cost_as_of == date(year, 1, 1), preset_id


SEPARATE_COST_SOURCE = {
    "rental.hvac-central-ac",
    "rental.hvac-gas-furnace",
    "rental.clothes-washer-front-load",
    "rental.clothes-washer-top-load",
    "rental.clothes-dryer-electric",
    "rental.clothes-dryer-gas",
    "rental.freezer-upright",
    "rental.water-heater-electric-tankless",
    "rental.water-heater-heat-pump",
    "rental.windows-vinyl-whole-house",
    "rental.siding-vinyl",
    "rental.carpet",
    "rental.garage-door",
    "rental.paint-exterior",
    "rental.paint-interior",
}
"""Presets whose cost comes from a different page or document than the lifetime. The roofs list
Verisk once for both, so they are not here."""


def test_the_presets_with_a_cost_only_source_are_the_ones_listed() -> None:
    cost_only = {
        preset_id
        for preset_id, preset in rental().items()
        if any(source.covers == ("cost",) for source in preset.origin.sources)
    }
    assert cost_only == SEPARATE_COST_SOURCE
