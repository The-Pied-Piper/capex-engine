"""The engine end to end (issue #24): drafts through the public entry points, and no NumPy out.

`in_process_forecaster().forecast(draft, settings)` (the service `build_forecaster()` builds, over
the in-process dispatcher of `tests/forecast_support.py`, so these tests spawn no worker) is run on
a few representative drafts and compared with the Monte Carlo oracle of issue #19
(`tests/compute/domain/monte_carlo.py`), at daily steps, with the oracle's tolerances and the
inflation allowances of `test_monte_carlo.py` (the known gap of issue #80; no new kind of
allowance). The cases with inflation state their own figure for the cumulative quantiles where it
differs from the general 3%. The oracle gets the portfolio the draft means, written out by hand:
where a draft leaves age, quantity or renewal empty, the expected values here are the literals 0
days, 1 and "like new" (the registered defaults), so a changed default shows up as a
disagreement.

The oracle samples its own stand-in rate (`test-uniform-rate`), which the shared base's lookup does
not know and so cannot go through the packets: the uncertain-inflation case runs the same
`ForecastService` over an in-process dispatcher that skips the packets, with the oracle's kernels
in place of the registered ones. The registered `uniform-rate` is tested through real worker
processes in `tests/adapters/forecast/test_worker_process_dispatcher.py`.

"Arrays don't escape" (architecture.md, "Dependency rules") is not an import rule: the second half
of this file walks a `ReserveForecast` and fails, naming the field path, on any NumPy object.
"""

import dataclasses
from collections.abc import Iterator, Mapping
from datetime import date
from decimal import Decimal

import numpy as np
import pytest

from capex_engine.base.distribution import Distribution
from capex_engine.base.families.dirac import Dirac
from capex_engine.base.families.weibull import Weibull
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.composition import forecast_registrations as registrations
from capex_engine.forecast.application.inputs import EventDraft, InflationDraft, PortfolioDraft
from capex_engine.forecast.application.services.forecast_service import ForecastService
from capex_engine.forecast.domain.enums import Renewal
from capex_engine.forecast.domain.events import CapexEvent
from capex_engine.forecast.domain.forecast import ReserveForecast
from capex_engine.forecast.domain.inflation import CategoryInflation, InflationModel
from capex_engine.forecast.domain.portfolio import Portfolio
from capex_engine.forecast.domain.settings import ForecastSettings
from tests.compute.domain.monte_carlo import (
    Tolerance,
    UniformRate,
    compare,
    kernels,
    period_ends,
    simulate,
)
from tests.compute.domain.test_monte_carlo import PATHS, PERIOD_GAP, SEED
from tests.forecast_support import forecast_service, in_process_forecaster

USD = Currency("USD")
START = date(2030, 1, 1)


def years(count: int) -> Duration:
    return Duration.from_years(count)


def usd(amount: int) -> Money:
    return Money(Decimal(amount), USD)


def draft_event(
    id: str,
    lifetime: Distribution[Duration],
    *,
    cost: int = 1000,
    age: Duration | None = None,
    quantity: int | None = None,
    category: str | None = None,
) -> EventDraft:
    return EventDraft(
        id=id,
        name=id,
        lifetime=lifetime,
        cost=Dirac(usd(cost)),
        cost_as_of=START,
        current_age=None if age is None else Dirac(age),
        quantity=quantity,
        renewal=None,
        category=category,
    )


def resolved(draft: PortfolioDraft) -> Portfolio:
    """The portfolio the draft means, with the registered defaults filled in as literals."""
    events = tuple(
        CapexEvent(
            id=e.id,
            name=e.name,
            lifetime=e.lifetime,
            cost=e.cost,
            cost_as_of=e.cost_as_of,
            current_age=e.current_age or Dirac(Duration(Decimal(0))),
            quantity=e.quantity or 1,
            category=e.category,
            renewal=Renewal.LIKE_NEW,
            origin=None,
        )
        for e in draft.events
    )
    assert draft.inflation.economy is not None
    categories = {
        name: CategoryInflation(offset)
        for name, offset in draft.inflation.categories.items()
        if offset is not None
    }
    return Portfolio(events, InflationModel(draft.inflation.economy, categories))


def rate(value: str) -> Dirac[Rate]:
    return Dirac(Rate(value))


def settings(horizon_years: int) -> ForecastSettings:
    return ForecastSettings(start=START, horizon=years(horizon_years), currency=USD)


def disagreements(
    service: ForecastService, draft: PortfolioDraft, horizon_years: int, tolerance: Tolerance
) -> list[str]:
    """What the oracle finds against `service.forecast(draft, ...)`."""
    config = settings(horizon_years)
    result = service.forecast(draft, config)
    simulation = simulate(resolved(draft), config, period_ends(result, START), PATHS, SEED)
    return compare(result, simulation, tolerance)


# --- the oracle, through the forecast service ------------------------------------------------

