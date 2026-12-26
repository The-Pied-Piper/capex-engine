"""`forecast()` against a Monte Carlo simulation of the same model (the oracle of issue #19).

The simulator is `monte_carlo.py`. Each case builds a `Portfolio`, runs `forecast()` at daily
steps (the oracle is only meaningful there; the error of the coarser steps is measured in
`test_time_step.py`) and `simulate()` on the same model, and compares the two with `compare()`:
the expected spend of every period, per period and cumulatively, and the P50, P90, P95 and P99
of every period.

Budget and seed: every case plays `PATHS` (200,000) paths from `SEED`. A case takes about 0.2 to
10 s for the pipeline and under a second to a few seconds for the simulator on one core, so the
file runs in under a minute; the pytest `-n auto` of the repository spreads the cases further.
The simulator draws only `Generator.random()` uniforms (a stream NumPy does not promise to keep,
but has). The tolerances were set from the gaps measured over several seeds, with a margin, so a
different seed does not fail them either.

Tolerances (`Tolerance` in `monte_carlo.py`): without inflation, an expected spend within 0.6% of
the simulated mean (the money grid rounds each cost up by less than 0.5%) plus four standard
errors, and each quantile within 1% of a band of four standard errors in probability around its
level. With inflation, the known gaps of architecture.md (step 4, "What the one factor leaves
out") widen the quantiles, never the expected spend, which stays exact:

- `PERIOD_GAP` (2%): per-period quantiles. One factor per period, though the factor moves by
  about 3% across a year at 3%: measured up to 1.4% either way, 2.0% in the 4% case.
- `CUMULATIVE_GAP_80`: cumulative quantiles with the default pricing, issue #80. Pricing a
  cumulative window with one factor reads its upper quantiles low (7% at P95 and 9.5% at P99
  for lifetimes of 8 to 14 years over 30 years at 3%, as the architecture says; this simulator
  measures 6.9% and 9.4%) and some middle ones either way: in that case P95 reads up to 12% low
  in a late period (year 28), and no checked quantile reads more than about 5% high. Each case
  that uses it states its own figure, the measured gap with a margin. `InflationPricing.BY_DATE`
  closes the gap: its tests allow `BY_DATE_GAP` (3%) on the cumulative quantiles. If the default
  ever changes to it, set these to 0: `test_the_gap_of_80_is_still_there` then passes
  unexpectedly and fails the run, which is the reminder.

Findings are not hidden: a disagreement beyond these tolerances in any other case is a failure.
"""

