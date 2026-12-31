"""`forecast()` against a Monte Carlo simulation of the same model (the oracle of issue #19).

The simulator is `monte_carlo.py`. Each case builds a `Portfolio`, runs `forecast()` at daily
steps (the oracle is only meaningful there; the error of the coarser steps is measured in
`test_time_step.py`) and `simulate()` on the same model, and compares the two with `compare()`:
the expected spend of every period, per period and cumulatively, and the P50, P90, P95 and P99
of every period.

Budget and seed: every case plays `PATHS` (200,000) paths from `SEED`. A case takes about 0.2 to
100 s for the pipeline (the long-horizon cases of issue #100 the most, and up to 6 GB of memory)
and under a second to a few seconds for the simulator on one core, so the file takes about
4 minutes on 4 cores; the pytest `-n auto` of the repository spreads the cases further.
The simulator draws only `Generator.random()` uniforms (a stream NumPy does not promise to keep,
but has). The tolerances were set from the gaps measured over several seeds, with a margin, so a
different seed does not fail them either.

Tolerances (`Tolerance` in `monte_carlo.py`): without inflation, an expected spend within 0.6% of
the simulated mean (the money grid rounds each cost up by less than 0.5%) plus four standard
errors, and each quantile within 1% of a band of four standard errors in probability around its
level. With inflation the expected spend stays exact, and the quantiles are held to:

- `PERIOD_GAP` (2%): per-period quantiles. One factor per period, though the factor moves by
  about 3% across a year at 3%: measured up to 1.4% either way at 3% or less, 2.0% in the 4%
  case and 2.7% in the 5% cases (the comparison allows 1% of rounding on top).
- `CUMULATIVE_GAP` (2%): cumulative quantiles, which are priced by date (issues #80 and #100),
  on top of the 1% of rounding, so the comparison allows 3%. Measured over six seeds with the
  private grid of 262,144 points: at most 0.8% (50 years at a rate uniform on 0% to 15%), 0.4% for
  80 years at 5% and 0.4% for a century at 5% at the test's seed. With the old 65,536 points the
  same cases read 2.4% (80 years) and 8.0% (a century). `CENTURY_GAP` (4%) is for the century
  case, whose upper quantiles are read 3.3% off at two of six seeds: the simulation's own
  discreteness, as 262,144 and 1,048,576 points read the same there. `RATE_RULE_GAP` (3%, measured
  2.4%) is for an uncertain rate shared by events whose lifetimes are certain: its gap is the
  16-point rule's, not the grid's. Before issue #80, one factor read the upper quantiles of
  cumulative spend 7% to 29% low for its cases.

Findings are not hidden: a disagreement beyond these tolerances in any other case is a failure.
"""

import dataclasses
from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from capex_engine.base.distribution import Distribution
from capex_engine.base.families.dirac import Dirac
from capex_engine.base.families.weibull import Weibull
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.forecast.domain.enums import Renewal
from capex_engine.forecast.domain.events import CapexEvent
from capex_engine.forecast.domain.inflation import CategoryInflation, InflationModel
from capex_engine.forecast.domain.portfolio import Portfolio
from capex_engine.forecast.domain.settings import ForecastSettings
from tests.compute.domain.monte_carlo import (
    Tolerance,
    UniformLifetime,
    UniformRate,
    WeibullCost,
    compare,
    kernels,
    period_ends,
    simulate,
)
from tests.forecast_support import forecast

PATHS = 200_000
SEED = 20301
PERIOD_GAP = 0.02

USD = Currency("USD")
START = date(2030, 1, 1)


def days(count: int) -> Duration:
    return Duration(Decimal(count))


def years(count: int) -> Duration:
    return Duration.from_years(count)


def usd(amount: int) -> Money:
    return Money(Decimal(amount), USD)


