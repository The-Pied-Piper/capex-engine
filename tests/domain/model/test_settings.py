from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from capex_engine.domain.model import (
    Currency,
    Duration,
    ForecastSettings,
    Money,
    Period,
    Step,
    View,
)

USD = Currency("USD")


def make() -> ForecastSettings:
    return ForecastSettings(date(2027, 1, 1), Duration.from_years(10), USD)


def test_defaults_match_the_architecture() -> None:
    s = make()
    assert s.report_period is Period.YEAR
    assert s.views == frozenset({View.PER_PERIOD, View.CUMULATIVE})
    assert s.time_step is Step.DAY
    assert s.money_step is None
    assert s.tail_tolerance == 1e-9
    assert s.inflation_points == 16


@pytest.mark.parametrize(
    "change",
    [
        {"horizon": Duration(Decimal(0))},
        {"views": frozenset()},
        {"money_step": Money(Decimal(0), USD)},
        {"money_step": Money(Decimal(1), Currency("EUR"))},
        {"tail_tolerance": 0.0},
        {"tail_tolerance": 1.0},
        {"inflation_points": 0},
    ],
)
def test_invalid_settings_are_rejected(change: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        replace(make(), **change)  # type: ignore[arg-type]