CASES: dict[str, tuple[PortfolioDraft, int, Tolerance]] = {
    "one Weibull asset": (
        PortfolioDraft(
            (draft_event("roof", Weibull(3.0, years(8)), cost=12000),),
            InflationDraft(economy=rate("0")),
        ),
        20,
        Tolerance(),
    ),
    "many identical units, aged": (
        PortfolioDraft(
            (draft_event("unit", Weibull(2.5, years(6)), age=years(2), quantity=20),),
            InflationDraft(economy=rate("0")),
        ),
        20,
        Tolerance(),
    ),
    "mixed categories with inflation": (
        PortfolioDraft(
            (
                draft_event("roof", Weibull(3.0, years(8)), cost=9000, category="building"),
                draft_event("fridge", Weibull(4.0, years(6)), quantity=3, category="appliance"),
                draft_event("paint", Dirac(years(7)), cost=2000),
            ),
            InflationDraft(
                economy=rate("0.02"),
                categories={"building": rate("0.01"), "appliance": rate("-0.005")},
            ),
        ),
        20,
        Tolerance(period_gap=PERIOD_GAP, cumulative_gap=0.03),
    ),
}


@pytest.mark.parametrize("name", list(CASES))
def test_in_process_forecaster_matches_the_oracle(name: str) -> None:
    draft, horizon, tolerance = CASES[name]
    assert disagreements(in_process_forecaster(), draft, horizon, tolerance) == []


def test_uncertain_inflation_matches_the_oracle() -> None:
    """The portfolio of test_monte_carlo's "one uncertain rate shared by two events and three
    units" (certain lifetimes, so the rate is the only spread: a rate drawn per event or unit
    instead of once for the path would disagree), with a tighter allowance
    on the cumulative quantiles (2%)."""
    draft = PortfolioDraft(
        (
            draft_event("a", Dirac(years(9)), quantity=3),
            draft_event("b", Dirac(years(9)), cost=2000),
        ),
        InflationDraft(economy=UniformRate(Rate("0.01"), Rate("0.05"))),
    )
    service = forecast_service(kernels(), registrations.defaults(), through_packets=False)
    assert disagreements(service, draft, 20, Tolerance(period_gap=0.05, cumulative_gap=0.02)) == []


# --- arrays don't escape ----------------------------------------------------------------------


PLAIN_MODULES = {"builtins", "decimal", "datetime", "enum"}
"""Where the plain leaves of a forecast come from: str, int, float, Decimal, date and enums."""


def numpy_fields(value: object, path: str) -> Iterator[str]:
    """The path of every NumPy object in `value`: arrays, scalars (`np.float64` is a `float`) and
    anything else whose type comes from `numpy`. Walks dataclass fields, mappings, tuples, lists and
    sets, so nested tables are covered, and reports any other type it cannot see into."""
    if type(value).__module__.split(".")[0] == "numpy":
        yield f"{path} ({type(value).__module__}.{type(value).__qualname__})"
    elif dataclasses.is_dataclass(value) and not isinstance(value, type):
        for field in dataclasses.fields(value):
            yield from numpy_fields(getattr(value, field.name), f"{path}.{field.name}")
    elif isinstance(value, Mapping):
        for key, item in value.items():
            yield from numpy_fields(item, f"{path}[{key!r}]")
            yield from numpy_fields(key, f"{path}[{key!r}] (key)")
    elif isinstance(value, tuple | list | set | frozenset):
        for index, item in enumerate(value):
            yield from numpy_fields(item, f"{path}[{index}]")
    elif type(value).__module__ not in PLAIN_MODULES:
        # a type the walk cannot see into (it could hold an array): report it, never skip it
        yield f"{path} (unexpected {type(value).__module__}.{type(value).__qualname__})"


def a_forecast() -> ReserveForecast:
    draft = PortfolioDraft(
        (draft_event("roof", Weibull(3.0, years(5)), category="building"),),
        InflationDraft(economy=rate("0.02"), categories={"building": rate("0.01")}),
    )
    return in_process_forecaster().forecast(draft, settings(8))


def test_no_field_of_a_forecast_holds_a_numpy_object() -> None:
    result = a_forecast()
    assert len(result.per_period) == 8
    assert list(numpy_fields(result, "forecast")) == []


def test_the_walk_names_the_path_of_a_numpy_object() -> None:
    result = a_forecast()
    period = result.cumulative[2]
    probability, amount = period.table[1]
    table = (period.table[0], (np.float64(probability), amount), *period.table[2:])
    bad_expected = dataclasses.replace(period, table=table)
    bad_drivers = dataclasses.replace(period)
    object.__setattr__(bad_drivers, "drivers", {"roof": np.array([1.0])})  # past __post_init__
    bad = dataclasses.replace(
        result, cumulative=(*result.cumulative[:2], bad_expected, bad_drivers)
    )
    found = list(numpy_fields(bad, "forecast"))
    assert found == [
        "forecast.cumulative[2].table[1][0] (numpy.float64)",
        "forecast.cumulative[3].drivers['roof'] (numpy.ndarray)",
    ]


class Holder:  # stands in for a wrapper such as a `Pmf`, which holds an array
    def __init__(self) -> None:
        self.values = np.zeros(2)


def test_the_walk_reports_a_type_it_cannot_see_into() -> None:
    found = list(numpy_fields({"x": (Holder(), frozenset({np.float64(1.0)}))}, "forecast"))
    assert found == [
        f"forecast['x'][0] (unexpected {Holder.__module__}.{Holder.__qualname__})",
        "forecast['x'][1][0] (numpy.float64)",
    ]
