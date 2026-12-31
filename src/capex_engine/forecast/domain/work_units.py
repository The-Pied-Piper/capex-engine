"""Work units and their results: the published values of the driven port for getting work units
computed (`forecast.application.ports.driven.work_computing`).

One kind of unit for each stage of a forecast, and one kind of result for each. A unit says
everything the compute side needs for one piece of work: the assets, their distributions (through
the shared base's `Distribution` interface), the inflation point, the dates and the settings. A
stage 2 unit names the stage 1 results it needs by the keys their acknowledgements carried. A
unit holds no grid and no array: it is text, numbers, dates, tuples, shared-base values and
distributions.

A unit does not name the run it belongs to: the port's `compute` takes the run beside the units.

A result that failed carries its reason in `error` and holds no figures. A calculation that failed
and a packet that was well formed but held a value its own type rejected both come back this way.

This module imports only plain standard-library modules and the shared base's values and
distribution interface (`published-values-plain`), so no unit can hold a grid or an array.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from capex_engine.base.distribution import Distribution
from capex_engine.base.values import CategoryId, Currency, Duration, Money, Rate


class WorkTimeStep(StrEnum):
    """The time step of the calculation."""

    DAY = "day"
    WEEK = "week"
    MONTH = "month"


class WorkReportPeriod(StrEnum):
    """The length of one reporting period."""

    MONTH = "month"
    QUARTER = "quarter"
    YEAR = "year"


class WorkView(StrEnum):
    """Which series to compute."""

    PER_PERIOD = "per_period"
    CUMULATIVE = "cumulative"


# ---- Values inside units and results ----


@dataclass(frozen=True, slots=True)
class WorkAsset:
    """One asset that wears out and is replaced: `quantity` identical units that share one
    computation. `cost` is in the money of `cost_as_of`; `category` picks the category offset of
    the inflation, or only the economy when `None`."""

    id: str
    lifetime: Distribution[Duration]
    cost: Distribution[Money]
    cost_as_of: date
    current_age: Distribution[Duration]
    quantity: int
    category: CategoryId | None


@dataclass(frozen=True, slots=True)
class WorkCategoryOffset:
    """The inflation offset of one category, on top of the economy's."""

    category: CategoryId
    offset: Distribution[Rate]


@dataclass(frozen=True, slots=True)
class WorkInflation:
    """The shared inflation assumptions: the economy's rate and the offset of each category."""

    economy: Distribution[Rate]
    categories: tuple[WorkCategoryOffset, ...] = ()


@dataclass(frozen=True, slots=True)
class WorkSettings:
    """What to compute and how finely. `money_step` of `None` lets the compute side choose.

    The compute side checks the values: a unit with a setting it rejects comes back as a failed
    result."""

    start: date
    horizon: Duration
    currency: Currency
    report_period: WorkReportPeriod
    views: frozenset[WorkView]
    time_step: WorkTimeStep
    money_step: Money | None
    tail_tolerance: float
    inflation_points: int
    tail_trim: float | None = None
    dated_money_points: int = 262_144
    dated_bin_days: float = 365.25 / 4


@dataclass(frozen=True, slots=True)
class WorkMoneyGrid:
    """The money grid, in the currency's smallest unit: `size` points spaced `step` apart from 0."""

    step: float
    size: int


@dataclass(frozen=True, slots=True)
class WorkInflationPoint:
    """One point of the shared inflation assumptions: its weight, the economy's rate and each
    category's offset (rates per year as plain fractions). The weights of all points add up
    to 1."""

    weight: float
    economy: float
    offsets: tuple[tuple[str, float], ...]


@dataclass(frozen=True, slots=True)
class WorkAssetFactors:
    """The most and the least that inflation scales one asset's spend by, over every point."""

    smallest: float
    largest: float
    largest_from_start: float


@dataclass(frozen=True, slots=True)
class WorkGridDescription:
    """Stage 0's answer in plain numbers: the money grid, the inflation points, each asset's
    factors (in the order of the unit's assets), the most replacements counted and the number of
    report periods."""

    money: WorkMoneyGrid
    points: tuple[WorkInflationPoint, ...]
    factors: tuple[WorkAssetFactors, ...]
    replacements: int
    periods: int


@dataclass(frozen=True, slots=True)
class WorkPeriodTable:
    """The spend of one report period as a plain quantile table: `(cumulative probability,
    amount)` points, the expected spend and each asset's expected share."""

    start: date
    end: date
    table: tuple[tuple[float, Money], ...]
    expected: Money
    drivers: tuple[tuple[str, Money], ...]


@dataclass(frozen=True, slots=True)
class Stage1Part:
    """One stage 1 result that a stage 2 unit needs: its key from the acknowledgement, the
    inflation point it was priced at (`point` is the point's index and `weight` its weight) and
    the ids of its assets, in order."""

    key: str
    point: int
    weight: float
    asset_ids: tuple[str, ...]


# ---- Results ----


@dataclass(frozen=True, slots=True)
class Stage0Result:
    """The answer of a stage 0 unit: the grids, or why they could not be sized."""

    grids: WorkGridDescription | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class Stage1Result:
    """The acknowledgement of a stage 1 unit. The priced assets stay on the compute side, kept
    under `key`, which a stage 2 unit names to load them."""

    key: str | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class Stage2Result:
    """The answer of a stage 2 unit: the table of one report period and view, or why it failed."""

    period: WorkPeriodTable | None = None
    error: str | None = None


type WorkResult = Stage0Result | Stage1Result | Stage2Result


# ---- Units ----


class WorkUnit[R]:
    """A unit of work whose result is an `R`. It only ties a unit to its kind of result, so the
    port can say which results `compute` gives for which units."""

    __slots__ = ()


@dataclass(frozen=True, slots=True)
class Stage0Unit(WorkUnit[Stage0Result]):
    """Stage 0: size the grids from every asset and the inflation."""

    settings: WorkSettings
    assets: tuple[WorkAsset, ...]
    inflation: WorkInflation


@dataclass(frozen=True, slots=True)
class Stage1Unit(WorkUnit[Stage1Result]):
    """Stage 1: price a bundle of assets at one inflation point, on the grid stage 0 sized.
    `factors[i]` are stage 0's factors of `assets[i]`."""

    settings: WorkSettings
    assets: tuple[WorkAsset, ...]
    factors: tuple[WorkAssetFactors, ...]
    money: WorkMoneyGrid
    point: WorkInflationPoint


@dataclass(frozen=True, slots=True)
class Stage2Unit(WorkUnit[Stage2Result]):
    """Stage 2: total one report period, `period` counted from 0, of one `view`, from the
    stage 1 results in `parts`. The parts of one inflation point are next to each other, in the
    order of the assets; `replacements` is stage 0's."""

    settings: WorkSettings
    money: WorkMoneyGrid
    replacements: int
    period: int
    view: WorkView
    parts: tuple[Stage1Part, ...]


type AnyWorkUnit = Stage0Unit | Stage1Unit | Stage2Unit
