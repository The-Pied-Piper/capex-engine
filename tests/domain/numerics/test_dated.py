"""Pricing the cumulative view by date (`InflationPricing.BY_DATE`, `dated.py`, issue #80).

The accuracy against the Monte Carlo oracle is in `test_monte_carlo.py`. Here: the default is
untouched, the per-period view does not depend on the setting and the expected spend only to the
tolerances stated in architecture.md (step 4), the time bins and the private money grid behave,
and the errors are raised.
"""

import dataclasses
from datetime import date
from decimal import Decimal
from typing import Any

import numpy as np
import pytest
from numpy.typing import NDArray

from capex_engine.distributions.dirac.model import Dirac
from capex_engine.distributions.weibull.model import Weibull
from capex_engine.domain.model import (
    CapexEvent,
    Currency,
    Duration,
    ForecastSettings,
    InflationModel,
    InflationPricing,
    Money,
    Period,
    Portfolio,
    Rate,
    Renewal,
    Step,
    View,
)
from capex_engine.domain.numerics import Grid, Pmf, Unit, forecast
from capex_engine.domain.numerics.dated import (
    MAX_BINS,
    BinnedLifetimes,
    bin_lifetimes,
    bin_width,
    dated_cumulative,
    is_narrow,
)
from capex_engine.domain.numerics.discretiser import Lifetimes
from capex_engine.domain.numerics.window import SpendWindow
from tests.domain.numerics.monte_carlo import UniformLifetime, UniformRate, kernels

USD = Currency("USD")
START = date(2030, 1, 1)


def years(count: int) -> Duration:
    return Duration.from_years(count)


def event(lifetime: object, *, quantity: int = 1) -> CapexEvent:
    return CapexEvent(
        id="a",
        name="a",
        lifetime=lifetime,  # type: ignore[arg-type]
        cost=Dirac(Money(Decimal(1000), USD)),
        cost_as_of=START,
        current_age=Dirac(Duration(Decimal(0))),
        quantity=quantity,
        category=None,
        renewal=Renewal.LIKE_NEW,
        origin=None,
    )


def portfolio(item: CapexEvent, rate: object = None) -> Portfolio:
    economy = Dirac(Rate("0.03")) if rate is None else rate
    return Portfolio((item,), InflationModel(economy=economy, categories={}))  # type: ignore[arg-type]


def settings(pricing: InflationPricing, horizon: int = 30, **changes: Any) -> ForecastSettings:
    return ForecastSettings(
        start=START,
        horizon=years(horizon),
        currency=USD,
        inflation_pricing=pricing,
        **changes,
    )


SPREAD = UniformLifetime(Duration(Decimal(8 * 365)), Duration(Decimal(14 * 365)))


def lifetimes(first: list[float], later: list[float]) -> Lifetimes:
    grid = Grid(Unit.TIME, 1.0, len(first))
    return Lifetimes(Pmf(grid, np.array(first)), Pmf(grid, np.array(later)))


def test_the_default_prices_by_average() -> None:
    assert (
        ForecastSettings(start=START, horizon=years(1), currency=USD).inflation_pricing
        is InflationPricing.AVERAGE
    )


def test_the_other_views_and_the_mean_do_not_depend_on_the_pricing() -> None:
    p = portfolio(event(SPREAD, quantity=2))
    average = forecast(p, settings(InflationPricing.AVERAGE), kernels())
    by_date = forecast(p, settings(InflationPricing.BY_DATE), kernels())
    assert by_date.per_period == average.per_period
    for a, b in zip(average.cumulative, by_date.cumulative, strict=True):
        assert float(b.expected.amount) == pytest.approx(float(a.expected.amount), rel=0.01, abs=2)


def test_a_view_asked_alone_is_built_alone() -> None:
    p = portfolio(event(SPREAD))
    both = forecast(p, settings(InflationPricing.BY_DATE), kernels())
    per_period = forecast(
        p, settings(InflationPricing.BY_DATE, views=frozenset({View.PER_PERIOD})), kernels()
    )
    cumulative = forecast(
        p, settings(InflationPricing.BY_DATE, views=frozenset({View.CUMULATIVE})), kernels()
    )
    assert per_period.cumulative == () and per_period.per_period == both.per_period
    assert cumulative.per_period == () and cumulative.cumulative == both.cumulative


