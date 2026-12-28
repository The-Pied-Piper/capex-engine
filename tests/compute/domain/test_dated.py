"""The cumulative view priced by date (`dated.py`, issue #80).

The accuracy against the Monte Carlo oracle is in `test_monte_carlo.py`. Here: the cumulative
mean is the sum of the period means (the bins and the private money grid do not move it), the
time bins and the recursion behave, and the errors are raised.
"""

import dataclasses
from datetime import date
from decimal import Decimal
from typing import Any

import numpy as np
import pytest
from numpy.typing import NDArray

from capex_engine.base.families.dirac import Dirac
from capex_engine.base.families.weibull import Weibull
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.compute.domain.dated import (
    MAX_BINS,
    BinnedLifetimes,
    bin_lifetimes,
    bin_width,
    dated_cumulative,
    is_narrow,
)
from capex_engine.compute.domain.discretiser import Lifetimes
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.pmf import Pmf
from capex_engine.compute.domain.window import SpendWindow
from capex_engine.forecast.domain.enums import Period, Renewal, Step, View
from capex_engine.forecast.domain.events import CapexEvent
from capex_engine.forecast.domain.inflation import InflationModel
from capex_engine.forecast.domain.portfolio import Portfolio
from capex_engine.forecast.domain.settings import ForecastSettings
from tests.compute.domain.monte_carlo import UniformLifetime, UniformRate, kernels
from tests.forecast_support import forecast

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


def settings(horizon: int = 30, **changes: Any) -> ForecastSettings:
    return ForecastSettings(start=START, horizon=years(horizon), currency=USD, **changes)


SPREAD = UniformLifetime(Duration(Decimal(8 * 365)), Duration(Decimal(14 * 365)))


def lifetimes(first: list[float], later: list[float]) -> Lifetimes:
    grid = Grid(Unit.TIME, 1.0, len(first))
    return Lifetimes(Pmf(grid, np.array(first)), Pmf(grid, np.array(later)))


def means_agree(p: Portfolio, horizon: int = 30, rel: float = 0.002, **changes: Any) -> None:
    """The mean cumulative spend at every period end is the sum of the period means, which are
    exact: the bins of the recursion are brought back to it."""
    result = forecast(p, settings(horizon, **changes), kernels())
    running = 0.0
    for per_period, cumulative in zip(result.per_period, result.cumulative, strict=True):
        running += float(per_period.expected.amount)
        assert float(cumulative.expected.amount) == pytest.approx(running, rel=rel, abs=2)


def test_a_view_asked_alone_is_built_alone() -> None:
    p = portfolio(event(SPREAD))
    both = forecast(p, settings(), kernels())
    per_period = forecast(p, settings(views=frozenset({View.PER_PERIOD})), kernels())
    cumulative = forecast(p, settings(views=frozenset({View.CUMULATIVE})), kernels())
    assert per_period.cumulative == () and per_period.per_period == both.per_period
    assert cumulative.per_period == () and cumulative.cumulative == both.cumulative


@pytest.mark.parametrize(
    "lifetime, rate",
    [
        (SPREAD, "0.03"),
        (Weibull(0.5, years(8)), "0.05"),  # fails early: much of its mass ends in the first bin
        (Weibull(1.0, Duration(Decimal(440))), "0.03"),  # a tenth of it ends within a bin
        (Weibull(1.0, Duration(Decimal(457))), "0.03"),  # a lifetime of a few hundred days
        (Weibull(0.9, years(2)), "0.03"),  # replaced many times, early failures
        (Weibull(3.0, years(8)), "0.05"),
    ],
)
def test_the_cumulative_mean_is_the_sum_of_the_period_means(lifetime: object, rate: str) -> None:
    means_agree(portfolio(event(lifetime), rate=Dirac(Rate(rate))))


def test_the_mean_is_exact_when_the_rate_is_uncertain() -> None:
    means_agree(portfolio(event(SPREAD), rate=UniformRate(Rate("0.01"), Rate("0.05"))))


def test_the_mean_is_exact_for_a_cost_dated_after_the_start() -> None:
    """The spends found on the way are priced from the start, not from the cost's date."""
    late = dataclasses.replace(event(SPREAD), cost_as_of=date(2048, 1, 1))
    means_agree(portfolio(late, rate=Dirac(Rate("0.05"))))


def test_a_certain_lifetime_with_an_uncertain_age_is_priced_by_date() -> None:
    p = portfolio(event(Dirac(years(10))))
    aged = dataclasses.replace(p.events[0], current_age=UniformLifetime(days(0), days(365)))
    means_agree(Portfolio((aged,), p.inflation))


