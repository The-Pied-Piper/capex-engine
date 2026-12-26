"""How far `time_step` moves `forecast()` from the truth: the accuracy bounds of issue #42.

`time_step` is an accuracy knob (architecture.md, "How the calculation works", "Measured"): the
daily step is the default and the one the Monte Carlo oracle (`monte_carlo.py`, issue #19) checks
to its tolerance; the weekly and monthly steps are faster and less exact. Each case here is
forecast at all three steps and compared with the one simulation, which plays the model out on
days. `drifts()` measures each quantile (P50, P90, P95, P99) as the probability by which it is off,
in percentage points, with the simulation's noise taken off. The mean is read against the daily
step instead (`mean_gaps()`), which has no noise, so it does not depend on the seed.

Only the error of the time step is measured here. Inflation is left out on purpose: its known gap
in the quantiles (issue #80) is a different error and would hide this one.

The bounds are the measured worst drift (comment above `BOUNDS`) with a margin of about 1.4 to 2.3,
set per step, per level and per direction: a quantile that is too high can only drift by `1 -
level` (1 pp at P99), so a single bound for both directions would let a high P95 or P99 be far too
high unseen. Two classes of case have bounds of their own, because the error of rounding lifetimes
up to a grid point grows with the number of replacements (architecture.md, step 2): "typical"
cases replace each unit up to about five times in the horizon, with at most three units for each
event (six in all); "many replacements" cases replace each unit about ten times, with four or ten
units (a lifetime of two years over twenty). The drift keeps growing with the total number of
replacements, so these are measurements for the listed cases, not ceilings. A quantile of a spend
that many replacements pin down tightly shows a small shift of the mean as a large number of
percentage points, which is why that class has the larger bounds in probability and not in the
mean. The ages of the typical cases include 1, 731 and 1,100 days, not whole months or weeks: an
age is rounded up to the next grid point too (step 1), which brings the first replacement forward,
against the lifetimes' rounding, which puts the later ones late; the younger the age, the larger
the drift.

Scope: annual reporting periods, the default. With monthly periods the weekly step drifts much
more in the per-period mean (about 20% to 21% in two cases measured, about 9% at the monthly step),
because a period end is then up to three days from its grid point in a period of about 30. With
annual periods at the weekly step a period ends at the grid point nearest its end day, up to three
days from it, so a replacement near the end can fall in the neighbouring period (architecture.md,
"The entry point and the roll-up"); at the monthly step the period ends are within a day of a grid
point and the per-period figures are the rounded lifetimes and ages. The last step can also run
past the horizon and count a replacement there. A certain lifetime puts a whole replacement across
a boundary, which makes any share of it 100%: those cases are left out of the bounds and shown by
the last test.
"""

import dataclasses
from dataclasses import dataclass
from functools import cache

import pytest

