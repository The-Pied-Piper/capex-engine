"""The limit of `dated_money_points` is the same on both sides and is itself accepted (#136)."""

from dataclasses import replace
from datetime import date

import pytest

from capex_engine.base.values import Currency, Duration
from capex_engine.compute.domain import dollars, requests
from capex_engine.forecast.domain import settings as forecast_settings
from tests.compute.support import settings as stage_settings

USD = Currency("USD")


def test_the_limit_is_the_portfolios_own_money_grid_on_both_sides() -> None:
    assert (
        forecast_settings.MAX_DATED_MONEY_POINTS
        == requests.MAX_DATED_MONEY_POINTS
        == dollars.MAX_MONEY_POINTS
    )


def test_the_limit_itself_and_two_points_are_accepted() -> None:
    limit = forecast_settings.MAX_DATED_MONEY_POINTS
    for points in (2, limit):
        given = forecast_settings.ForecastSettings(
            date(2030, 1, 1), Duration.from_years(1), USD, dated_money_points=points
        )
        assert given.dated_money_points == points
        assert replace(stage_settings(), dated_money_points=points).dated_money_points == points
    with pytest.raises(ValueError, match="dated_money_points"):
        replace(stage_settings(), dated_money_points=limit + 1)
