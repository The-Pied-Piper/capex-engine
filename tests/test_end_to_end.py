"""The engine end to end (issue #24): drafts through the public entry points, and no NumPy out.

`build_forecaster().forecast(draft, settings)` is run on a few representative drafts and compared
with the Monte Carlo oracle of issue #19 (`tests/domain/numerics/monte_carlo.py`), at daily steps,
with the oracle's tolerances and the inflation allowances of `test_monte_carlo.py` (the known gap
of issue #80; none is added here). The oracle gets the portfolio the draft resolves to, written
out by hand with every default filled in, so the comparison also checks that the service resolves
drafts as the model says.

The plugins give no uncertain rate (Dirac only), so the uncertain-inflation case cannot go through
`build_forecaster()`: it runs the same `ForecastService` that `build_forecaster()` returns, with
the oracle's kernels (which add a uniform rate) in place of the registered ones.

"Arrays don't escape" (architecture.md, "Dependency rules") is not an import rule: the second half
of this file walks a `ReserveForecast` and fails, naming the field path, on any NumPy object.
"""

import dataclasses
from collections.abc import Iterator, Mapping
from datetime import date
from decimal import Decimal
from typing import Any

import numpy as np
import pytest

from capex_engine import registrations
from capex_engine.application.inputs import EventDraft, InflationDraft, PortfolioDraft
from capex_engine.application.services import ForecastService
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
    Money,
    Portfolio,
    Rate,
    Renewal,
    ReserveForecast,
)
from capex_engine.factory import build_forecaster
from tests.domain.numerics.monte_carlo import (
    Tolerance,
    UniformRate,
    compare,
    kernels,
    period_ends,
    simulate,
)
from tests.domain.numerics.test_monte_carlo import PATHS, PERIOD_GAP, SEED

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
    quantity: int = 1,
    category: str | None = None,
) -> EventDraft:
    return EventDraft(
        id=id,
        name=id,
        lifetime=lifetime,
        cost=Dirac(usd(cost)),
        cost_as_of=START,
        current_age=Dirac(age or Duration(Decimal(0))),
        quantity=quantity,
        renewal=Renewal.LIKE_NEW,
        category=category,
    )


def resolved(draft: PortfolioDraft) -> Portfolio:
    """The portfolio the draft means, with every assumption filled in (the drafts here set all)."""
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


# --- the oracle, through build_forecaster() ---------------------------------------------------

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
        Tolerance(period_gap=PERIOD_GAP, cumulative_gap=0.06),  # measured 0.04
    ),
}


@pytest.mark.parametrize("name", list(CASES))
def test_build_forecaster_matches_the_oracle(name: str) -> None:
    draft, horizon, tolerance = CASES[name]
    assert disagreements(build_forecaster(), draft, horizon, tolerance) == []


def test_uncertain_inflation_matches_the_oracle() -> None:
    """One uncertain economy rate, shared by an event and three units, as in test_monte_carlo."""
    draft = PortfolioDraft(
        (
            draft_event("a", Weibull(3.0, years(8))),
            draft_event("b", Weibull(3.0, years(8)), quantity=3),
        ),
        InflationDraft(economy=UniformRate(Rate("0.01"), Rate("0.03"))),
    )
    service = ForecastService(kernels(), registrations.defaults())
    tolerance = Tolerance(
        period_gap=PERIOD_GAP, cumulative_gap=0.07
    )  # the allowance of the same case in test_monte_carlo
    assert disagreements(service, draft, 20, tolerance) == []


# --- arrays don't escape ----------------------------------------------------------------------


def numpy_fields(value: object, path: str) -> Iterator[str]:
    """The path of every NumPy object in `value`: arrays, scalars (`np.float64` is a `float`) and
    anything else whose type comes from `numpy`. Walks dataclass fields, mappings, tuples and
    lists, so nested tables are covered."""
    if type(value).__module__.split(".")[0] == "numpy":
        yield f"{path} ({type(value).__module__}.{type(value).__qualname__})"
    elif dataclasses.is_dataclass(value) and not isinstance(value, type):
        for field in dataclasses.fields(value):
            yield from numpy_fields(getattr(value, field.name), f"{path}.{field.name}")
    elif isinstance(value, Mapping):
        for key, item in value.items():
            yield from numpy_fields(item, f"{path}[{key!r}]")
            yield from numpy_fields(key, f"{path}[{key!r}] (key)")
    elif isinstance(value, tuple | list):
        for index, item in enumerate(value):
            yield from numpy_fields(item, f"{path}[{index}]")


def a_forecast() -> ReserveForecast:
    draft = PortfolioDraft(
        (draft_event("roof", Weibull(3.0, years(5)), category="building"),),
        InflationDraft(economy=rate("0.02"), categories={"building": rate("0.01")}),
    )
    return build_forecaster().forecast(draft, settings(8))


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
    found: list[Any] = list(numpy_fields(bad, "forecast"))
    assert found == [
        "forecast.cumulative[2].table[1][0] (numpy.float64)",
        "forecast.cumulative[3].drivers['roof'] (numpy.ndarray)",
    ]