def test_without_inflation_the_spend_is_a_count_of_costs() -> None:
    p = portfolio(event(SPREAD), rate=Dirac(Rate("0")))
    means_agree(p)
    top = forecast(p, settings(), kernels()).cumulative[-1]
    assert float(top.quantile(0.5).amount) == pytest.approx(3000, abs=1001)  # three or four lives
    assert float(top.quantile(0.99).amount) <= 5000


def test_the_upper_quantiles_read_what_the_simulation_does() -> None:
    """The issue's case (uniform 8 to 14 years, 30 years, 3%): the simulation's P95 is 5,499 and
    P99 5,650 (200,000 paths); one factor read them 7% and 9.5% low (architecture.md, step 4)."""
    top = forecast(portfolio(event(SPREAD)), settings(), kernels()).cumulative[-1]
    assert float(top.quantile(0.95).amount) == pytest.approx(5499, rel=0.02)
    assert float(top.quantile(0.99).amount) == pytest.approx(5650, rel=0.02)


@pytest.mark.parametrize(
    "changes",
    [{"time_step": Step.WEEK}, {"time_step": Step.MONTH}, {"report_period": Period.MONTH}],
)
def test_the_weekly_and_monthly_steps_and_monthly_periods_work(changes: dict[str, Any]) -> None:
    p = portfolio(event(SPREAD))
    daily = forecast(p, settings(), kernels()).cumulative[-1]
    result = forecast(p, settings(**changes), kernels())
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


def test_a_later_lifetime_that_ends_at_once_keeps_its_mass_in_the_first_bin() -> None:
    size = 1000
    later = np.full(size, 0.0)
    later[0:3] = 0.001  # 0.3% ends within the first bin
    later[500] = 1.0 - later.sum()
    binned = bin_lifetimes(lifetimes(list(later), list(later)), 100)
    assert binned is not None and binned.width == 100
    assert binned.later.mass[0] == pytest.approx(0.003)
    assert binned.later.at[0] == pytest.approx(1.0)  # their mean time, in points
    assert binned.later.mass.sum() == pytest.approx(1.0)


def test_bins_are_halved_while_too_much_of_a_lifetime_ends_in_the_first() -> None:
    size = 1000
    often = np.zeros(size)
    often[10] = 0.5  # in the first bin of width 100 (points up to 49), not in one of width 16
    often[500] = 0.5
    binned = bin_lifetimes(lifetimes(list(often), list(often)), 100)
    assert binned is not None and binned.width < 100
    assert binned.later.mass[0] <= 0.3


def test_a_lifetime_that_ends_within_a_point_too_often_is_not_binned() -> None:
    size = 1000
    zero = np.zeros(size)
    zero[0] = 0.5
    zero[500] = 0.5
    assert bin_lifetimes(lifetimes(list(zero), list(zero)), 100) is None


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


def test_replacements_at_once_are_followed_by_more() -> None:
    """A lifetime of 0 points with probability 0.2 and of 50 with 0.8, cost 1, horizon 60, no
    inflation. The replacements at 0 come in a run (a geometric number with mean 0.25), then the
    one at 50, then another run at 50 (mean 0.25): 1.5 replacements."""
    size = 120
    pmf = np.zeros(size)
    pmf[0], pmf[50] = 0.2, 0.8
    binned = binned_at_one(pmf)
    ones = np.ones(size)
    found = dated_cumulative(binned, ones, ones, SpendWindow(1, np.ones(1)), 40, [60], 1e-6, 1e-15)
    assert found[0].mean_index() == pytest.approx(1.5, rel=1e-6)


def days(count: int) -> Duration:
    return Duration(Decimal(count))


@pytest.mark.parametrize(
    "lifetime",
    [Dirac(days(3652)), Dirac(days(1826)), Dirac(years(15)), Dirac(days(3650))],
)
def test_a_certain_lifetime_is_priced_by_count(lifetime: object) -> None:
    """Whole-year lives meet the period ends, where bins would blur a replacement: the number of
    replacements by any date is certain, one factor is exact, and the mean is too."""
    means_agree(portfolio(event(lifetime)), rel=1e-9)


@pytest.mark.parametrize("rate", ["0.03", "0.05"])
def test_lifetimes_that_fit_one_more_replacement_than_counted_are_not_refused(rate: str) -> None:
    """Uniform 5,479 to 10,957 days: the bins can place one replacement more than step 2 counted."""
    means_agree(portfolio(event(UniformLifetime(days(5479), days(10957))), Dirac(Rate(rate))))