def event(
    id: str,
    lifetime: Distribution[Duration],
    *,
    cost: Distribution[Money] | None = None,
    age: Distribution[Duration] | None = None,
    quantity: int = 1,
    category: str | None = None,
    cost_as_of: date = START,
) -> CapexEvent:
    return CapexEvent(
        id=id,
        name=id,
        lifetime=lifetime,
        cost=cost or Dirac(usd(1000)),
        cost_as_of=cost_as_of,
        current_age=age or Dirac(days(0)),
        quantity=quantity,
        category=category,
        renewal=Renewal.LIKE_NEW,
        origin=None,
    )


def portfolio(
    *events: CapexEvent,
    rate: Distribution[Rate] | str = "0",
    categories: dict[str, CategoryInflation] | None = None,
) -> Portfolio:
    economy = Dirac(Rate(rate)) if isinstance(rate, str) else rate
    return Portfolio(events, InflationModel(economy=economy, categories=categories or {}))


def problems(
    p: Portfolio,
    horizon_years: int,
    tolerance: Tolerance,
    seed: int = SEED,
    **settings_given: Any,
) -> list[str]:
    """What `compare` finds between `forecast()` and the simulation of `p`, at daily steps."""
    settings = ForecastSettings(
        start=START, horizon=years(horizon_years), currency=USD, **settings_given
    )
    result = forecast(p, settings, kernels())
    simulation = simulate(p, settings, period_ends(result, START), PATHS, seed)
    return compare(result, simulation, tolerance)


# --- no inflation: the whole distribution must agree ----------------------------------------

NO_INFLATION: dict[str, tuple[Portfolio, int]] = {
    "new asset, Weibull lifetime": (
        portfolio(event("a", Weibull(3.0, years(8)))),
        20,
    ),
    "aged asset, three units": (
        portfolio(event("a", Weibull(2.5, years(6)), age=Dirac(days(730)), quantity=3)),
        20,
    ),
    "Weibull with a delay, aged inside it": (
        portfolio(event("a", Weibull(2.0, years(5), delay=years(3)), age=Dirac(days(365)))),
        20,
    ),
    "aged past the delay, early failures (shape below 1)": (
        portfolio(event("a", Weibull(0.8, years(9), delay=years(1)), age=Dirac(days(1200)))),
        20,
    ),
    "uncertain age": (
        portfolio(event("a", Weibull(2.5, years(7)), age=Weibull(2.0, years(3)))),
        20,
    ),
    "certain lifetime, Weibull cost": (
        portfolio(
            event("a", Dirac(years(5)), cost=WeibullCost(2.0, usd(2000)), age=Dirac(days(400)))
        ),
        20,
    ),
    "uniform lifetime, two units, Weibull cost": (
        portfolio(
            event(
                "a",
                UniformLifetime(days(6 * 365), days(12 * 365)),
                cost=WeibullCost(3.0, usd(1500)),
                quantity=2,
            )
        ),
        25,
    ),
    "aged past the longest uniform lifetime: replaced at once": (
        portfolio(
            event("a", UniformLifetime(days(3 * 365), days(6 * 365)), age=Dirac(days(8 * 365)))
        ),
        20,
    ),
    "four events of every kind": (
        portfolio(
            event("a", Weibull(3.0, years(8)), quantity=3),
            event("b", Dirac(years(5)), cost=WeibullCost(2.0, usd(2000)), age=Dirac(days(400))),
            event("c", UniformLifetime(days(6 * 365), days(12 * 365)), cost=Dirac(usd(4000))),
            event("d", Weibull(1.5, years(12), delay=years(2)), age=Dirac(days(900))),
        ),
        20,
    ),
}


@pytest.mark.parametrize("name", list(NO_INFLATION))
def test_forecast_matches_the_simulation_without_inflation(name: str) -> None:
    p, horizon = NO_INFLATION[name]
    assert problems(p, horizon, Tolerance()) == []


# --- inflation: the mean is exact, the quantiles carry the known gaps ------------------------

