from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from capex_engine.base.values import Currency, Duration, Money
from capex_engine.forecast.domain.enums import Period, Step, View
from capex_engine.forecast.domain.settings import ForecastSettings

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
    assert s.tail_trim is None
    assert s.dated_money_points == 262_144
    assert s.dated_bin_days == 365.25 / 4


@pytest.mark.parametrize("points", [4.0, 2.5])
def test_inflation_points_must_be_a_whole_number(points: float) -> None:
    with pytest.raises(ValueError, match="inflation_points must be a whole number"):
        replace(make(), inflation_points=points)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "change",
    [
        {"horizon": Duration(Decimal(0))},
        {"start": date(9999, 6, 1), "horizon": Duration(Decimal(4380))},
        {"horizon": Duration(Decimal("1e12"))},
        {"views": frozenset()},
        {"money_step": Money(Decimal(0), USD)},
        {"money_step": Money(Decimal(1), Currency("EUR"))},
        {"tail_tolerance": 0.0},
        {"tail_tolerance": 1.0},
        {"inflation_points": 0},
        {"tail_trim": -1e-12},
        {"tail_trim": 1e-8},
        {"dated_money_points": 1},
        {"dated_money_points": 10**400},
        {"dated_money_points": (1 << 22) + 1},
        {"dated_bin_days": 0.0},
        {"dated_bin_days": 0.5},  # under one day, the time step
        {"time_step": Step.WEEK, "dated_bin_days": 6.0},
        {"dated_bin_days": -1.0},
        {"dated_bin_days": float("inf")},
        {"dated_bin_days": float("nan")},
    ],
)
def test_invalid_settings_are_rejected(change: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        replace(make(), **change)  # type: ignore[arg-type]


@pytest.mark.parametrize("trim", [0.0, 1e-12, 1e-9])
def test_valid_tail_trims_are_accepted(trim: float) -> None:
    assert replace(make(), tail_trim=trim).tail_trim == trim


def test_an_invalid_tail_trim_is_rejected_by_name() -> None:
    with pytest.raises(ValueError, match="tail_trim"):
        replace(make(), tail_trim=-1.0)


@pytest.mark.parametrize("points", [4.0, 2.5])
def test_dated_money_points_must_be_a_whole_number(points: float) -> None:
    with pytest.raises(ValueError, match="dated_money_points must be a whole number"):
        replace(make(), dated_money_points=points)  # type: ignore[arg-type]


def test_the_dated_pricing_settings_are_named_when_rejected() -> None:
    with pytest.raises(ValueError, match="dated_money_points"):
        replace(make(), dated_money_points=0)
    with pytest.raises(ValueError, match="dated_bin_days"):
        replace(make(), dated_bin_days=-1.0)


def test_a_horizon_ending_on_the_last_date_is_accepted() -> None:
    last = ForecastSettings(date(9999, 12, 30), Duration(Decimal("1.5")), USD)  # 2 whole days
    assert last.horizon.days == Decimal("1.5")
    with pytest.raises(ValueError, match="horizon runs past the last date"):
        ForecastSettings(date(9999, 12, 31), Duration(Decimal("1.5")), USD)
