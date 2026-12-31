"""The work breakdown: which units each stage has, in what order, and what each one holds."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from capex_engine.base.families.dirac import Dirac
from capex_engine.base.families.weibull import Weibull
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.forecast.domain.enums import Period, Renewal, Step, View
from capex_engine.forecast.domain.events import CapexEvent
from capex_engine.forecast.domain.inflation import CategoryInflation, InflationModel
from capex_engine.forecast.domain.portfolio import Portfolio
from capex_engine.forecast.domain.settings import ForecastSettings
from capex_engine.forecast.domain.work_breakdown import (
    stage0_unit,
    stage1_units,
    stage2_units,
    work_settings,
)
from capex_engine.forecast.domain.work_units import (
    Stage1Part,
    Stage1Result,
    WorkAssetFactors,
    WorkGridDescription,
    WorkInflationPoint,
    WorkMoneyGrid,
    WorkReportPeriod,
    WorkTimeStep,
    WorkView,
)

USD = Currency("USD")
EUR = Currency("EUR")
START = date(2030, 1, 1)
SETTINGS = ForecastSettings(start=START, horizon=Duration.from_years(3), currency=USD)


def event(id_: str, cost: Money | None = None, category: str | None = None) -> CapexEvent:
    return CapexEvent(
        id=id_,
        name=id_.title(),
        lifetime=Weibull(3.0, Duration.from_years(6)),
        cost=Dirac(cost or Money(Decimal(1000), USD)),
        cost_as_of=START,
        current_age=Dirac(Duration(Decimal(0))),
        quantity=2,
        category=category,
        renewal=Renewal.LIKE_NEW,
        origin=None,
    )


def portfolio(*events: CapexEvent) -> Portfolio:
    return Portfolio(
        events,
        InflationModel(Dirac(Rate(Decimal("0.02"))), {"roof": CategoryInflation(Dirac(Rate(1)))}),
    )


def grids(assets: int, points: int = 2, periods: int = 3) -> WorkGridDescription:
    return WorkGridDescription(
        money=WorkMoneyGrid(5.0, 400),
        points=tuple(WorkInflationPoint(1 / points, 0.01 * (i + 1), ()) for i in range(points)),
        factors=tuple(WorkAssetFactors(1.0 + i, 2.0 + i, 3.0 + i) for i in range(assets)),
        replacements=7,
        periods=periods,
    )


def test_stage_0_is_one_unit_with_every_asset_and_the_inflation() -> None:
    p = portfolio(event("a", category="roof"), event("b"))
    unit = stage0_unit(p, SETTINGS)
    assert [a.id for a in unit.assets] == ["a", "b"]
    assert unit.assets[0].lifetime == p.events[0].lifetime
    assert unit.assets[0].quantity == 2
    assert unit.assets[0].category == "roof"
    assert unit.inflation.economy == Dirac(Rate(Decimal("0.02")))
    assert [(c.category, c.offset) for c in unit.inflation.categories] == [("roof", Dirac(Rate(1)))]


def test_the_settings_of_a_unit_carry_every_field_including_tail_trim() -> None:
    settings = ForecastSettings(
        start=date(2031, 2, 3),
        horizon=Duration.from_years(4),
        currency=USD,
        report_period=Period.QUARTER,
        views=frozenset({View.CUMULATIVE}),
        time_step=Step.WEEK,
        money_step=Money(Decimal(25), USD),
        tail_tolerance=1e-7,
        inflation_points=5,
        tail_trim=3e-9,
        dated_money_points=4096,
        dated_bin_days=30.0,
    )
    unit = work_settings(settings)
    assert unit.start == date(2031, 2, 3)
    assert unit.horizon == Duration.from_years(4)
    assert unit.currency == USD
    assert unit.report_period is WorkReportPeriod.QUARTER
    assert unit.views == frozenset({WorkView.CUMULATIVE})
    assert unit.time_step is WorkTimeStep.WEEK
    assert unit.money_step == Money(Decimal(25), USD)
    assert unit.tail_tolerance == 1e-7
    assert unit.inflation_points == 5
    assert unit.tail_trim == 3e-9
    assert unit.dated_money_points == 4096
    assert unit.dated_bin_days == 30.0


def test_stage_1_has_one_unit_for_each_point_and_bundle_point_by_point() -> None:
    p = portfolio(*(event(name) for name in "abcde"))
    g = grids(5, points=2)
    units = stage1_units(p, SETTINGS, g, 2)
    assert [[a.id for a in u.assets] for u in units] == [
        ["a", "b"], ["c", "d"], ["e"], ["a", "b"], ["c", "d"], ["e"],
    ]  # fmt: skip
    assert [u.point for u in units] == [g.points[0]] * 3 + [g.points[1]] * 3
    assert all(u.money == g.money for u in units)
    # each unit holds the factors of its own assets
    assert [u.factors for u in units[:3]] == [g.factors[0:2], g.factors[2:4], g.factors[4:5]]


def test_a_bundle_bigger_than_the_portfolio_is_one_unit_for_each_point() -> None:
    units = stage1_units(portfolio(event("a"), event("b")), SETTINGS, grids(2, points=3), 50)
    assert len(units) == 3
    assert all(len(u.assets) == 2 for u in units)


def test_a_bundle_size_below_one_is_refused() -> None:
    with pytest.raises(ValueError, match="bundle size"):
        stage1_units(portfolio(event("a")), SETTINGS, grids(1), 0)


def test_factors_of_another_number_of_assets_are_refused() -> None:
    with pytest.raises(ValueError, match="factors"):
        stage1_units(portfolio(event("a"), event("b")), SETTINGS, grids(1), 5)


def test_a_cost_in_another_currency_is_refused_naming_the_event() -> None:
    p = portfolio(event("a"), event("b", cost=Money(Decimal(900), EUR)))
    with pytest.raises(ValueError, match=r"event 'b'.*EUR.*USD"):
        stage1_units(p, SETTINGS, grids(2), 5)


def acknowledged(units: tuple[object, ...]) -> list[Stage1Result]:
    return [Stage1Result(key=f"key{i}") for i, _ in enumerate(units)]


def test_stage_2_has_a_unit_for_each_view_and_period_and_names_every_stage_1_key() -> None:
    p = portfolio(*(event(name) for name in "abcde"))
    g = grids(5, points=2, periods=3)
    stage1 = stage1_units(p, SETTINGS, g, 2)
    units = stage2_units(SETTINGS, g, stage1, acknowledged(stage1))
    assert [(u.view, u.period) for u in units] == [
        (WorkView.PER_PERIOD, 0), (WorkView.PER_PERIOD, 1), (WorkView.PER_PERIOD, 2),
        (WorkView.CUMULATIVE, 0), (WorkView.CUMULATIVE, 1), (WorkView.CUMULATIVE, 2),
    ]  # fmt: skip
    w = 0.5
    assert units[0].parts == (
        Stage1Part("key0", 0, w, ("a", "b")),
        Stage1Part("key1", 0, w, ("c", "d")),
        Stage1Part("key2", 0, w, ("e",)),
        Stage1Part("key3", 1, w, ("a", "b")),
        Stage1Part("key4", 1, w, ("c", "d")),
        Stage1Part("key5", 1, w, ("e",)),
    )
    assert all(u.parts == units[0].parts for u in units)
    assert all(u.money == g.money and u.replacements == 7 for u in units)


def test_stage_2_asks_only_for_the_views_the_settings_ask_for() -> None:
    settings = ForecastSettings(
        start=START,
        horizon=Duration.from_years(3),
        currency=USD,
        views=frozenset({View.CUMULATIVE}),
    )
    p = portfolio(event("a"))
    g = grids(1, points=1, periods=3)
    stage1 = stage1_units(p, settings, g, 5)
    units = stage2_units(settings, g, stage1, acknowledged(stage1))
    assert [(u.view, u.period) for u in units] == [(WorkView.CUMULATIVE, i) for i in range(3)]


def test_an_acknowledgement_without_a_key_is_refused_with_its_reason() -> None:
    p = portfolio(event("a"))
    g = grids(1, points=1)
    stage1 = stage1_units(p, SETTINGS, g, 5)
    with pytest.raises(ValueError, match="out of memory"):
        stage2_units(SETTINGS, g, stage1, [Stage1Result(error="out of memory")])


def test_a_different_number_of_acknowledgements_is_refused() -> None:
    p = portfolio(event("a"))
    g = grids(1, points=2)
    stage1 = stage1_units(p, SETTINGS, g, 5)
    with pytest.raises(ValueError, match="its acknowledgement"):
        stage2_units(SETTINGS, g, stage1, acknowledged(stage1)[:1])


def test_a_stage_1_money_step_that_differs_from_stage_2s_is_refused() -> None:
    p = portfolio(event("a"))
    g = grids(1, points=1)
    stage1 = stage1_units(p, SETTINGS, g, 5)
    other = WorkGridDescription(
        WorkMoneyGrid(6.0, 400), g.points, g.factors, g.replacements, g.periods
    )
    with pytest.raises(ValueError, match="money step of 5.0"):
        stage2_units(SETTINGS, other, stage1, acknowledged(stage1))