INFLATION: dict[str, tuple[Portfolio, int, float]] = {
    # name: (portfolio, horizon in years, per-period gap) allowed on the quantiles
    "certain 3%, Weibull lifetime": (
        portfolio(event("a", Weibull(4.0, years(8))), rate="0.03"),
        20,
        PERIOD_GAP,
    ),
    "certain 2%, wide Weibull lifetime": (
        portfolio(event("a", Weibull(3.0, years(10))), rate="0.02"),
        20,
        PERIOD_GAP,
    ),
    "mild uncertain rate (uniform 1% to 3%)": (
        portfolio(event("a", Weibull(3.0, years(8))), rate=UniformRate(Rate("0.01"), Rate("0.03"))),
        20,
        PERIOD_GAP,
    ),
    "one uncertain rate shared by two events and three units": (
        portfolio(
            event("a", Dirac(years(9)), quantity=3),
            event("b", Dirac(years(9)), cost=Dirac(usd(2000))),
            rate=UniformRate(Rate("0.01"), Rate("0.05")),
        ),
        20,
        0.05,  # measured 0.033: the 16-point rule matches the rate's moments, not its quantiles.
        # A rate drawn for each event or unit separately instead of once gives 16 or more
        # disagreements
    ),
    "cost dated two years before the start": (
        portfolio(
            event("a", Weibull(3.0, years(8)), cost_as_of=date(2028, 1, 1)),
            rate="0.04",
        ),
        20,
        PERIOD_GAP,
    ),
    "negative category offset on a certain rate": (
        portfolio(
            event("a", Weibull(3.0, years(8)), category="x"),
            rate="0.03",
            categories={"x": CategoryInflation(offset=Dirac(Rate("-0.01")))},
        ),
        20,
        PERIOD_GAP,
    ),
    "category offset, units, Weibull cost": (
        portfolio(
            event("a", Weibull(3.0, years(8)), quantity=2, category="x"),
            event("b", Weibull(2.0, years(12)), cost=WeibullCost(2.0, usd(3000))),
            rate="0.02",
            categories={"x": CategoryInflation(offset=Dirac(Rate("0.01")))},
        ),
        20,
        PERIOD_GAP,
    ),
    "the case of issue #80 (uniform 8 to 14 years, 30 years, 3%)": (
        portfolio(event("a", UniformLifetime(days(8 * 365), days(14 * 365))), rate="0.03"),
        30,
        PERIOD_GAP,
    ),
}


CUMULATIVE_GAP = 0.02
"""Cumulative quantiles, priced by date (issues #80 and #100), beyond the 1% of rounding."""

CENTURY_GAP = 0.04
"""A century at 5% (see the module text): read 3.3% off at two of six seeds."""

RATE_RULE_GAP = 0.03
"""The cumulative gap of the one case whose gap is not the grid's: an uncertain rate shared by
several events, whose lifetimes are certain, so it is priced by count with the 16-point rule
(measured 2.4%; 64 `inflation_points` close it)."""

CASE_GAPS = {
    "one uncertain rate shared by two events and three units": RATE_RULE_GAP,
    "a century (Weibull shape 2, scale 2 years, 100 years, 5%)": CENTURY_GAP,
}

