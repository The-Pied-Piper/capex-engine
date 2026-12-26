"""How far `time_step` moves `forecast()` from the truth: the accuracy bounds of issue #42.

`time_step` is an accuracy knob (architecture.md, "How the calculation works", "Measured"): the
daily step is the default and the one the Monte Carlo oracle (`monte_carlo.py`, issue #19) checks
to its tolerance; the weekly and monthly steps are faster and less exact. Each case here is
forecast at all three steps and compared with the one simulation, which plays the model out on
days. `drifts()` measures the difference: the mean as a share of the simulated mean, and each
quantile (P50, P90, P95, P99) as the probability by which it is off, in percentage points, both
with the simulation's noise taken off.

Only the error of the time step is measured here. Inflation is left out on purpose: its known gap
in the quantiles (issue #80) is a different error and would hide this one.

The bounds are the measured worst drift (comment above `BOUNDS`) with a margin of about 1.5 to
2, set per step. Two classes of case have bounds
of their own, because rounding every lifetime up to a grid point adds an error each time an asset
is replaced (architecture.md, step 2): "typical" cases replace each asset up to about three times
in the horizon; "many replacements" cases replace each unit about ten times (a lifetime of two
years over twenty). A quantile of a spend that many replacements pin down tightly shows a small
shift of the mean as a large number of percentage points, which is why that class has the larger
bounds in probability and not in the mean.

Reading them: a period of the weekly or monthly step ends at the grid point nearest its end day,
so a replacement within half a step of the end can fall in the neighbouring period (architecture
.md, "The entry point and the roll-up"). That moves spend between two periods, never out of the
horizon, and it is the main part of the per-period figures. A certain lifetime puts a whole
replacement across the boundary, which is the last test below.
"""

from dataclasses import dataclass
from functools import cache

import pytest

from capex_engine.distributions.dirac.model import Dirac
from capex_engine.distributions.weibull.model import Weibull
from capex_engine.domain.model import ForecastSettings, Portfolio, ReserveForecast, Step
from capex_engine.domain.numerics import forecast
from tests.domain.numerics.monte_carlo import (
    Simulation,
    Tolerance,
    UniformLifetime,
    compare,
    drifts,
    kernels,
    period_ends,
    simulate,
)
from tests.domain.numerics.test_monte_carlo import (
    NO_INFLATION,
    PATHS,
    SEED,
    START,
    USD,
    days,
    event,
    portfolio,
    usd,
    years,
)

TYPICAL: dict[str, tuple[Portfolio, int]] = dict(NO_INFLATION)

MANY_REPLACEMENTS: dict[str, tuple[Portfolio, int]] = {
    "uniform 1 to 3 years, four units": (
        portfolio(event("a", UniformLifetime(days(365), days(3 * 365)), quantity=4)),
        20,
    ),
    "Weibull of 2 years, ten units": (
        portfolio(event("a", Weibull(3.0, years(2)), quantity=10)),
        20,
    ),
}

CASES = {**TYPICAL, **MANY_REPLACEMENTS}


@dataclass(frozen=True, slots=True)
class Bound:
    """The largest drift allowed at one step, for one class of case.

    `mean` and `period_mean` are shares of the simulated mean (cumulative and per period),
    `quantile` and `period_quantile` probabilities (0.01 is one percentage point).
    """

    mean: float
    quantile: float
    period_mean: float
    period_quantile: float


# Measured worst drift over the cases of each class (the seed and paths of test_monte_carlo.py):
#   typical, WEEK:   mean 0.49%, quantile 0.03 pp, per period mean 1.5%, quantile 0.00 pp
#   typical, MONTH:  mean 0.56%, quantile 0.28 pp, per period mean 4.7%, quantile 0.88 pp
#   many, WEEK:      mean 0.47%, quantile 4.1 pp,  per period mean 1.0%, quantile 0.31 pp
#   many, MONTH:     mean 2.1%,  quantile 19.2 pp, per period mean 3.3%, quantile 2.2 pp
# and for DAY at most 0.04% and 0.03 pp, inside the oracle's tolerance.
BOUNDS: dict[tuple[str, Step], Bound] = {
    ("typical", Step.WEEK): Bound(0.01, 0.005, 0.025, 0.005),
    ("typical", Step.MONTH): Bound(0.01, 0.01, 0.07, 0.015),
    ("many", Step.WEEK): Bound(0.01, 0.06, 0.02, 0.01),
    ("many", Step.MONTH): Bound(0.03, 0.28, 0.05, 0.035),
}


