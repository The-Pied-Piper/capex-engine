"""The assembly: the forecast is built and validated from the stage 2 results."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from capex_engine.base.values import Currency, Duration, Money
from capex_engine.forecast.domain.assembly import assemble
from capex_engine.forecast.domain.work_units import (
    Stage2Result,
    Stage2Unit,
    WorkMoneyGrid,
    WorkPeriodTable,
    WorkReportPeriod,
    WorkSettings,
    WorkTimeStep,
    WorkView,
)

USD = Currency("USD")
SETTINGS = WorkSettings(
    start=date(2030, 1, 1),
    horizon=Duration.from_years(2),
    currency=USD,
    report_period=WorkReportPeriod.YEAR,
    views=frozenset(WorkView),
    time_step=WorkTimeStep.DAY,
    money_step=None,
    tail_tolerance=1e-9,
    inflation_points=1,
    dated_money_points=262_144,
    dated_bin_days=91.3125,
)


def unit(view: WorkView, period: int) -> Stage2Unit:
    return Stage2Unit(SETTINGS, WorkMoneyGrid(1.0, 10), 1, period, view, ())


def usd(amount: int) -> Money:
    return Money(Decimal(amount), USD)


def table(expected: int) -> WorkPeriodTable:
    return WorkPeriodTable(
        date(2030, 1, 1),
        date(2030, 12, 31),
        ((0.0, usd(0)), (0.5, usd(expected)), (1.0, usd(2 * expected))),
        usd(expected),
        (("a", usd(expected)),),
    )


def test_each_result_goes_to_the_series_of_its_view_in_the_order_given() -> None:
    units = [
        unit(WorkView.PER_PERIOD, 0),
        unit(WorkView.PER_PERIOD, 1),
        unit(WorkView.CUMULATIVE, 0),
        unit(WorkView.CUMULATIVE, 1),
    ]
    results = [Stage2Result(table(n)) for n in (10, 20, 30, 40)]
    forecast = assemble(units, results)
    assert [p.expected for p in forecast.per_period] == [usd(10), usd(20)]
    assert [p.expected for p in forecast.cumulative] == [usd(30), usd(40)]
    assert forecast.per_period[0].drivers == {"a": usd(10)}
    assert forecast.per_period[0].quantile(0.5) == usd(10)


def test_a_series_nobody_asked_for_is_empty() -> None:
    forecast = assemble([unit(WorkView.CUMULATIVE, 0)], [Stage2Result(table(5))])
    assert forecast.per_period == ()
    assert len(forecast.cumulative) == 1


def test_a_failed_result_stops_the_assembly_with_its_reason() -> None:
    with pytest.raises(ValueError, match="grid too big"):
        assemble([unit(WorkView.PER_PERIOD, 0)], [Stage2Result(error="grid too big")])


def test_a_result_with_neither_table_nor_reason_is_refused() -> None:
    with pytest.raises(ValueError, match="no table"):
        assemble([unit(WorkView.PER_PERIOD, 0)], [Stage2Result()])


def test_a_different_number_of_results_is_refused() -> None:
    with pytest.raises(ValueError, match="its result"):
        assemble([unit(WorkView.PER_PERIOD, 0)], [])


def test_a_table_the_forecast_model_rejects_is_refused() -> None:
    bad = WorkPeriodTable(
        date(2030, 1, 1), date(2030, 12, 31), ((0.0, usd(5)), (1.0, usd(1))), usd(3), ()
    )
    with pytest.raises(ValueError, match="must not decrease"):
        assemble([unit(WorkView.PER_PERIOD, 0)], [Stage2Result(bad)])
