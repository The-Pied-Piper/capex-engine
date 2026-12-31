"""`forecast()`: the whole pipeline, tested in the domain without the application layer."""

import dataclasses
import importlib
from collections.abc import Callable, Mapping
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import numpy as np
import pytest

from capex_engine.base.families.dirac import Dirac
from capex_engine.base.families.weibull import Weibull
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.compute.domain.kernel import KernelRegistry
from capex_engine.compute.domain.periods import Period as ComputePeriod
from capex_engine.compute.domain.results import PeriodTable
from capex_engine.distributions.dirac.numerics import DiracKernel
from capex_engine.distributions.weibull.numerics import WeibullKernel
from capex_engine.forecast.application.ports.driver.forecasting import ForecastFailedError
from capex_engine.forecast.domain.enums import Period, Renewal, Step, View
from capex_engine.forecast.domain.events import CapexEvent
from capex_engine.forecast.domain.forecast import PeriodDistribution, ReserveForecast
from capex_engine.forecast.domain.inflation import CategoryInflation, InflationModel
from capex_engine.forecast.domain.portfolio import Portfolio
from capex_engine.forecast.domain.settings import ForecastSettings
from tests.forecast_support import forecast

pipeline = importlib.import_module("capex_engine.compute.domain.pipeline")
dollars = importlib.import_module("capex_engine.compute.domain.dollars")

USD = Currency("USD")


def as_distribution(table: PeriodTable) -> PeriodDistribution:
    """A compute table as the forecast model's `PeriodDistribution`."""
    return PeriodDistribution(
        start=table.start,
        end=table.end,
        table=table.table,
        expected=table.expected,
        drivers=dict(table.drivers),
    )


START = date(2030, 1, 1)


def recording(real: Callable[..., Any], log: list[Any]) -> Callable[..., Any]:
    """`real`, with each result also put in `log`."""

    def call(*args: Any, **kwargs: Any) -> Any:
        log.append(real(*args, **kwargs))
        return log[-1]

    return call


def days(count: int) -> Duration:
    return Duration(Decimal(count))


def usd(amount: int) -> Money:
    return Money(Decimal(amount), USD)


def kernels() -> KernelRegistry:
    registry = KernelRegistry()
    registry.register("dirac", DiracKernel())
    registry.register("weibull", WeibullKernel())
    return registry


def event(
    id: str = "a",
    *,
    lifetime: Any = None,
    cost: int = 1000,
    quantity: int = 1,
    age: Any = None,
    category: str | None = None,
) -> CapexEvent:
    return CapexEvent(
        id=id,
        name=id,
        lifetime=lifetime or Dirac(days(1825)),
        cost=Dirac(usd(cost)),
        cost_as_of=START,
        current_age=age or Dirac(days(0)),
        quantity=quantity,
        category=category,
        renewal=Renewal.LIKE_NEW,
        origin=None,
    )


def portfolio(*events: CapexEvent, rate: float = 0.0) -> Portfolio:
    return Portfolio(events, InflationModel(economy=Dirac(Rate(str(rate))), categories={}))


def settings(**overrides: Any) -> ForecastSettings:
    values: dict[str, Any] = {"start": START, "horizon": days(4380), "currency": USD}
    return ForecastSettings(**(values | overrides))


def test_a_certain_lifetime_puts_each_replacement_in_its_year() -> None:
    result = forecast(portfolio(event()), settings(), kernels())
    # replacements on day 1825 (31 Dec 2034) and day 3650 (29 Dec 2039)
    per_year = [float(d.expected.amount) for d in result.per_period]
    assert per_year == pytest.approx([1000.0 if i in (4, 9) else 0.0 for i in range(12)], abs=1e-6)
    totals = [float(d.expected.amount) for d in result.cumulative]
    assert totals == pytest.approx([0.0] * 4 + [1000.0] * 5 + [2000.0] * 3, abs=1e-6)
    assert result.per_period[4].quantile(0.5) == usd(1000)
    assert result.cumulative[-1].quantile(0.99) == usd(2000)
    assert result.per_period[4].drivers == {"a": usd(1000)}


def test_inflation_scales_the_replacement_by_its_own_date() -> None:
    result = forecast(portfolio(event(), rate=0.03), settings(), kernels())
    first = 1000 * 1.03 ** (1825 / 365.25)
    assert float(result.per_period[4].expected.amount) == pytest.approx(first, rel=1e-6)
    second = 1000 * 1.03 ** (3650 / 365.25)
    assert float(result.cumulative[-1].expected.amount) == pytest.approx(first + second, rel=1e-6)