def test_pricing_by_date_raises_the_upper_quantiles_the_way_the_gap_says() -> None:
    """The default reads the P95 of the issue's case about 7% low (architecture.md, step 4);
    priced by date it reads the simulation's: about 10.96 times the cost at 3%."""
    p = portfolio(event(SPREAD))
    average = forecast(p, settings(InflationPricing.AVERAGE), kernels()).cumulative[-1]
    by_date = forecast(p, settings(InflationPricing.BY_DATE), kernels()).cumulative[-1]
    assert float(by_date.quantile(0.95).amount) > 1.05 * float(average.quantile(0.95).amount)
    assert float(by_date.quantile(0.99).amount) > 1.07 * float(average.quantile(0.99).amount)


def test_without_inflation_both_pricings_agree() -> None:
    p = portfolio(event(SPREAD), rate=Dirac(Rate("0")))
    average = forecast(p, settings(InflationPricing.AVERAGE), kernels()).cumulative[-1]
    by_date = forecast(p, settings(InflationPricing.BY_DATE), kernels()).cumulative[-1]
    for level in (0.5, 0.9, 0.99):
        a, b = float(average.quantile(level).amount), float(by_date.quantile(level).amount)
        assert b == pytest.approx(a, abs=1000.5)  # within a replacement's cost


def test_an_uncertain_rate_is_priced_by_date_in_every_scenario() -> None:
    p = portfolio(event(SPREAD), rate=UniformRate(Rate("0.01"), Rate("0.05")))
    average = forecast(p, settings(InflationPricing.AVERAGE), kernels()).cumulative[-1]
    by_date = forecast(p, settings(InflationPricing.BY_DATE), kernels()).cumulative[-1]
    assert float(by_date.expected.amount) == pytest.approx(float(average.expected.amount), rel=0.01)
    assert float(by_date.quantile(0.99).amount) > float(average.quantile(0.99).amount)


@pytest.mark.parametrize(
    "changes",
    [{"time_step": Step.WEEK}, {"time_step": Step.MONTH}, {"report_period": Period.MONTH}],
)
def test_the_weekly_and_monthly_steps_and_monthly_periods_work(changes: dict[str, Any]) -> None:
    p = portfolio(event(SPREAD))
    daily = forecast(p, settings(InflationPricing.BY_DATE), kernels()).cumulative[-1]
    result = forecast(p, settings(InflationPricing.BY_DATE, **changes), kernels())
    assert float(result.cumulative[-1].quantile(0.95).amount) == pytest.approx(
        float(daily.quantile(0.95).amount), rel=0.03
    )


# --- the bins ---------------------------------------------------------------------------------