def test_a_lifetime_spread_over_a_few_months_is_priced_by_date() -> None:
    """Uniform 3,600 to 3,690 days at 5%: ten years, give or take a month, so by year 30 it is
    three replacements or two; the simulation reads P50 8,546 and P99 8,616 (200,000 paths), one
    factor 8,054 at every level."""
    p = portfolio(event(UniformLifetime(days(3600), days(3690))), rate=Dirac(Rate("0.05")))
    by_date = forecast(p, settings(), kernels()).cumulative[-1]
    assert float(by_date.quantile(0.5).amount) == pytest.approx(8546, rel=0.02)
    assert float(by_date.quantile(0.99).amount) == pytest.approx(8616, rel=0.02)


def test_a_lifetime_spread_over_a_few_days_is_binned_at_single_points() -> None:
    size = 10958
    few = np.zeros(size)
    few[3651:3655] = 0.25
    assert bin_width(lifetimes(list(few), list(few)), 91) == 1


@pytest.mark.parametrize(
    "lifetime", [UniformLifetime(days(3651), days(3654)), UniformLifetime(days(5478), days(5480))]
)
def test_a_lifetime_spread_over_a_few_days_keeps_the_mean_exact(lifetime: object) -> None:
    """The replacement lands on one side of a period end or the other: the mean is the sum of the
    period means, and the quantiles show the two outcomes, which one factor cannot."""
    means_agree(portfolio(event(lifetime), rate=Dirac(Rate("0.05"))), rel=0.001)


def test_a_thin_tailed_lifetime_on_a_few_days_is_binned_at_single_points() -> None:
    """Weibull(2000, 1826 days) holds all but 1e-6 of its probability on a few days: its tail
    must not make it look wide, or bins blur it across a period end (mean 16% off)."""
    means_agree(portfolio(event(Weibull(2000.0, days(1826))), rate=Dirac(Rate("0.05"))), 12)


def test_a_lifetime_that_fails_early_and_often_is_priced_by_date() -> None:
    means_agree(portfolio(event(Weibull(1.0, days(182)))))


def test_the_money_grid_is_the_one_without_pricing_by_date() -> None:
    """A $200 asset beside five $1,000,000 ones, and a $1,000,000 one at a money step of $2:
    nothing is refused, and the per-period view is the same with or without the cumulative one."""
    cheap = dataclasses.replace(event(SPREAD), id="c", cost=Dirac(Money(Decimal(200), USD)))
    dear = [
        dataclasses.replace(event(SPREAD), id=f"d{i}", cost=Dirac(Money(Decimal(1_000_000), USD)))
        for i in range(5)
    ]
    big = Portfolio((cheap, *dear), InflationModel(economy=Dirac(Rate("0.03")), categories={}))
    only = frozenset({View.PER_PERIOD})
    assert forecast(big, settings(), kernels()).per_period == (
        forecast(big, settings(views=only), kernels()).per_period
    )
    one = portfolio(dataclasses.replace(event(SPREAD), cost=Dirac(Money(Decimal(1_000_000), USD))))
    assert forecast(one, settings(money_step=Money(Decimal(2), USD)), kernels()).cumulative


def test_a_dear_asset_beside_a_cheap_one_loses_no_probability_without_inflation() -> None:
    """A $47,000 asset and a $70 one at 0%: a private money step covers several portfolio steps,
    so the dear asset's spend must not spill above its own room on the grid, where the sum of
    the two passes the grid's end and is dropped. The mean stays the sum of the period means,
    and the top quantile is the two costs added."""
    dear = dataclasses.replace(
        event(Dirac(Duration(Decimal(10 * 365)))),
        id="d",
        cost=Dirac(Money(Decimal(47_000), USD)),
        current_age=Weibull(2.0, years(5)),
    )
    cheap = dataclasses.replace(
        event(Dirac(Duration(Decimal(5 * 365)))),
        id="c",
        cost=Dirac(Money(Decimal(70), USD)),
        current_age=Dirac(days(400)),
    )
    both = Portfolio((dear, cheap), InflationModel(economy=Dirac(Rate("0")), categories={}))
    means_agree(both, 12)
    last = forecast(both, settings(12), kernels()).cumulative[-1]
    assert last.expected.amount > 47_000
    assert float(last.table[-1][1].amount) >= 47_000
    # Probability is not lost at the top: the P95 is a whole replacement of the dear asset or more
    p95 = next(a for p, a in last.table if p >= 0.95)
    assert float(p95.amount) > 47_000 + 69


def test_many_units_at_a_large_tail_tolerance_keep_their_mean() -> None:
    """The tail a unit's spend leaves out (up to `tail_tolerance` for each replacement counted)
    is kept on its last point, so that 300 units do not lose it 300 times over."""
    p = portfolio(event(Weibull(1.0, Duration(Decimal(1069))), quantity=300), Dirac(Rate("0")))
    means_agree(
        p, 10, rel=5e-3, tail_tolerance=1e-2
    )  # main's own gap is 0.3%; losing it per unit gave 22%