def test_quantity_costs_the_renewal_step_of_one_unit(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[Any] = []
    monkeypatch.setattr(
        pipeline, "replacement_counts", recording(pipeline.replacement_counts, seen)
    )
    lifetime = Weibull(3.0, Duration.from_years(8))
    one = forecast(portfolio(event(lifetime=lifetime)), settings(), kernels())
    fifty = forecast(portfolio(event(lifetime=lifetime, quantity=50)), settings(), kernels())
    # stage 0 and stage 1 each call it once for each forecast, however many units
    assert len(seen) == 4
    assert (seen[0].at_least == seen[2].at_least).all()
    # and the spend is that of 50 units: the mean is exactly 50 times that of one
    assert float(fifty.cumulative[-1].expected.amount) == pytest.approx(
        50 * float(one.cumulative[-1].expected.amount), rel=1e-9
    )
    assert fifty.cumulative[-1].quantile(0.5) > one.cumulative[-1].quantile(0.5)


def test_each_distinct_event_gets_one_renewal_computation(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[Any] = []
    monkeypatch.setattr(
        pipeline, "replacement_counts", recording(pipeline.replacement_counts, calls)
    )
    forecast(portfolio(event("a", quantity=7), event("b", quantity=3)), settings(), kernels())
    assert len(calls) == 4  # two for each event: stage 0 sizes the grids, stage 1 prices


@pytest.mark.parametrize("report_period", list(Period))
def test_totals_agree_across_report_periods(report_period: Period) -> None:
    events = (
        event("a", lifetime=Weibull(2.5, Duration.from_years(6)), age=Dirac(days(730))),
        event("b", lifetime=Weibull(3.5, Duration.from_years(9)), cost=2500, quantity=4),
    )
    base = forecast(portfolio(*events), settings(report_period=Period.YEAR), kernels())
    result = forecast(portfolio(*events), settings(report_period=report_period), kernels())
    assert float(result.cumulative[-1].expected.amount) == pytest.approx(
        float(base.cumulative[-1].expected.amount), rel=1e-9
    )
    assert float(result.cumulative[-1].quantile(0.95).amount) == pytest.approx(
        float(base.cumulative[-1].quantile(0.95).amount), rel=1e-9
    )
    # the per-period expectations add up to the cumulative one, in every period
    running = Decimal(0)
    for per, cumulative in zip(result.per_period, result.cumulative, strict=True):
        running += per.expected.amount
        assert float(cumulative.expected.amount) == pytest.approx(float(running), rel=1e-9)
        assert float(sum(d.amount for d in per.drivers.values())) == pytest.approx(
            float(per.expected.amount)
        )
        assert float(sum(d.amount for d in cumulative.drivers.values())) == pytest.approx(
            float(cumulative.expected.amount)
        )


def test_months_add_up_to_quarters_and_years() -> None:
    p = portfolio(event(lifetime=Weibull(2.0, Duration.from_years(3))))
    by = {r: forecast(p, settings(report_period=r), kernels()) for r in Period}
    months = [float(d.expected.amount) for d in by[Period.MONTH].per_period]
    quarters = [float(d.expected.amount) for d in by[Period.QUARTER].per_period]
    years = [float(d.expected.amount) for d in by[Period.YEAR].per_period]
    assert [sum(months[i : i + 3]) for i in range(0, len(months), 3)] == pytest.approx(quarters)
    assert [sum(quarters[i : i + 4]) for i in range(0, len(quarters), 4)] == pytest.approx(years)


def starts_and_ends(result: ReserveForecast) -> list[tuple[date, date]]:
    return [(d.start, d.end) for d in result.per_period]


def test_periods_are_calendar_months_from_the_start() -> None:
    result = forecast(
        portfolio(event()),
        settings(start=date(2024, 1, 31), horizon=days(100), report_period=Period.MONTH),
        kernels(),
    )
    assert starts_and_ends(result) == [
        (date(2024, 1, 31), date(2024, 2, 28)),
        (date(2024, 2, 29), date(2024, 3, 30)),
        (date(2024, 3, 31), date(2024, 4, 29)),
        (date(2024, 4, 30), date(2024, 5, 9)),  # cut where the 100 days end
    ]


def test_quarters_and_years_follow_the_start_and_stop_at_the_horizon() -> None:
    quarters = forecast(
        portfolio(event()),
        settings(start=date(2026, 11, 15), horizon=days(400), report_period=Period.QUARTER),
        kernels(),
    )
    assert [s for s, _ in starts_and_ends(quarters)] == [
        date(2026, 11, 15),
        date(2027, 2, 15),
        date(2027, 5, 15),
        date(2027, 8, 15),
        date(2027, 11, 15),
    ]
    assert quarters.per_period[-1].end == date(2026, 11, 15) + timedelta(days=399)
    years = forecast(
        portfolio(event()),
        settings(start=date(2024, 2, 29), horizon=days(1095)),
        kernels(),
    )
    assert starts_and_ends(years) == [
        (date(2024, 2, 29), date(2025, 2, 27)),
        (date(2025, 2, 28), date(2026, 2, 27)),
        (date(2026, 2, 28), date(2027, 2, 27)),
    ]


def test_cumulative_periods_all_start_at_the_start() -> None:
    result = forecast(portfolio(event()), settings(), kernels())
    assert {d.start for d in result.cumulative} == {START}
    assert [d.end for d in result.cumulative] == [d.end for d in result.per_period]


def test_a_replacement_on_the_last_day_of_a_period_belongs_to_it() -> None:
    result = forecast(
        portfolio(event(lifetime=Dirac(days(364)))),  # day 364 is 31 Dec 2030
        settings(horizon=days(730)),
        kernels(),
    )
    assert result.per_period[0].expected == usd(1000)
    assert result.per_period[1].expected == usd(1000)  # day 728 is 29 Dec 2031


@pytest.mark.parametrize("step", [Step.WEEK, Step.MONTH])
def test_a_coarser_time_step_stays_close(step: Step) -> None:
    lifetime = Weibull(3.0, Duration.from_years(7))
    fine = forecast(portfolio(event(lifetime=lifetime)), settings(), kernels())
    coarse = forecast(portfolio(event(lifetime=lifetime)), settings(time_step=step), kernels())
    assert len(coarse.per_period) == len(fine.per_period)
    assert float(coarse.cumulative[-1].expected.amount) == pytest.approx(
        float(fine.cumulative[-1].expected.amount), rel=0.1
    )


def test_one_view_skips_the_work_of_the_other(monkeypatch: pytest.MonkeyPatch) -> None:
    built: list[Any] = []
    later_lifetimes: list[Any] = []
    real = pipeline.asset_spend_by_period

    def recorded(*args: Any, **kwargs: Any) -> Any:
        for spend in real(*args, **kwargs):
            built.append(spend)
            yield spend

    monkeypatch.setattr(pipeline, "asset_spend_by_period", recorded)
    monkeypatch.setattr(
        dollars, "replacement_counts", recording(dollars.replacement_counts, later_lifetimes)
    )
    p = portfolio(event(lifetime=Weibull(3.0, Duration.from_years(7)), quantity=2))
    both = forecast(p, settings(), kernels())
    assert len(later_lifetimes) == 1  # the per-period view's own renewal of the later lifetimes
    # the cumulative view is priced by date, not built from the counts of `asset_spend_by_period`
    assert built and all(s.per_period is not None and s.cumulative is None for s in built)
    built.clear()
    later_lifetimes.clear()

    only_cumulative = forecast(p, settings(views=frozenset({View.CUMULATIVE})), kernels())
    assert only_cumulative.per_period == ()
    assert later_lifetimes == []
    assert only_cumulative.cumulative == both.cumulative

    only_per_period = forecast(p, settings(views=frozenset({View.PER_PERIOD})), kernels())
    assert only_per_period.cumulative == ()
    assert only_per_period.per_period == both.per_period


def test_no_numpy_object_reaches_the_result() -> None:
    p = portfolio(
        event("a", lifetime=Weibull(3.0, Duration.from_years(7)), quantity=3),
        event("b", cost=250),
        rate=0.02,
    )
    result = forecast(p, settings(report_period=Period.QUARTER), kernels())
    leaves = _walk(result)
    assert leaves  # the walk found the numbers
    assert not [leaf for leaf in leaves if type(leaf).__module__.startswith("numpy")]


def _walk(value: object) -> list[object]:
    """Every leaf of a result; a leaf of a type that plain Python data has is accepted."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return [
            leaf
            for field in dataclasses.fields(value)
            for leaf in _walk(getattr(value, field.name))
        ]
    if isinstance(value, tuple | list):
        return [leaf for item in value for leaf in _walk(item)]
    if isinstance(value, Mapping):
        return [leaf for item in (*value.keys(), *value.values()) for leaf in _walk(item)]
    assert type(value) in (float, int, str, bool, Decimal, date), type(value)
    return [value]


def test_a_table_covers_every_probability() -> None:
    result = forecast(
        portfolio(event(lifetime=Weibull(3.0, Duration.from_years(7)), quantity=5), rate=0.02),
        settings(),
        kernels(),
    )
    last = result.cumulative[-1]
    assert last.table[0][0] == 0.0 and last.table[-1][0] == 1.0
    assert last.quantile(0.5) <= last.quantile(0.95) <= last.quantile(0.999)
    # spend moves in whole replacements, so the cdf jumps: it is at least p where p is read
    assert last.cdf(last.quantile(0.9)) >= 0.9 - 1e-9


def test_two_categories_share_their_inflation() -> None:
    inflation = InflationModel(
        economy=Dirac(Rate("0.02")),
        categories={"roofs": CategoryInflation(offset=Dirac(Rate("0.01")))},
    )
    plain = forecast(Portfolio((event(),), inflation), settings(), kernels()).per_period[4].expected
    roofs = (
        forecast(Portfolio((event(category="roofs"),), inflation), settings(), kernels())
        .per_period[4]
        .expected
    )
    assert float(plain.amount) == pytest.approx(1000 * 1.02 ** (1825 / 365.25), rel=1e-6)
    assert float(roofs.amount) == pytest.approx(1000 * 1.03 ** (1825 / 365.25), rel=1e-6)


def test_no_events_is_refused() -> None:
    with pytest.raises(ValueError, match="no events"):
        forecast(portfolio(), settings(), kernels())


def test_repeated_event_ids_are_refused() -> None:
    with pytest.raises(ValueError, match="more than one event"):
        forecast(portfolio(event("a"), event("a")), settings(), kernels())


def test_a_horizon_past_the_last_date_is_refused_when_the_settings_are_made() -> None:
    with pytest.raises(ValueError, match="last date"):
        settings(start=date(9999, 6, 1), horizon=days(4380))


@pytest.mark.parametrize("step", list(Step))
@pytest.mark.parametrize("years", [1, 2, 5, 9, 10, 30])
@pytest.mark.parametrize("report_period", list(Period))
def test_ordinary_horizons_run_at_every_step_and_report_period(
    years: int, step: Step, report_period: Period
) -> None:
    result = forecast(
        portfolio(event(lifetime=Dirac(Duration.from_years(2)), cost=100)),
        settings(horizon=Duration.from_years(years), time_step=step, report_period=report_period),
        kernels(),
    )
    assert result.per_period[0].start == START
    horizon_end = START + timedelta(days=-(-years * 36525 // 100) - 1)
    assert result.per_period[-1].end == horizon_end
    # a replacement every two years, whatever the step: the spend adds up, to within a step
    expected = float(result.cumulative[-1].expected.amount)
    assert expected == pytest.approx(100 * (years // 2), abs=100)


@pytest.mark.parametrize("step", [Step.WEEK, Step.MONTH])
def test_a_period_without_a_grid_point_of_its_own_spends_nothing(step: Step) -> None:
    # a 10-day last period, or a calendar month shorter than the step, can share a point
    result = forecast(
        portfolio(event(lifetime=Dirac(days(3)), cost=100)),
        settings(
            start=date(2030, 1, 1), horizon=days(65), time_step=step, report_period=Period.MONTH
        ),
        kernels(),
    )
    assert [d.start for d in result.per_period] == [
        date(2030, 1, 1),
        date(2030, 2, 1),
        date(2030, 3, 1),
    ]
    spends = [float(d.expected.amount) for d in result.per_period]
    cumulative = [float(d.expected.amount) for d in result.cumulative]
    assert sum(spends) == pytest.approx(cumulative[-1])
    assert cumulative == sorted(cumulative)
    assert cumulative[-1] > 0


def test_a_fractional_horizon_is_the_same_as_its_whole_day() -> None:
    whole = forecast(
        portfolio(event(lifetime=Dirac(days(365)))), settings(horizon=days(365)), kernels()
    )
    fraction = Duration(Decimal("364.2"))
    short = forecast(
        portfolio(event(lifetime=Dirac(days(365)))), settings(horizon=fraction), kernels()
    )
    assert short == whole


def test_a_replacement_at_a_period_boundary_belongs_to_the_earlier_period() -> None:
    # the boundary is 365 days from 1 Jan 2030, so day 365 closes 2030 and day 366 is in 2031
    on = forecast(
        portfolio(event(lifetime=Dirac(days(365)))), settings(horizon=days(700)), kernels()
    )
    after = forecast(
        portfolio(event(lifetime=Dirac(days(366)))), settings(horizon=days(700)), kernels()
    )
    assert [float(d.expected.amount) for d in on.per_period] == pytest.approx([1000, 0], abs=1e-6)
    assert [float(d.expected.amount) for d in after.per_period] == pytest.approx(
        [0, 1000], abs=1e-6
    )


@pytest.mark.parametrize("units", [1, 50])
def test_a_certain_spend_has_a_table_that_starts_and_ends_on_it(units: int) -> None:
    result = forecast(portfolio(event(quantity=units)), settings(), kernels())
    spent = usd(1000 * units)
    table = result.per_period[4].table
    assert table[0] == (0.0, spent) and table[-1] == (1.0, spent)
    assert result.per_period[4].quantile(0.0) == result.per_period[4].quantile(1.0) == spent


def test_a_tail_tolerance_that_leaves_no_spend_on_the_grid_is_refused() -> None:
    """#101: this used to fail with an `IndexError` in the per-period view."""
    lifetime = Weibull(0.5, days(4653))
    with pytest.raises(ForecastFailedError, match="tail_tolerance"):
        forecast(
            portfolio(event(lifetime=lifetime, quantity=150), rate=0.03),
            settings(horizon=days(1096), time_step=Step.WEEK, tail_tolerance=0.4),
            kernels(),
        )


def test_a_cost_in_another_currency_is_refused() -> None:
    yen = Money(Decimal(1000), Currency("JPY"))
    bad = dataclasses.replace(event(), cost=Dirac(yen))
    with pytest.raises(ValueError, match="JPY"):
        forecast(portfolio(bad), settings(), kernels())


def test_a_last_period_with_no_grid_point_of_its_own_adds_nothing() -> None:
    # 5 years is 1,827 days rounded up, 1,826 by the calendar: a one-day last year that ends on
    # the weekly grid's last point, which the year before has already taken
    lifetime = Weibull(2.0, Duration.from_years(2))
    result = forecast(
        portfolio(event(lifetime=lifetime)),
        settings(horizon=Duration.from_years(5), time_step=Step.WEEK),
        kernels(),
    )
    last, before = result.per_period[-1], result.per_period[-2]
    assert float(last.expected.amount) == 0.0
    assert all(d.amount == 0 for d in last.drivers.values())
    assert last.table[-1][1].amount == 0
    assert result.cumulative[-1] == dataclasses.replace(
        result.cumulative[-2], end=result.cumulative[-1].end
    )
    assert before.expected.amount > 0
    assert float(sum(d.expected.amount for d in result.per_period)) == pytest.approx(
        float(result.cumulative[-1].expected.amount), rel=1e-7
    )


def test_a_tiny_tail_tolerance_does_not_put_noise_in_the_table_ends() -> None:
    result = forecast(portfolio(event(quantity=50)), settings(tail_tolerance=1e-13), kernels())
    spent = usd(50_000)
    assert result.per_period[4].quantile(0.0) == result.per_period[4].quantile(1.0) == spent


def test_money_is_in_the_currencys_own_units() -> None:
    yen = Currency("JPY")
    jpy_event = dataclasses.replace(event(), cost=Dirac(Money(Decimal(120_000), yen)))
    result = forecast(portfolio(jpy_event), settings(currency=yen), kernels())
    assert float(result.per_period[4].expected.amount) == pytest.approx(120_000)
    assert result.per_period[4].expected.currency == yen


def test_scenarios_are_blended_by_weight() -> None:
    # an uncertain rate: the expected spend is the average over the scenarios, exact in the mean
    class Uniform:
        family = "test-uniform-rate"

        def cdf(self, x: Rate) -> float:
            return float(min(Decimal(1), max(Decimal(0), (x - Decimal("0.01")) / Decimal("0.04"))))

        def params(self) -> dict[str, Any]:
            return {}

    class UniformKernel:
        def discretise(self, dist: Any, grid: Any) -> Any:
            from capex_engine.compute.domain.pmf import Pmf

            cdf = np.clip((grid.points() - 0.01) / 0.04, 0.0, 1.0)
            return Pmf(grid, np.diff(cdf, prepend=0.0))

    registry = kernels()
    registry.register("test-uniform-rate", UniformKernel())
    uncertain = Portfolio((event(),), InflationModel(economy=Uniform(), categories={}))
    result = forecast(uncertain, settings(inflation_points=4), registry)
    t = 1825 / 365.25
    exact = 1000 * (1.05 ** (t + 1) - 1.01 ** (t + 1)) / (t + 1) / 0.04  # the mean over the rate
    year = result.per_period[4]
    assert float(year.expected.amount) == pytest.approx(exact, rel=1e-3)
    assert float(year.drivers["a"].amount) == pytest.approx(float(year.expected.amount), rel=1e-9)
    assert float(result.cumulative[4].drivers["a"].amount) == pytest.approx(exact, rel=1e-3)


def test_blending_gives_each_scenario_its_own_weight() -> None:
    class Skewed:
        """Two rates, 0% with probability 0.9 and 10% with probability 0.1."""

        family = "two-rates"

        def cdf(self, x: Rate) -> float:
            return 0.0 if x < 0 else 0.9 if x < Decimal("0.1") else 1.0

        def params(self) -> dict[str, Any]:
            return {}

    class SkewedKernel:
        def discretise(self, dist: Any, grid: Any) -> Any:
            from capex_engine.compute.domain.pmf import Pmf

            probabilities = np.zeros(grid.size)
            probabilities[int(np.argmin(np.abs(grid.points() - 0.0)))] = 0.9
            probabilities[int(np.argmin(np.abs(grid.points() - 0.1)))] = 0.1
            return Pmf(grid, probabilities)

    registry = kernels()
    registry.register("two-rates", SkewedKernel())
    uncertain = Portfolio((event(),), InflationModel(economy=Skewed(), categories={}))
    result = forecast(uncertain, settings(inflation_points=2), registry)
    year = result.per_period[4]
    t = 1825 / 365.25
    exact = 1000 * (0.9 + 0.1 * 1.1**t)
    assert float(year.expected.amount) == pytest.approx(exact, rel=1e-3)
    assert float(year.drivers["a"].amount) == pytest.approx(exact, rel=1e-3)
    assert year.quantile(0.5) == usd(1000)  # the 90% scenario
    assert float(year.quantile(0.95).amount) == pytest.approx(1000 * 1.1**t, rel=1e-3)


@pytest.mark.parametrize("days_", [100, 214])
def test_a_horizon_ending_in_the_last_year_is_forecast(days_: int) -> None:
    result = forecast(
        portfolio(event()), settings(start=date(9999, 6, 1), horizon=days(days_)), kernels()
    )
    assert result.per_period[-1].end == date(9999, 6, 1) + timedelta(days=days_ - 1)
    assert [d.start for d in result.per_period] == [date(9999, 6, 1)]


def test_the_last_period_ends_on_the_last_grid_point() -> None:
    # weekly steps over 10 days: the grid ends at day 14, and a life of 9 days (point 14) counts
    result = forecast(
        portfolio(event(lifetime=Dirac(days(9)))),
        settings(horizon=days(10), time_step=Step.WEEK),
        kernels(),
    )
    assert float(result.per_period[-1].expected.amount) == pytest.approx(1000)


def test_inflation_counts_from_the_date_of_the_cost() -> None:
    old = dataclasses.replace(event(), cost_as_of=date(2025, 1, 1))
    result = forecast(portfolio(old, rate=0.03), settings(), kernels())
    years = (1825 + (START - date(2025, 1, 1)).days) / 365.25
    assert float(result.per_period[4].expected.amount) == pytest.approx(
        1000 * 1.03**years, rel=1e-6
    )


def test_a_large_tail_tolerance_keeps_thinly_spread_spend() -> None:
    from capex_engine.compute.domain.pmf import Pmf

    class Spread:
        """Half the time $1,000, otherwise anything up to $20,000."""

        family = "spread"

        def cdf(self, x: Money) -> float:
            amount = float(x.amount)
            return 0.5 * (amount >= 1000) + 0.5 * min(1.0, max(0.0, amount / 20_000))

        def params(self) -> dict[str, Any]:
            return {}

    class SpreadKernel:
        def discretise(self, dist: Any, grid: Any) -> Any:
            amounts = grid.points() / 100
            cdf = 0.5 * (amounts >= 1000) + 0.5 * np.clip(amounts / 20_000, 0.0, 1.0)
            return Pmf(grid, np.diff(cdf, prepend=0.0))

    registry = kernels()
    registry.register("spread", SpreadKernel())
    result = forecast(
        portfolio(dataclasses.replace(event(), cost=Spread())),
        settings(horizon=days(1830), money_step=Money(Decimal("0.02"), USD), tail_tolerance=1e-3),
        registry,
    )
    assert float(result.per_period[4].quantile(0.95).amount) == pytest.approx(18_000, rel=1e-2)


def test_a_table_keeps_a_long_thin_tail_to_its_last_level() -> None:
    from capex_engine.compute.domain.grid import Grid, Unit
    from capex_engine.compute.domain.pmf import Pmf

    size, scale = 2_000_000, 50_000.0  # an exponential spend: each tail point is under 1e-12
    grid = Grid(Unit.MONEY, 1.0, size)
    cdf = 1.0 - np.exp(-(grid.points() + 1.0) / scale)
    pmf = Pmf(grid, np.diff(cdf, prepend=0.0))
    table = as_distribution(
        pipeline._distribution(START, ComputePeriod(START, START, 1.0), pmf, [], [], USD)
    )
    far = -scale * np.log(1e-9) / 100  # the 1 - 1e-9 level, in dollars
    assert float(table.quantile(1 - 1e-9).amount) == pytest.approx(far, rel=1e-2)
    assert float(table.quantile(0.0).amount) < 10


def test_each_event_ages_from_its_own_current_age() -> None:
    new = event("new")  # replaced on day 1825 and 3650
    old = event("old", age=Dirac(days(1000)))  # replaced on day 825 and 2650
    result = forecast(portfolio(new, old), settings(), kernels())
    by_year = [{k: round(float(v.amount)) for k, v in d.drivers.items()} for d in result.per_period]
    assert by_year[2] == {"new": 0, "old": 1000}  # day 825 is in 2032
    assert by_year[4] == {"new": 1000, "old": 0}
    assert by_year[7] == {"new": 0, "old": 1000}  # day 2650 is in 2037


def test_table_ends_ignore_the_noise_of_many_units() -> None:
    from capex_engine.compute.domain.grid import Grid, Unit
    from capex_engine.compute.domain.pmf import Pmf

    grid = Grid(Unit.MONEY, 1.0, 5000)
    probabilities = np.full(
        5000, 1e-13
    )  # 5e-10 of noise spread over the grid, as 3,000 units leave
    probabilities[1000] = 1.0 - probabilities.sum() + 1e-13  # the spend is a certain 1,000 units
    pmf = Pmf(grid, probabilities)
    period = ComputePeriod(START, START, 1.0)
    noisy = as_distribution(pipeline._distribution(START, period, pmf, [], [], USD))
    assert noisy.quantile(1.0) != noisy.quantile(0.0)  # the default cut keeps this noise
    cut = as_distribution(pipeline._distribution(START, period, pmf, [], [], USD, 1e-9))
    assert cut.quantile(0.0) == cut.quantile(1.0) == Money(Decimal("10"), USD)


def test_the_table_end_cut_grows_with_the_replacements(monkeypatch: pytest.MonkeyPatch) -> None:
    p = portfolio(event(lifetime=Weibull(3.0, Duration.from_years(7)), quantity=4))
    plain = forecast(p, settings(), kernels()).cumulative[-1]
    monkeypatch.setattr(
        pipeline, "_NOISE_PER_REPLACEMENT", 1e-3
    )  # the cut is now 1e-3 a replacement
    cut = forecast(p, settings(), kernels()).cumulative[-1]
    assert cut.quantile(1.0) < plain.quantile(1.0)
    assert cut.quantile(0.5) == plain.quantile(0.5)


def test_the_table_end_cut_is_two_e_minus_13_a_replacement(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[float] = []
    real = pipeline._distribution

    def spy(*args: Any) -> Any:
        seen.append(args[-1])
        return real(*args)

    monkeypatch.setattr(pipeline, "_distribution", spy)
    # 3,000 units, a replacement on days 300, 600 and 900: 9,000 replacements in all
    forecast(
        portfolio(event(lifetime=Dirac(days(300)), cost=1, quantity=3000)),
        settings(horizon=days(1000), money_step=Money(Decimal(1), USD)),
        kernels(),
    )
    assert seen and seen == pytest.approx([9000 * 2e-13] * len(seen))


@pytest.mark.parametrize("tail_tolerance", [1e-9, 1e-4])
def test_trimming_the_spends_moves_a_quantile_by_at_most_a_money_step(
    monkeypatch: pytest.MonkeyPatch, tail_tolerance: float
) -> None:
    p = portfolio(
        event("a", lifetime=Weibull(3.0, Duration.from_years(7)), quantity=20),
        event("b", lifetime=Weibull(2.0, Duration.from_years(11)), cost=4000),
        rate=0.02,
    )
    step = usd(5)
    trimmed = forecast(p, settings(money_step=step, tail_tolerance=tail_tolerance), kernels())
    monkeypatch.setattr(pipeline, "_TRIM", 0.0)
    exact = forecast(p, settings(money_step=step, tail_tolerance=tail_tolerance), kernels())
    # The cumulative view is priced by date: its recursion trims at every bin, so the last point
    # of its table (the one that holds 1e-13 of probability) can move by a few steps.
    for views, allowed in (
        ((trimmed.per_period, exact.per_period), 1),
        ((trimmed.cumulative, exact.cumulative), 3),
    ):
        for got, want in zip(*views, strict=True):
            for (_, a), (_, b) in zip(got.table, want.table, strict=True):
                assert abs(float(a.amount) - float(b.amount)) <= allowed * float(step.amount)
            assert float(got.expected.amount) == pytest.approx(
                float(want.expected.amount), rel=1e-7
            )


def _tables(result: Any) -> list[list[float]]:
    return [[float(a.amount) for _, a in r.table] for r in (*result.per_period, *result.cumulative)]


def test_an_explicit_trim_at_the_default_rule_is_accepted_for_any_portfolio() -> None:
    many = portfolio(event("a", quantity=500))  # 6e-12 * 500 passes 1e-9, but the rule is today's
    forecast(many, settings(tail_trim=1e-12), kernels())


def test_the_default_trim_is_the_rule_it_always_was() -> None:
    p = portfolio(event("a", lifetime=Weibull(3.0, Duration.from_years(7)), quantity=5), rate=0.02)
    default = forecast(p, settings(money_step=usd(5)), kernels())
    explicit = forecast(p, settings(money_step=usd(5), tail_trim=1e-12), kernels())
    assert _tables(default) == _tables(explicit)  # min(1e-9 * 1e-3, 1e-12) is 1e-12


def test_a_zero_trim_runs_and_stays_within_a_step_of_the_default() -> None:
    p = portfolio(
        event("a", lifetime=Weibull(3.0, Duration.from_years(7)), quantity=20),
        event("b", lifetime=Weibull(2.0, Duration.from_years(11)), cost=4000),
        rate=0.02,
    )
    step = usd(5)
    default = forecast(p, settings(money_step=step), kernels())
    zero = forecast(p, settings(money_step=step, tail_trim=0.0), kernels())
    for views, allowed in (
        ((default.per_period, zero.per_period), 1),
        ((default.cumulative, zero.cumulative), 3),
    ):
        for got, want in zip(*views, strict=True):
            for (_, a), (_, b) in zip(got.table, want.table, strict=True):
                assert abs(float(a.amount) - float(b.amount)) <= allowed * float(step.amount)


def test_a_trim_that_can_cut_more_than_the_tolerance_is_rejected_by_name() -> None:
    p = portfolio(event("a", quantity=10))
    with pytest.raises(ForecastFailedError, match="tail_trim"):
        forecast(p, settings(tail_tolerance=0.5, tail_trim=0.2), kernels())
    many = portfolio(event("a", quantity=100))
    with pytest.raises(ForecastFailedError, match="tail_trim"):
        forecast(many, settings(tail_tolerance=1e-3, tail_trim=1e-3), kernels())
    # a smaller trim on one unit is inside the limit (6e-4 is below 1e-3)
    forecast(portfolio(event("a")), settings(tail_tolerance=1e-3, tail_trim=1e-4), kernels())


def test_the_largest_accepted_trim_runs_and_a_larger_one_is_named_in_the_error() -> None:
    # 6 * trim * units may reach tail_tolerance; beyond it the cumulative view (which loses up to
    # about 200 times a trim) could fail with an error that names no setting
    life = Weibull(2.0, Duration.from_years(1))
    horizon = Duration.from_years(12)
    tol = 1e-9
    forecast(
        portfolio(event("a", lifetime=life, quantity=3)),
        settings(tail_tolerance=tol, tail_trim=tol / 18, horizon=horizon),
        kernels(),
    )
    with pytest.raises(ForecastFailedError, match="tail_trim"):
        forecast(
            portfolio(event("a", lifetime=life, quantity=3)),
            settings(tail_tolerance=tol, tail_trim=1e-9, horizon=horizon),
            kernels(),
        )


@pytest.mark.parametrize(("trim", "expected"), [(None, 1e-12), (0.0, 0.0), (3e-11, 3e-11)])
def test_forecast_passes_the_setting_to_every_stage_that_trims(
    monkeypatch: pytest.MonkeyPatch, trim: float | None, expected: float
) -> None:
    seen: dict[str, set[float]] = {}

    def spy(name: str) -> None:
        original = getattr(pipeline, name)

        def wrapper(*args: Any, **kwargs: Any) -> Any:
            seen.setdefault(name, set()).add(args[-1] if "trim" not in kwargs else kwargs["trim"])
            return original(*args, **kwargs)

        monkeypatch.setattr(pipeline, name, wrapper)

    for name in ("convolve_windows", "asset_spend_by_period", "dated_cumulative"):
        spy(name)
    p = portfolio(event("a", lifetime=Weibull(3.0, Duration.from_years(7))), rate=0.02)
    forecast(p, settings(tail_trim=trim), kernels())
    assert seen.keys() == {"convolve_windows", "asset_spend_by_period", "dated_cumulative"}
    assert all(values == {expected} for values in seen.values())


def test_inflation_is_applied_per_period_and_cumulatively_alike() -> None:
    p = portfolio(event("a", lifetime=Weibull(3.0, Duration.from_years(6)), quantity=3), rate=0.04)
    result = forecast(p, settings(), kernels())
    running = 0.0
    for per_period, cumulative in zip(result.per_period, result.cumulative, strict=True):
        running += float(per_period.expected.amount)
        assert float(cumulative.expected.amount) == pytest.approx(running, rel=1e-6)


def test_the_dated_pricing_settings_reach_the_calculation(monkeypatch: pytest.MonkeyPatch) -> None:
    """`dated_bin_days` is the widest time bin handed to `bin_width` (in time steps), and
    `dated_money_points` caps the private grid handed to `dated_cumulative` (issue #100)."""
    widest: list[int] = []
    privates: list[int] = []
    real_width, real_dated = pipeline.bin_width, pipeline.dated_cumulative

    def width(lifetimes: Any, wide: int) -> int:
        widest.append(wide)
        return int(real_width(lifetimes, wide))

    def dated(*args: Any, **kwargs: Any) -> Any:
        privates.append(args[4])
        return real_dated(*args, **kwargs)

    monkeypatch.setattr(pipeline, "bin_width", width)
    monkeypatch.setattr(pipeline, "dated_cumulative", dated)
    p = portfolio(event(lifetime=Weibull(2.0, Duration.from_years(2))), rate=0.05)
    long = {"horizon": Duration.from_years(60)}
    forecast(p, settings(**long), kernels())
    assert set(widest) == {91}  # a quarter of a year in days
    default_private = max(privates)
    assert default_private > 4098
    widest.clear()
    privates.clear()
    forecast(p, settings(**long, dated_bin_days=30.0, dated_money_points=4096), kernels())
    assert set(widest) == {30}
    assert 0 < max(privates) <= 4096 + 2
    widest.clear()
    forecast(p, settings(**long, time_step=Step.WEEK, dated_bin_days=28.0), kernels())
    assert set(widest) == {4}  # in time steps: four weeks
    widest.clear()
    forecast(p, settings(**long, time_step=Step.WEEK, dated_bin_days=34.0), kernels())
    assert set(widest) == {4}  # never wider than asked: 4.86 weeks round down


def test_too_small_a_private_grid_fails_naming_the_setting() -> None:
    p = portfolio(event(lifetime=Weibull(3.0, Duration.from_years(8))), rate=0.15)
    with pytest.raises(ForecastFailedError, match="dated_money_points"):
        forecast(p, settings(horizon=Duration.from_years(60), dated_money_points=12_000), kernels())
