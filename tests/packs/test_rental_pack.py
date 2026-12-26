"""The shipped rental and homeowner pack: it loads, and the numbers we derived are right.

The source check (tests/test_preset_sources.py) covers sources, estimate notes and fits. These
tests cover what it cannot: that a scale we solved for a borrowed shape really gives the
published average, and that the pack is registered.
"""

from __future__ import annotations

import math
import tomllib
from decimal import Decimal
from pathlib import Path

import pytest

from capex_engine import registrations
from capex_engine.domain.model import Duration, Preset, Renewal
from capex_engine.factory import build_preset_catalog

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
    assert [info.name for info in build_preset_catalog().packs()] == ["rental"]
    assert registrations.PACKS.roots()[0].name == "rental"
    assert len(rental()) > 0


def test_every_package_under_packs_is_in_the_packs_independent_contract() -> None:
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    contract = next(
        c for c in config["tool"]["importlinter"]["contracts"] if c["id"] == "packs-independent"
    )
    on_disk = {
        f"capex_engine.packs.{folder.name}"
        for folder in (ROOT / "src" / "capex_engine" / "packs").iterdir()
        if (folder / "__init__.py").is_file()
    }
    assert set(contract["modules"]) == on_disk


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
        ("rental.pipes-copper", 50),
        ("rental.pipes-pex", 40),
        ("rental.electrical-panel", 60),
        ("rental.clothes-washer-front-load", 13.4),
        ("rental.clothes-washer-top-load", 13.4),
        ("rental.clothes-dryer-electric", 14),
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
