"""Two worked examples of the rental and homeowner pack, stored as golden files.

The walk-through is docs/rental-examples.md. A golden file holds the reserve the example gave
when it was written. The test compares within a tolerance, so a change to the model that moves
an example fails here and has to be accepted on purpose: run

    CAPEX_UPDATE_GOLDEN=1 uv run --extra dev --locked python -m pytest -n 0 \
        tests/packs/test_rental_examples.py

read the diff of `tests/packs/golden/`, and commit it with the change that caused it.
"""

from __future__ import annotations

import json
import os
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from capex_engine.application.inputs import EventDraft, PortfolioDraft
from capex_engine.domain.model import (
    Currency,
    Distribution,
    DistributionFamily,
    Duration,
    ForecastSettings,
    Money,
    ReserveForecast,
)
from capex_engine.factory import build_families, build_forecaster, build_preset_catalog

USD = Currency("USD")
SETTINGS = ForecastSettings(start=date(2027, 1, 1), horizon=Duration.from_years(10), currency=USD)
GOLDEN = Path(__file__).parent / "golden"
LEVELS = (("p50", 0.5), ("p90", 0.9), ("p95", 0.95))
ABS_TOLERANCE = 1.0
REL_TOLERANCE = 1e-3
"""A golden dollar figure may differ by a dollar or 0.1%, whichever is larger."""


def years(n: int) -> Distribution[Duration]:
    """An age of exactly `n` years, built through the family registry like any caller does."""
    ages: DistributionFamily[Duration] = build_families().get("dirac")
    return ages.from_params({"value": Duration.from_years(n)})


def dollars(amount: int) -> Distribution[Money]:
    """A cost of exactly `amount` dollars."""
    costs: DistributionFamily[Money] = build_families().get("dirac")
    return costs.from_params({"value": Money(Decimal(amount), USD)})


def preset(preset_id: str, event_id: str, age: int, **edits: Any) -> EventDraft:
    """A draft from a preset, given the caller's own id and age. `edits` change any other field."""
    draft = build_preset_catalog().event_from(preset_id)
    return replace(draft, id=event_id, current_age=years(age), **edits)


def landlord() -> PortfolioDraft:
    """Two rental units: a 2004 unit with worn parts and a 2016 duplex, plus a shared fence."""
    unit_a = [
        preset("rental.roof-asphalt-shingle-hail-states", "unit-a.roof", age=19),
        preset("rental.water-heater-gas-storage", "unit-a.water-heater", age=11),
        preset("rental.dishwasher", "unit-a.dishwasher", age=9),
        preset("rental.refrigerator-top-freezer", "unit-a.refrigerator", age=12),
        preset("rental.carpet", "unit-a.carpet", age=6),
        preset("rental.paint-interior", "unit-a.paint", age=5),
    ]
    unit_b = [
        preset("rental.roof-asphalt-shingle-hail-states", "unit-b.roof", age=10),
        # A duplex: one electric water heater per side, so quantity 2.
        preset("rental.water-heater-electric-storage", "unit-b.water-heater", age=4, quantity=2),
        # The dishwasher was bought for 1,150 (a better model): the cost is the landlord's own.
        preset(
            "rental.dishwasher",
            "unit-b.dishwasher",
            age=3,
            cost=dollars(1150),
            cost_as_of=date(2024, 3, 1),
        ),
        preset("rental.clothes-washer-front-load", "unit-b.washer", age=3, quantity=2),
        preset("rental.carpet", "unit-b.carpet", age=2),
    ]
    # The `general` pack has no presets yet, so the shared wooden fence is entered by hand with
    # the same shape of data a preset has: a Weibull lifetime (an assumption, not a source).
    weibull: DistributionFamily[Duration] = build_families().get("weibull")
    fence = EventDraft(
        id="shared.fence",
        name="Wooden fence around both units",
        lifetime=weibull.from_params(
            {"shape": 3.0, "scale": Duration.from_years(20), "delay": Duration.from_years(0)}
        ),
        cost=dollars(6000),
        cost_as_of=date(2026, 1, 1),
        current_age=years(8),
    )
    return PortfolioDraft((*unit_a, *unit_b, fence))