def test_a_certain_lifetime_gets_fine_bins_and_a_spread_one_the_widest() -> None:
    size = 10958
    certain = np.zeros(size)
    certain[3287] = 1.0
    spread = np.full(size, 1.0 / size)
    assert bin_width(lifetimes(list(certain), list(certain)), 91) == 1
    wide_enough = np.zeros(size)
    wide_enough[3000:3100] = 0.01  # a hundred days: well over eight of the finest bins
    assert bin_width(lifetimes(list(wide_enough), list(wide_enough)), 91) >= -(-size // MAX_BINS)
    assert bin_width(lifetimes(list(spread), list(spread)), 91) == 91
    assert bin_width(lifetimes(list(spread), list(spread)), 1) == 1  # a coarse time step


def test_a_later_lifetime_that_ends_at_once_is_counted_one_bin_later() -> None:
    size = 1000
    later = np.full(size, 0.0)
    later[0:3] = 0.001  # 0.3% ends within the first bin
    later[500] = 1.0 - later.sum()
    binned = bin_lifetimes(lifetimes(list(later), list(later)), 100)
    assert binned is not None and binned.width == 100
    assert binned.later.mass[0] == 0.0
    assert binned.later.mass[1] == pytest.approx(0.003)
    assert binned.later.mass.sum() == pytest.approx(1.0)


def test_a_lifetime_that_fails_early_and_often_is_not_binned() -> None:
    size = 1000
    later = np.zeros(size)
    later[1] = 0.05
    later[500] = 0.95
    assert bin_lifetimes(lifetimes(list(later), list(later)), 100) is not None
    often = np.zeros(size)
    often[1] = 0.2
    often[500] = 0.8
    assert bin_lifetimes(lifetimes(list(often), list(often)), 100) is None


def test_narrow_lifetimes_are_found() -> None:
    size = 1000
    certain = np.zeros(size)
    certain[300] = 1.0
    spread = np.full(size, 1.0 / size)
    few = np.zeros(size)
    few[300:303] = 1.0 / 3
    neighbours = np.zeros(size)
    neighbours[300:302] = 0.5
    assert not is_narrow(lifetimes(list(neighbours), list(neighbours)))
    assert is_narrow(lifetimes(list(certain), list(certain)))
    assert not is_narrow(lifetimes(list(certain), list(spread)))
    assert not is_narrow(lifetimes(list(spread), list(certain)))
    assert not is_narrow(lifetimes(list(few), list(few)))  # a few days is not certain


# --- the recursion ----------------------------------------------------------------------------


def binned_at_one(pmf: NDArray[np.float64]) -> BinnedLifetimes:
    found = bin_lifetimes(lifetimes(list(pmf), list(pmf)), 1)
    assert found is not None
    return found


def test_a_certain_lifetime_and_no_inflation_is_a_count_of_costs() -> None:
    """Lifetime 100 points, cost 3 money points, horizon 350: three replacements at 100, 200, 300,
    every one priced at 1."""
    size = 400
    certain = np.zeros(size)
    certain[100] = 1.0
    binned = binned_at_one(certain)
    ones = np.ones(size)
    cost = SpendWindow(3, np.ones(1))
    found = dated_cumulative(binned, ones, ones, cost, 20, [99, 100, 199, 200, 350], 1e-9, 0.0)
    means = [w.mean_index() for w in found]
    assert means == pytest.approx([0.0, 3.0, 3.0, 6.0, 9.0])


def test_inflation_prices_each_replacement_at_its_own_date() -> None:
    """Replacements at 100 and 200 with factors 2 and 4 (from the cost's date), and the second
    one's factor from the first's: 2 again. The cost is 1 money point: 2 + 2 * 2 = 6."""
    size = 400
    certain = np.zeros(size)
    certain[100] = 1.0
    binned = binned_at_one(certain)
    first = np.full(size, 2.0)
    later = np.full(size, 2.0)
    found = dated_cumulative(binned, first, later, SpendWindow(1, np.ones(1)), 40, [250], 1e-9, 0.0)
    assert found[0].mean_index() == pytest.approx(6.0)


def test_the_money_grid_too_small_for_the_spend_is_refused() -> None:
    size = 400
    certain = np.zeros(size)
    certain[10] = 1.0
    binned = binned_at_one(certain)
    ones = np.ones(size)
    with pytest.raises(ValueError, match="passes the end of the money grid"):
        dated_cumulative(binned, ones, ones, SpendWindow(5, np.ones(1)), 20, [390], 1e-9, 0.0)


def test_a_weibull_asset_agrees_with_the_default_where_the_default_is_exact() -> None:
    """With a rate of 0 there is no gap to close: the two pricings give one distribution."""
    p = portfolio(event(Weibull(3.0, years(8))), rate=Dirac(Rate("0")))
    average = forecast(p, settings(InflationPricing.AVERAGE), kernels())
    by_date = forecast(p, settings(InflationPricing.BY_DATE), kernels())
    for a, b in zip(average.cumulative, by_date.cumulative, strict=True):
        assert float(b.expected.amount) == pytest.approx(float(a.expected.amount), rel=0.01, abs=2)


def test_settings_are_frozen_with_the_pricing() -> None:
    s = settings(InflationPricing.BY_DATE)
    assert dataclasses.replace(s, inflation_pricing=InflationPricing.AVERAGE).inflation_pricing is (
        InflationPricing.AVERAGE
    )


def days(count: int) -> Duration:
    return Duration(Decimal(count))


@pytest.mark.parametrize(
    "lifetime",
    [Dirac(days(3652)), Dirac(days(1826)), Dirac(years(15)), Dirac(days(3650))],
)
def test_a_certain_lifetime_is_priced_as_by_average_is(lifetime: object) -> None:
    """Whole-year lives meet the period ends, where bins would blur a replacement: the one factor
    is exact for them, so the two pricings give the same forecast."""
    p = portfolio(event(lifetime))
    assert forecast(p, settings(InflationPricing.BY_DATE), kernels()) == forecast(
        p, settings(InflationPricing.AVERAGE), kernels()
    )


def test_lifetimes_that_fit_one_more_replacement_than_counted_are_not_refused() -> None:
    """Uniform 5,479 to 10,957 days: the bins can place one replacement more than step 2 counted."""
    p = portfolio(event(UniformLifetime(days(5479), days(10957))))
    average = forecast(p, settings(InflationPricing.AVERAGE), kernels()).cumulative[-1]
    by_date = forecast(p, settings(InflationPricing.BY_DATE), kernels()).cumulative[-1]
    assert float(by_date.expected.amount) == pytest.approx(float(average.expected.amount), rel=0.01)
    assert float(by_date.quantile(0.95).amount) > float(average.quantile(0.95).amount)


def test_a_cost_dated_after_the_start_is_not_refused() -> None:
    """The spends found on the way are priced from the start, not from the cost's date."""
    late = dataclasses.replace(event(SPREAD), cost_as_of=date(2048, 1, 1))
    p = portfolio(late, rate=Dirac(Rate("0.05")))
    average = forecast(p, settings(InflationPricing.AVERAGE), kernels()).cumulative[-1]
    by_date = forecast(p, settings(InflationPricing.BY_DATE), kernels()).cumulative[-1]
    assert float(by_date.expected.amount) == pytest.approx(float(average.expected.amount), rel=0.01)


def test_an_event_that_fails_early_often_keeps_to_the_bins_and_scalings_it_is_given() -> None:
    p = portfolio(event(Weibull(0.9, years(8))))
    by_date = forecast(p, settings(InflationPricing.BY_DATE), kernels()).cumulative[-1]
    average = forecast(p, settings(InflationPricing.AVERAGE), kernels()).cumulative[-1]
    assert float(by_date.expected.amount) == pytest.approx(float(average.expected.amount), rel=0.01)


def test_the_wide_ticket_case_at_five_percent_is_not_refused() -> None:
    p = portfolio(event(UniformLifetime(days(5479), days(10957))), rate=Dirac(Rate("0.05")))
    by_date = forecast(p, settings(InflationPricing.BY_DATE), kernels()).cumulative[-1]
    average = forecast(p, settings(InflationPricing.AVERAGE), kernels()).cumulative[-1]
    assert float(by_date.quantile(0.99).amount) > 1.2 * float(average.quantile(0.99).amount)


def test_a_lifetime_spread_over_a_few_months_is_priced_by_date_not_by_average() -> None:
    """Uniform 3,600 to 3,690 days at 5%: ten years, give or take a month, so by year 30 it is
    three replacements or two; the simulation reads P50 8,546 and P99 8,616 (200,000 paths), the
    one factor 8,054 at every level."""
    p = portfolio(event(UniformLifetime(days(3600), days(3690))), rate=Dirac(Rate("0.05")))
    by_date = forecast(p, settings(InflationPricing.BY_DATE), kernels()).cumulative[-1]
    assert float(by_date.quantile(0.5).amount) == pytest.approx(8546, rel=0.02)
    assert float(by_date.quantile(0.99).amount) == pytest.approx(8616, rel=0.02)


def test_a_certain_lifetime_with_an_uncertain_age_is_priced_by_date() -> None:
    p = portfolio(event(Dirac(years(10))))
    aged = dataclasses.replace(p.events[0], current_age=UniformLifetime(days(0), days(365)))
    q = Portfolio((aged,), p.inflation)
    by_date = forecast(q, settings(InflationPricing.BY_DATE), kernels()).cumulative[-1]
    average = forecast(q, settings(InflationPricing.AVERAGE), kernels()).cumulative[-1]
    assert float(by_date.expected.amount) == pytest.approx(float(average.expected.amount), rel=0.01)


def test_a_lifetime_spread_over_a_few_days_is_binned_at_single_points() -> None:
    size = 10958
    few = np.zeros(size)
    few[3651:3655] = 0.25
    assert bin_width(lifetimes(list(few), list(few)), 91) == 1


@pytest.mark.parametrize(
    "lifetime", [UniformLifetime(days(3651), days(3654)), UniformLifetime(days(5478), days(5480))]
)
def test_a_lifetime_spread_over_a_few_days_keeps_the_mean_exact(lifetime: object) -> None:
    """The replacement lands on one side of a period end or the other: the mean stays that of the
    default, and the quantiles show the two outcomes, which the one factor cannot."""
    p = portfolio(event(lifetime), rate=Dirac(Rate("0.05")))
    average = forecast(p, settings(InflationPricing.AVERAGE), kernels())
    by_date = forecast(p, settings(InflationPricing.BY_DATE), kernels())
    for a, b in zip(average.cumulative, by_date.cumulative, strict=True):
        assert float(b.expected.amount) == pytest.approx(float(a.expected.amount), rel=0.002, abs=2)
    assert float(by_date.cumulative[-1].quantile(0.95).amount) > 1.1 * float(
        average.cumulative[-1].quantile(0.95).amount
    )


def test_the_per_period_view_alone_does_not_depend_on_the_pricing() -> None:
    p = portfolio(event(SPREAD))
    only = frozenset({View.PER_PERIOD})
    assert forecast(p, settings(InflationPricing.BY_DATE, views=only), kernels()) == forecast(
        p, settings(InflationPricing.AVERAGE, views=only), kernels()
    )


def test_a_thin_tailed_lifetime_on_a_few_days_is_binned_at_single_points() -> None:
    """Weibull(2000, 1826 days) holds all but 1e-6 of its probability on a few days: its tail
    must not make it look wide, or bins blur it across a period end (mean 16% off)."""
    p = portfolio(event(Weibull(2000.0, days(1826))), rate=Dirac(Rate("0.05")))
    average = forecast(p, settings(InflationPricing.AVERAGE, 12), kernels())
    by_date = forecast(p, settings(InflationPricing.BY_DATE, 12), kernels())
    for a, b in zip(average.cumulative, by_date.cumulative, strict=True):
        assert float(b.expected.amount) == pytest.approx(float(a.expected.amount), rel=0.005, abs=2)


def test_a_lifetime_that_fails_early_and_often_is_priced_as_by_average_is() -> None:
    p = portfolio(event(Weibull(1.0, days(182))))
    assert forecast(p, settings(InflationPricing.BY_DATE), kernels()) == forecast(
        p, settings(InflationPricing.AVERAGE), kernels()
    )


def test_pricing_by_date_refuses_nothing_the_default_accepts_and_leaves_per_period_alone() -> None:
    """A $200 asset beside five $1,000,000 ones, and a $1,000,000 one at a money step of $2:
    the money grid is the default's, so what the default accepts is accepted and the per-period
    view is identical."""
    cheap = dataclasses.replace(event(SPREAD), id="c", cost=Dirac(Money(Decimal(200), USD)))
    dear = [
        dataclasses.replace(event(SPREAD), id=f"d{i}", cost=Dirac(Money(Decimal(1_000_000), USD)))
        for i in range(5)
    ]
    big = Portfolio((cheap, *dear), InflationModel(economy=Dirac(Rate("0.03")), categories={}))
    average = forecast(big, settings(InflationPricing.AVERAGE), kernels())
    by_date = forecast(big, settings(InflationPricing.BY_DATE), kernels())
    assert by_date.per_period == average.per_period
    one = portfolio(dataclasses.replace(event(SPREAD), cost=Dirac(Money(Decimal(1_000_000), USD))))
    step = Money(Decimal(2), USD)
    average = forecast(one, settings(InflationPricing.AVERAGE, money_step=step), kernels())
    by_date = forecast(one, settings(InflationPricing.BY_DATE, money_step=step), kernels())
    assert by_date.per_period == average.per_period