@cache
def simulation(name: str) -> tuple[Simulation, list[int]]:
    """The one simulation of a case (and the period ends it was played with), shared by the
    three steps: the periods are calendar ones, the same at every step."""
    p, horizon = CASES[name]
    settings = ForecastSettings(start=START, horizon=years(horizon), currency=USD)
    ends = period_ends(forecast(p, settings, kernels()), START)
    return simulate(p, settings, ends, PATHS, SEED), ends


def run(name: str, step: Step) -> ReserveForecast:
    p, horizon = CASES[name]
    settings = ForecastSettings(start=START, horizon=years(horizon), currency=USD, time_step=step)
    return forecast(p, settings, kernels())


def worst(name: str, step: Step) -> dict[str, tuple[float, str]]:
    """The largest drift of the case at the step for each kind of number, with where it is."""
    found: dict[str, tuple[float, str]] = {}
    for d in drifts(run(name, step), simulation(name)[0]):
        kind = ("period_" if d.view == "per period" else "") + (
            "mean" if d.measure == "mean" else "quantile"
        )
        if d.size >= found.get(kind, (-1.0, ""))[0]:
            found[kind] = (d.size, f"{d.measure} of {d.view} period {d.period}")
    return found


@pytest.mark.parametrize("name", list(CASES))
def test_the_daily_step_is_within_the_oracle_tolerance(name: str) -> None:
    p, horizon = CASES[name]
    sim, _ = simulation(name)
    settings = ForecastSettings(start=START, horizon=years(horizon), currency=USD)
    result = forecast(p, settings, kernels())
    assert compare(result, sim, Tolerance()) == []


@pytest.mark.parametrize("step", [Step.WEEK, Step.MONTH])
@pytest.mark.parametrize("name", list(CASES))
def test_a_coarser_step_stays_within_its_bound(name: str, step: Step) -> None:
    bound = BOUNDS[("many" if name in MANY_REPLACEMENTS else "typical", step)]
    drift = worst(name, step)
    problems = [
        f"{step.value} step, {name!r}: {kind} drifted {size * 100:.2f}"
        f"{'%' if 'mean' in kind else ' pp'} ({where}), allowed {limit * 100:.2f}"
        for kind, limit in (
            ("mean", bound.mean),
            ("quantile", bound.quantile),
            ("period_mean", bound.period_mean),
            ("period_quantile", bound.period_quantile),
        )
        for size, where in [drift[kind]]
        if size > limit
    ]
    assert problems == []


def test_the_oracle_sees_the_error_of_the_coarse_steps() -> None:
    """The measurement is not vacuous: the quantile drift of the many-replacement cases (the
    largest of the measurement) is seen at both coarse steps, so the bounds are about something."""
    seen = {
        step: max(worst(name, step)["quantile"][0] for name in MANY_REPLACEMENTS)
        for step in (Step.WEEK, Step.MONTH)
    }
    # a month is off by whole percentage points where a week is off by a few, and both are seen
    assert seen[Step.WEEK] > 0.01
    assert seen[Step.MONTH] > 0.10
    assert seen[Step.MONTH] > seen[Step.WEEK]


def test_a_certain_lifetime_moves_whole_replacements_across_a_period_end() -> None:
    """A certain five-year lifetime from 1 January 2030 falls on the last day of 2034 and a day
    after it in days, and within half a step of the end of a period at the coarser steps: the
    replacement moves to the neighbouring period, so the expected spend of a period differs by
    whole replacements (here 1,000 each) and never by a part of one."""
    p = portfolio(event("a", Dirac(years(5))))
    settings = ForecastSettings(start=START, horizon=years(20), currency=USD)
    daily = forecast(p, settings, kernels())
    for step in (Step.WEEK, Step.MONTH):
        coarse = forecast(
            p,
            ForecastSettings(start=START, horizon=years(20), currency=USD, time_step=step),
            kernels(),
        )
        gaps = [
            float(c.expected.amount) - float(d.expected.amount)
            for c, d in zip(coarse.cumulative, daily.cumulative, strict=True)
        ]
        assert all(g in (0.0, float(usd(1000).amount)) for g in gaps), (step, gaps)
        assert any(gaps), step