def owner_occupied() -> PortfolioDraft:
    """A house built in 2004 and lived in by its owner."""
    return PortfolioDraft(
        (
            # A contractor quoted 19,500 for the roof in October 2026: replace the preset's cost.
            preset(
                "rental.roof-asphalt-shingle-hail-states",
                "roof",
                age=17,
                cost=dollars(19500),
                cost_as_of=date(2026, 10, 1),
            ),
            preset("rental.windows-vinyl-whole-house", "windows", age=22),
            preset("rental.siding-vinyl", "siding", age=22),
            preset("rental.paint-exterior", "exterior-paint", age=4),
            preset("rental.water-heater-heat-pump", "water-heater", age=3),
            preset("rental.dishwasher", "dishwasher", age=7),
            # A kitchen refrigerator and a second one in the garage, both about 5 years old.
            preset("rental.refrigerator-side-by-side", "refrigerators", age=5, quantity=2),
            preset("rental.clothes-washer-top-load", "washer", age=9),
            preset("rental.clothes-dryer-electric", "dryer", age=9),
            preset("rental.range-gas", "range", age=14),
            preset("rental.carpet", "carpet", age=6, quantity=2),
        )
    )


def summarise(forecast: ReserveForecast) -> dict[str, Any]:
    """The numbers a reader of the walk-through sees: each year's P50, P90 and P95 and mean."""

    def rows(periods: Any) -> list[dict[str, Any]]:
        return [
            {
                "year": period.end.year,
                **{name: round(float(period.quantile(p).amount), 2) for name, p in LEVELS},
                "expected": round(float(period.expected.amount), 2),
            }
            for period in periods
        ]

    return {
        "per_year": rows(forecast.per_period),
        "cumulative": rows(forecast.cumulative),
        "expected_by_event": {
            event_id: round(float(amount.amount), 2)
            for event_id, amount in forecast.cumulative[-1].drivers.items()
        },
    }


def assert_matches(actual: Any, expected: Any, where: str = "") -> None:
    if isinstance(expected, dict):
        assert isinstance(actual, dict) and actual.keys() == expected.keys(), where
        for key in expected:
            assert_matches(actual[key], expected[key], f"{where}/{key}")
    elif isinstance(expected, list):
        assert isinstance(actual, list) and len(actual) == len(expected), where
        for i, (a, e) in enumerate(zip(actual, expected, strict=True)):
            assert_matches(a, e, f"{where}[{i}]")
    elif isinstance(expected, float):
        assert actual == pytest.approx(expected, rel=REL_TOLERANCE, abs=ABS_TOLERANCE), where
    else:
        assert actual == expected, where


def check_golden(name: str, forecast: ReserveForecast) -> None:
    actual = summarise(forecast)
    path = GOLDEN / f"{name}.json"
    if os.environ.get("CAPEX_UPDATE_GOLDEN") == "1":
        path.write_text(json.dumps(actual, indent=2) + "\n", encoding="utf-8")
    assert_matches(actual, json.loads(path.read_text(encoding="utf-8")))


def test_the_landlord_example_matches_its_golden_file() -> None:
    check_golden("landlord", build_forecaster().forecast(landlord(), SETTINGS))


def test_the_owner_occupied_example_matches_its_golden_file() -> None:
    check_golden("owner_occupied", build_forecaster().forecast(owner_occupied(), SETTINGS))


def test_editing_a_draft_leaves_the_preset_and_changes_the_forecast() -> None:
    """The edit is on the caller's copy: the catalog still gives the preset's own cost."""
    catalog = build_preset_catalog()
    original = catalog.event_from("rental.roof-asphalt-shingle-hail-states")
    quoted = replace(original, cost=dollars(19500))
    assert catalog.event_from("rental.roof-asphalt-shingle-hail-states").cost == original.cost
    assert quoted.cost != original.cost

    forecaster = build_forecaster()
    old_age = years(17)
    base = forecaster.forecast(
        PortfolioDraft((replace(original, current_age=old_age),)), SETTINGS
    ).cumulative[-1]
    edited = forecaster.forecast(
        PortfolioDraft((replace(quoted, current_age=old_age),)), SETTINGS
    ).cumulative[-1]
    assert edited.expected > base.expected
    older = forecaster.forecast(
        PortfolioDraft((replace(original, current_age=years(25)),)), SETTINGS
    ).cumulative[-1]
    assert older.expected > base.expected


def test_a_golden_comparison_catches_a_moved_figure() -> None:
    expected = {"p90": 1000.0}
    assert_matches({"p90": 1000.5}, expected)
    with pytest.raises(AssertionError):
        assert_matches({"p90": 1100.0}, expected)