INFLATION |= {
    # the other cases of issue #80's table, where one factor reads P95 and P99 9.5% to 29% low
    "uniform 15 to 30 years, 3%": (
        portfolio(event("a", UniformLifetime(days(15 * 365), days(30 * 365))), rate="0.03"),
        30,
        PERIOD_GAP,
    ),
    "uniform 15 to 30 years, 5%": (
        portfolio(event("a", UniformLifetime(days(15 * 365), days(30 * 365))), rate="0.05"),
        30,
        PERIOD_GAP,
    ),
    "uniform 2000 to 2600 days, 5%": (
        portfolio(event("a", UniformLifetime(days(2000), days(2600))), rate="0.05"),
        30,
        PERIOD_GAP,
    ),
    "long horizon (Weibull shape 3, scale 6 years, 60 years, 5%)": (
        portfolio(event("a", Weibull(3.0, years(6))), rate="0.05"),
        60,
        PERIOD_GAP,
    ),
    "high uncertain rate (Weibull shape 3, scale 8 years, uniform 0% to 15%)": (
        portfolio(event("a", Weibull(3.0, years(8))), rate=UniformRate(Rate("0"), Rate("0.15"))),
        30,
        0.05,  # the 16-point rule matches the rate's moments, not its quantiles
    ),
    "very long horizon (Weibull shape 2, scale 2 years, 80 years, 5%)": (
        portfolio(event("a", Weibull(2.0, years(2))), rate="0.05"),
        80,
        PERIOD_GAP,
    ),
    "high uncertain rate, 40 years (Weibull shape 3, scale 8 years, uniform 0% to 15%)": (
        portfolio(event("a", Weibull(3.0, years(8))), rate=UniformRate(Rate("0"), Rate("0.15"))),
        40,
        0.05,  # the 16-point rule matches the rate's moments, not its quantiles
    ),
    "a century (Weibull shape 2, scale 2 years, 100 years, 5%)": (
        portfolio(event("a", Weibull(2.0, years(2))), rate="0.05"),
        100,
        PERIOD_GAP,
    ),
    "high uncertain rate, 50 years (Weibull shape 3, scale 8 years, uniform 0% to 15%)": (
        portfolio(event("a", Weibull(3.0, years(8))), rate=UniformRate(Rate("0"), Rate("0.15"))),
        50,
        0.05,  # the 16-point rule matches the rate's moments, not its quantiles
    ),
    "early failures (Weibull shape 0.5, scale 8 years, 5%)": (
        portfolio(event("a", Weibull(0.5, years(8))), rate="0.05"),
        30,
        PERIOD_GAP,
    ),
}


@pytest.mark.parametrize("name", list(INFLATION))
def test_forecast_matches_the_simulation_with_inflation(name: str) -> None:
    p, horizon, period_gap = INFLATION[name]
    gap = CASE_GAPS.get(name, CUMULATIVE_GAP)
    tolerance = Tolerance(period_gap=period_gap, cumulative_gap=gap)
    assert problems(p, horizon, tolerance) == []


def test_the_private_grid_setting_trades_accuracy_for_cost() -> None:
    """`dated_money_points` is a knob (issue #100): the old 65,536 points read the 80-year case
    up to 3.4% off (2.4% beyond the 1% of rounding), which the default of 262,144 does not."""
    p, horizon, period_gap = INFLATION[
        "very long horizon (Weibull shape 2, scale 2 years, 80 years, 5%)"
    ]
    coarse = problems(
        p,
        horizon,
        Tolerance(period_gap=period_gap, cumulative_gap=0.01),
        dated_money_points=65_536,
    )
    assert coarse and all(line.startswith("cumulative") for line in coarse)
    allowed = Tolerance(period_gap=period_gap, cumulative_gap=0.04)
    assert problems(p, horizon, allowed, dated_money_points=65_536) == []


# --- the comparison has teeth ----------------------------------------------------------------


@pytest.mark.parametrize(
    "wrong",
    [
        {"cost": Dirac(usd(1020))},  # 2% dearer: the expected spend is off
        {"lifetime": Weibull(3.0, days(3100))},  # replaced half a year later
        {"quantity": 2},
        {"current_age": Dirac(days(365))},
    ],
)
def test_a_different_model_is_caught(wrong: dict[str, Any]) -> None:
    right = event("a", Weibull(3.0, years(8)))
    other = dataclasses.replace(right, **wrong)
    settings = ForecastSettings(start=START, horizon=years(20), currency=USD)
    result = forecast(portfolio(right), settings, kernels())
    simulation = simulate(portfolio(other), settings, period_ends(result, START), PATHS, SEED)
    assert compare(result, simulation, Tolerance())