from capex_engine.distributions.dirac.model import Dirac
from capex_engine.distributions.weibull.model import Weibull
from capex_engine.domain.model import ForecastSettings, Portfolio, ReserveForecast, Step
from capex_engine.domain.numerics import forecast
from tests.domain.numerics.monte_carlo import (
    LEVELS,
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

TYPICAL: dict[str, tuple[Portfolio, int]] = {
    **NO_INFLATION,
    # an age that is not a whole number of weeks or months is rounded up to the next grid point
    # (step 1), which brings the first replacement forward; 730 days of the cases above is
    # almost exactly 24 months and hides it
    "aged 731 days": (portfolio(event("a", Weibull(2.5, years(6)), age=Dirac(days(731)))), 20),
    "aged 1 day": (portfolio(event("a", Weibull(2.5, years(6)), age=Dirac(days(1)))), 20),
    "aged 1100 days, three units": (
        portfolio(event("a", Weibull(2.5, years(6)), age=Dirac(days(1100)), quantity=3)),
        20,
    ),
}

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
YOUNG = "aged 1 day"
"""The typical case whose mean drifts most (age rounding), with bounds of its own on the mean."""


@dataclass(frozen=True, slots=True)
class Bound:
    """The largest drift allowed at one step, for one class of case.

    `mean` and `period_mean` are shares of the daily step's expected spend (cumulative and per
    period).
    `low`, `high`, `period_low` and `period_high` are probabilities (0.01 is one percentage
    point) for P50, P90, P95 and P99 in that order: how far a quantile may sit below or above
    the simulation's, in the cumulative and in the per-period view.
    """

    mean: float
    period_mean: float
    low: tuple[float, float, float, float]
    high: tuple[float, float, float, float]
    period_low: tuple[float, float, float, float]
    period_high: tuple[float, float, float, float]


# Measured worst drift over the cases of each class. The mean is the gap of the expected spend
# from the daily step's (no sampling noise, so no seed); the quantiles are the drift from the
# simulation of `test_monte_carlo.py`'s seed and paths, in percentage points for P50, P90, P95,
# P99, always the engine below the simulation unless said (they depend on that seed: another seed
# can move a figure by up to about 0.25 pp where it is under 1 pp, a few tenths where several pp).
#   typical, WEEK:   mean 4.9%, per period 4.9% (a Weibull with a delay, aged inside it);
#                    quantiles 0; engine above: P50 0.03 pp
#   typical, MONTH:  mean 10.2%, per period 21.2% (both from the age of 1 day, `YOUNG_MEAN`; the
#                    other cases 4.7% and 8.1%, bounds 7% and 12%); cumulative
#                    0.22, 0.28, 0.23, 0.02 pp; per period 0
#   many,    WEEK:   mean 0.81%, per period 1.2%; cumulative, below 18.3, 4.6, 4.2, 0.62 pp and
#                    above 16.3, 4.6, 3.1, 0.91 pp (priced by date, the cumulative view errs
#                    both ways: a spend that many replacements pin down tightly shows a bin's
#                    blur as many pp); per period 0.31, 0, 0, 0 pp
#   many,    MONTH:  mean 2.1%, per period 3.7%; cumulative, below 23.4, 15.3, 10.8, 3.65 pp
#                    and above 16.3, 3.4, 3.1, 0.91 pp; per period 2.2, 0.67, 0.17, 0.15 pp
# The bounds are 1.4 to 2.3 times the measurement, and where it is 0 or a few hundredths of a pp,
# 0.1 to 0.2 pp (0.5 pp for the per-period P50 of `many`, `WEEK`). The daily step is held to the
# oracle's tolerance (0.04 pp at most).
_NONE = (0.001, 0.001, 0.001, 0.001)
_FLAT = (0.002, 0.002, 0.002, 0.002)
BOUNDS: dict[tuple[str, Step], Bound] = {
    ("typical", Step.WEEK): Bound(0.07, 0.07, _FLAT, (0.001, 0.001, 0.001, 0.001), _FLAT, _FLAT),
    ("typical", Step.MONTH): Bound(0.07, 0.12, (0.005, 0.005, 0.004, 0.002), _NONE, _FLAT, _FLAT),
    ("many", Step.WEEK): Bound(
        0.015,
        0.02,
        (0.26, 0.07, 0.06, 0.01),
        (0.23, 0.065, 0.045, 0.013),
        (0.005, 0.002, 0.002, 0.002),
        _FLAT,
    ),
    ("many", Step.MONTH): Bound(
        0.032,
        0.055,
        (0.33, 0.22, 0.15, 0.05),
        (0.23, 0.05, 0.045, 0.013),
        (0.035, 0.01, 0.003, 0.003),
        _FLAT,
    ),
}


# The age of 1 day: measured mean 1.9% (WEEK) and 10.2% (MONTH) cumulative, 3.4% and 21.2% per
# period
YOUNG_MEAN: dict[Step, tuple[float, float]] = {
    Step.WEEK: (0.03, 0.05),
    Step.MONTH: (0.15, 0.30),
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


def worst(name: str, step: Step) -> dict[tuple[str, str, str], tuple[float, int]]:
    """The largest drift of the case at the step for each (view, level, direction), with the
    period it is in."""
    found: dict[tuple[str, str, str], tuple[float, int]] = {}
    for d in drifts(run(name, step), simulation(name)[0]):
        key = (d.view, d.measure, d.direction)
        if d.size >= found.get(key, (-1.0, 0))[0]:
            found[key] = (d.size, d.period)
    return found


def mean_gaps(name: str, step: Step) -> dict[str, tuple[float, int]]:
    """The largest gap of the expected spend at the step from the daily step's, as a share of
    the daily one, for the "cumulative" and "per period" views, with the period it is in.

    Read against the daily forecast and not the simulation: the expected spend has no sampling
    noise there, so the figure does not depend on the seed (the daily step is inside the
    oracle's tolerance, 0.6% plus four standard errors, of the simulation in every case:
    `test_the_daily_step_is_within_the_oracle_tolerance`). Periods
    whose daily mean is under 1% of the final cumulative mean (0.1% for the per-period view) are
    skipped, and so is a last period that the horizon cuts under 30 days: they hold almost nothing.
    """
    day, coarse = run(name, Step.DAY), run(name, step)
    final = float(day.cumulative[-1].expected.amount)
    found: dict[str, tuple[float, int]] = {}
    views = (
        ("per period", day.per_period, coarse.per_period, 0.001 * final),
        ("cumulative", day.cumulative, coarse.cumulative, 0.01 * final),
    )
    for view, day_periods, coarse_periods, floor in views:
        for j, (a, b) in enumerate(zip(day_periods, coarse_periods, strict=True)):
            last = j == len(day_periods) - 1
            if last and (day.per_period[j].end - day.per_period[j].start).days + 1 < 30:
                continue
            expected = float(a.expected.amount)
            if expected >= floor:
                gap = abs(float(b.expected.amount) - expected) / expected
                if gap >= found.get(view, (-1.0, 0))[0]:
                    found[view] = (gap, j)
    return found


@pytest.mark.parametrize("name", list(CASES))
def test_the_daily_step_is_within_the_oracle_tolerance(name: str) -> None:
    p, horizon = CASES[name]
    sim, _ = simulation(name)
    settings = ForecastSettings(start=START, horizon=years(horizon), currency=USD)
    result = forecast(p, settings, kernels())
    assert [f"day step, {name!r}: {line}" for line in compare(result, sim, Tolerance())] == []


@pytest.mark.parametrize("step", [Step.WEEK, Step.MONTH])
@pytest.mark.parametrize("name", list(CASES))
def test_a_coarser_step_stays_within_its_bound(name: str, step: Step) -> None:
    bound = BOUNDS[("many" if name in MANY_REPLACEMENTS else "typical", step)]
    if name == YOUNG:
        mean, period_mean = YOUNG_MEAN[step]
        bound = dataclasses.replace(bound, mean=mean, period_mean=period_mean)
    problems: list[str] = []
    for (view, measure, direction), (size, period) in worst(name, step).items():
        per_period = view == "per period"
        level = [f"P{x * 100:g}" for x in LEVELS].index(measure)
        table = {
            (False, "low"): bound.low,
            (False, "high"): bound.high,
            (True, "low"): bound.period_low,
            (True, "high"): bound.period_high,
        }
        limit = table[(per_period, direction)][level]
        if size > limit:
            problems.append(
                f"{step.value} step, {name!r}: {measure} {direction} of {view} period {period} "
                f"drifted {size * 100:.2f} pp, allowed {limit * 100:.2f} pp"
            )
    for view, (size, period) in mean_gaps(name, step).items():
        limit = bound.period_mean if view == "per period" else bound.mean
        if size > limit:
            problems.append(
                f"{step.value} step, {name!r}: expected spend of {view} period {period} is "
                f"{size * 100:.2f}% off the daily step's, allowed {limit * 100:.2f}%"
            )
    assert problems == []


def test_the_oracle_sees_the_error_of_the_coarse_steps() -> None:
    """The measurement is not vacuous: the quantile drift of the many-replacement cases (the
    largest of the measurement) is seen at both coarse steps, so the bounds are about something."""
    seen = {
        step: max(
            size
            for name in MANY_REPLACEMENTS
            for (view, _, _), (size, _) in worst(name, step).items()
            if view == "cumulative"
        )
        for step in (Step.WEEK, Step.MONTH)
    }
    # a month is off by whole percentage points where a week is off by a few, and both are seen
    assert seen[Step.WEEK] > 0.01
    assert seen[Step.MONTH] > 0.10
    assert seen[Step.MONTH] > seen[Step.WEEK]


def test_a_certain_lifetime_moves_whole_replacements_across_a_period_end() -> None:
    """A certain five-year lifetime from 1 January 2030 falls a day after the end of 2034 in days,
    and on or before it at the coarser steps (the lifetime is not rounded up to a day there): the
    replacement moves to the neighbouring period, and later ones can come a period early or
    past the horizon, so the expected spend of a period differs by whole replacements (here
    1,000 each) and never by a part of one. A share of it is then 100%, so such cases are not
    in the bounds above."""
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