import dataclasses
from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from capex_engine.distributions.dirac.model import Dirac
from capex_engine.distributions.weibull.model import Weibull
from capex_engine.domain.model import (
    CapexEvent,
    CategoryInflation,
    Currency,
    Distribution,
    Duration,
    ForecastSettings,
    InflationModel,
    InflationPricing,
    Money,
    Portfolio,
    Rate,
    Renewal,
)
from capex_engine.domain.numerics import forecast
from tests.domain.numerics.monte_carlo import (
    Tolerance,
    UniformLifetime,
    UniformRate,
    WeibullCost,
    compare,
    kernels,
    period_ends,
    simulate,
)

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
    pricing: InflationPricing = InflationPricing.AVERAGE,
) -> list[str]:
    """What `compare` finds between `forecast()` and the simulation of `p`, at daily steps."""
    settings = ForecastSettings(
        start=START, horizon=years(horizon_years), currency=USD, inflation_pricing=pricing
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

INFLATION: dict[str, tuple[Portfolio, int, float, float]] = {
    # name: (portfolio, horizon in years, cumulative gap, per-period gap) allowed on the quantiles
    "certain 3%, Weibull lifetime": (
        portfolio(event("a", Weibull(4.0, years(8))), rate="0.03"),
        20,
        0.12,  # measured 0.10
        PERIOD_GAP,
    ),
    "certain 2%, wide Weibull lifetime": (
        portfolio(event("a", Weibull(3.0, years(10))), rate="0.02"),
        20,
        0.09,  # measured 0.07
        PERIOD_GAP,
    ),
    "mild uncertain rate (uniform 1% to 3%)": (
        portfolio(event("a", Weibull(3.0, years(8))), rate=UniformRate(Rate("0.01"), Rate("0.03"))),
        20,
        0.07,  # measured 0.05
        PERIOD_GAP,
    ),
    "one uncertain rate shared by two events and three units": (
        portfolio(
            event("a", Dirac(years(9)), quantity=3),
            event("b", Dirac(years(9)), cost=Dirac(usd(2000))),
            rate=UniformRate(Rate("0.01"), Rate("0.05")),
        ),
        20,
        0.02,  # certain lifetimes: the rate is the only spread. A rate drawn for each event or
        # unit separately instead of once gives 16 or more disagreements
        0.05,  # measured 0.033: the 16-point rule matches the rate's moments, not its quantiles
    ),
    "cost dated two years before the start": (
        portfolio(
            event("a", Weibull(3.0, years(8)), cost_as_of=date(2028, 1, 1)),
            rate="0.04",
        ),
        20,
        0.14,  # measured 0.12: a high rate (4%) and a long way from the cost's date
        PERIOD_GAP,
    ),
    "negative category offset on a certain rate": (
        portfolio(
            event("a", Weibull(3.0, years(8)), category="x"),
            rate="0.03",
            categories={"x": CategoryInflation(offset=Dirac(Rate("-0.01")))},
        ),
        20,
        0.10,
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
        0.07,  # measured 0.05
        PERIOD_GAP,
    ),
    "the case of issue #80 (uniform 8 to 14 years, 30 years, 3%)": (
        portfolio(event("a", UniformLifetime(days(8 * 365), days(14 * 365))), rate="0.03"),
        30,
        0.15,  # measured 0.12
        PERIOD_GAP,
    ),
}


@pytest.mark.parametrize("name", list(INFLATION))
def test_forecast_matches_the_simulation_with_inflation(name: str) -> None:
    p, horizon, gap, period_gap = INFLATION[name]
    assert problems(p, horizon, Tolerance(period_gap=period_gap, cumulative_gap=gap)) == []


BY_DATE_GAP = 0.03
"""Cumulative quantiles priced by date (`InflationPricing.BY_DATE`, issue #80): measured within
2% in every case above, so the gap is 3%. The per-period gaps are those of the default, which
the cumulative view's pricing does not touch."""


BY_DATE_ONLY: dict[str, tuple[Portfolio, int, float, float]] = {
    # the other cases of issue #80's table, where the default reads P95 and P99 10% to 26% low;
    # the gaps are those of the default, which this pricing does not touch (per period only)
    "uniform 15 to 30 years, 3%": (
        portfolio(event("a", UniformLifetime(days(15 * 365), days(30 * 365))), rate="0.03"),
        30,
        0.0,
        PERIOD_GAP,
    ),
    "uniform 15 to 30 years, 5%": (
        portfolio(event("a", UniformLifetime(days(15 * 365), days(30 * 365))), rate="0.05"),
        30,
        0.0,
        PERIOD_GAP,
    ),
    "uniform 2000 to 2600 days, 5%": (
        portfolio(event("a", UniformLifetime(days(2000), days(2600))), rate="0.05"),
        30,
        0.0,
        PERIOD_GAP,
    ),
}


@pytest.mark.parametrize("name", [*INFLATION, *BY_DATE_ONLY])
def test_priced_by_date_matches_the_simulation_with_inflation(name: str) -> None:
    p, horizon, _, period_gap = (INFLATION | BY_DATE_ONLY)[name]
    tolerance = Tolerance(period_gap=period_gap, cumulative_gap=BY_DATE_GAP)
    assert problems(p, horizon, tolerance, pricing=InflationPricing.BY_DATE) == []


@pytest.mark.xfail(
    strict=True,
    reason="issue #80: with the default pricing (InflationPricing.AVERAGE) cumulative quantiles "
    "read low with inflation, which is the known limit of that setting. If this passes, the "
    "default has changed: set the cumulative gaps above to 0 and remove this test. A partial "
    "change leaves it failing as expected: then tighten the gaps by hand.",
)
def test_the_gap_of_80_is_still_there() -> None:
    p, horizon, _, _ = INFLATION["the case of issue #80 (uniform 8 to 14 years, 30 years, 3%)"]
    assert problems(p, horizon, Tolerance(period_gap=PERIOD_GAP)) == []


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
