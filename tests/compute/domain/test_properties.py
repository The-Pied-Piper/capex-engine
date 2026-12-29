"""Properties of `forecast()` over random portfolios (issue #43), with Hypothesis.

Each test draws a small portfolio (one to three events, Weibull, lognormal or certain
lifetimes, a current age, a quantity, a cost, a category, an inflation rate, a horizon) and
checks a rule that must hold for every portfolio, not for a hand-picked one:

- the probabilities of a lifetime add up to at most 1, and the chance of "n or more
  replacements" grows with time and shrinks with n;
- every spend distribution has a CDF that never decreases, and `quantile` and `cdf` are inverses
  of each other (up to the flat and vertical stretches of a stored table);
- the expected spend of the periods adds up to the expected cumulative spend, and an event's
  share of it (its driver) adds up to the whole.

Time budget: a fixed number of examples (`EXAMPLES`) on the weekly grid, a horizon of at most 12
years and at most three events, and every example has a deadline of 120 s (the file takes
about 25 s in one process). The
examples are derived from each test's source, not random, so a run in CI is the run on a laptop.
Hypothesis's example database is off. To search further, raise `EXAMPLES` and set
`derandomize=False` for a run. A counterexample found that way is added to the test as an
`@example(...)` (from `hypothesis`) with a comment naming the finding, so it stays a regression
test instead of living in a file nobody commits.

The sums of the last property agree by design (architecture.md, "How the calculation works",
steps 4 and 6). Their slack is for what the calculation cuts or rounds: the 12-digit output, and
the probability trimmed from the tails (`tail_tolerance`), which matters when a replacement is
very unlikely. It is written next to the check.
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from capex_engine.base.distribution import Distribution
from capex_engine.base.families.dirac import Dirac
from capex_engine.base.families.lognormal import Lognormal
from capex_engine.base.families.weibull import Weibull
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.compute.domain.discretiser import discretise_lifetimes
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.kernel import KernelRegistry
from capex_engine.compute.domain.renewal import replacement_counts
from capex_engine.distributions.dirac.numerics import DiracKernel
from capex_engine.distributions.lognormal.numerics import LognormalKernel
from capex_engine.distributions.weibull.numerics import WeibullKernel
from capex_engine.forecast.domain.enums import Renewal, Step
from capex_engine.forecast.domain.events import CapexEvent
from capex_engine.forecast.domain.forecast import PeriodDistribution, ReserveForecast
from capex_engine.forecast.domain.inflation import CategoryInflation, InflationModel
from capex_engine.forecast.domain.portfolio import Portfolio
from capex_engine.forecast.domain.settings import ForecastSettings
from tests.forecast_support import forecast

USD = Currency("USD")
START = date(2030, 1, 1)
EXAMPLES = 25
"""Portfolios per property. Fixed, so the run time is."""
TAIL = 1e-9
"""The `tail_tolerance` of `ForecastSettings` by default."""

PROPERTY = settings(
    max_examples=EXAMPLES,
    deadline=timedelta(seconds=120),
    derandomize=True,
    database=None,
    print_blob=True,
)


def kernels() -> KernelRegistry:
    registry = KernelRegistry()
    registry.register("dirac", DiracKernel())
    registry.register("weibull", WeibullKernel())
    registry.register("lognormal", LognormalKernel())
    return registry


def years(count: float) -> Duration:
    return Duration(Decimal(round(count * 365.25)))


# --- random portfolios ------------------------------------------------------------------------


@st.composite
def lifetimes(draw: st.DrawFn) -> Distribution[Duration]:
    kind = draw(st.sampled_from(["dirac", "weibull", "lognormal"]))
    if kind == "dirac":
        return Dirac(years(draw(st.integers(1, 12))))
    if kind == "lognormal":
        return Lognormal(years(draw(st.integers(1, 15))), draw(st.sampled_from([0.2, 0.5, 1.0])))
    return Weibull(
        draw(st.sampled_from([0.8, 1.0, 1.5, 2.0, 3.5, 5.0])),
        years(draw(st.integers(1, 15))),
        years(draw(st.sampled_from([0, 0, 1, 3]))),
    )


@st.composite
def events(draw: st.DrawFn, index: int) -> CapexEvent:
    age = draw(st.sampled_from([0, 0, 1, 4]))
    return CapexEvent(
        id=f"e{index}",
        name=f"e{index}",
        lifetime=draw(lifetimes()),
        cost=Dirac(Money(Decimal(draw(st.integers(100, 100_000))), USD)),
        cost_as_of=START,
        current_age=Dirac(years(age)),
        quantity=draw(st.integers(1, 4)),
        category=draw(st.sampled_from([None, "a", "b"])),
        renewal=Renewal.LIKE_NEW,
        origin=None,
    )


@st.composite
def portfolios(draw: st.DrawFn) -> Portfolio:
    count = draw(st.integers(1, 3))
    rate = draw(st.sampled_from(["0", "0.02", "0.05", "-0.01"]))
    return Portfolio(
        tuple(draw(events(i)) for i in range(count)),
        InflationModel(
            economy=Dirac(Rate(rate)),
            categories={
                "a": CategoryInflation(Dirac(Rate("0.01"))),
                "b": CategoryInflation(Dirac(Rate("-0.005"))),
            },
        ),
    )


horizons = st.integers(3, 12)
"""Years."""


def run(portfolio: Portfolio, horizon: int) -> ReserveForecast:
    config = ForecastSettings(
        start=START, horizon=years(horizon), currency=USD, time_step=Step.WEEK
    )
    return forecast(portfolio, config, kernels())


def tables(result: ReserveForecast) -> list[PeriodDistribution]:
    return [*result.per_period, *result.cumulative]


# --- probabilities add up to at most 1 --------------------------------------------------------


@PROPERTY
@given(portfolios(), horizons)
def test_lifetime_probabilities_add_up_to_at_most_one(portfolio: Portfolio, horizon: int) -> None:
    grid = Grid(Unit.TIME, 7.0, round(horizon * 365.25 / 7) + 1)
    for e in portfolio.events:
        both = discretise_lifetimes(e.lifetime, e.current_age, kernels(), grid, TAIL)
        for pmf in (both.first, both.later):
            assert (pmf.probabilities >= 0).all()
            assert pmf.total <= 1 + 1e-9
        counts = replacement_counts(both, TAIL).at_least
        assert (counts >= -1e-12).all()
        assert (counts <= 1 + 1e-9).all()
        assert (counts[:, 1:] >= counts[:, :-1] - 1e-12).all(), "grows with time"
        assert (counts[1:] <= counts[:-1] + 1e-12).all(), "shrinks with the count"


# --- the CDF never decreases, and quantile and cdf are inverses -------------------------------


@PROPERTY
@given(portfolios(), horizons)
def test_every_cdf_never_decreases(portfolio: Portfolio, horizon: int) -> None:
    for d in tables(run(portfolio, horizon)):
        amounts = [m.amount for _, m in d.table]
        probs = [p for p, _ in d.table]
        assert all(0.0 <= p <= 1.0 for p in probs)
        low, high = amounts[0], amounts[-1]
        grid = [low + (high - low) * Decimal(i) / 10 for i in range(11)]
        values = [d.cdf(Money(x, USD)) for x in grid]
        assert all(b >= a for a, b in zip(values, values[1:], strict=False))
        assert d.cdf(Money(low - 1, USD)) == 0.0
        assert d.cdf(Money(high, USD)) == 1.0


PS = [0.0, 0.05, 0.5, 0.95, 1.0]


@PROPERTY
@given(portfolios(), horizons)
def test_quantile_and_cdf_are_inverses(portfolio: Portfolio, horizon: int) -> None:
    """`quantile` never decreases in p, and `cdf(quantile(p)) >= p`: the quantile is the smallest
    amount with at least p of the probability, and a jump in spend (a certain replacement) is a
    vertical stretch of the table, so `cdf` there is above p, never below. The other direction,
    `quantile(cdf(x)) <= x`, is the same statement read from the amount. The slack is the table
    interpolation's float error (1e-9 of probability, 1e-6 of the amount's span)."""
    for d in tables(run(portfolio, horizon)):
        quantiles = [d.quantile(p) for p in PS]
        assert all(b >= a for a, b in zip(quantiles, quantiles[1:], strict=False))
        span = d.table[-1][1].amount - d.table[0][1].amount
        for p, q in zip(PS, quantiles, strict=True):
            assert d.cdf(q) >= p - 1e-9, f"cdf(quantile({p})) = {d.cdf(q)}"
        for i in range(0, 11, 2):
            x = Money(d.table[0][1].amount + span * Decimal(i) / 10, USD)
            assert d.quantile(d.cdf(x)).amount <= x.amount + span * Decimal("1e-6")


# --- spend adds up ----------------------------------------------------------------------------


def rare_failure() -> Portfolio:
    """Regression: a lifetime that almost surely outlasts the horizon (lognormal, median 13 years,
    horizon 4), so the spend is the 1e-9 tail the calculation cuts, a large share of a tiny
    expected spend. A slack relative to the spend alone failed here (found by the correctness
    review of the first version of this test); the engine was right and the allowance wrong."""
    e = CapexEvent(
        id="e0",
        name="e0",
        lifetime=Lognormal(years(13), 0.2),
        cost=Dirac(Money(Decimal(100), USD)),
        cost_as_of=START,
        current_age=Dirac(years(0)),
        quantity=1,
        category=None,
        renewal=Renewal.LIKE_NEW,
        origin=None,
    )
    return Portfolio((e,), InflationModel(economy=Dirac(Rate("0")), categories={}))


@PROPERTY
@example(rare_failure(), 4)
@given(portfolios(), horizons)
def test_period_spend_adds_up_to_cumulative_spend(portfolio: Portfolio, horizon: int) -> None:
    """The expected spend of the periods up to k adds up to the expected cumulative spend at k,
    and the event drivers add up to the expected spend of their period. Both agree by design; the
    slack is for what the calculation cuts and rounds: 1e-5 of the largest cumulative spend for
    the rounding of the output, plus `tail_tolerance` of the whole portfolio's replacement cost
    for the probability cut from the tails (it matters when a replacement is very unlikely)."""
    result = run(portfolio, horizon)
    assert len(result.per_period) == len(result.cumulative)
    total_cost = 0.0
    for e in portfolio.events:
        assert isinstance(e.cost, Dirac)  # the strategy draws certain costs only
        total_cost += float(e.cost.value.amount) * e.quantity
    slack = 1e-5 * float(result.cumulative[-1].expected.amount) + TAIL * total_cost
    running = 0.0
    for per, cum in zip(result.per_period, result.cumulative, strict=True):
        running += float(per.expected.amount)
        assert running == pytest.approx(float(cum.expected.amount), abs=slack)
        for d in (per, cum):
            drivers = sum(float(m.amount) for m in d.drivers.values())
            assert drivers == pytest.approx(float(d.expected.amount), abs=slack)
            assert set(d.drivers) == {e.id for e in portfolio.events}
