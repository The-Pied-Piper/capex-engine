"""Compute requests: everything one stage needs. Frozen values of text, numbers, dates, tuples,
shared-base values and distributions (through the shared base's interface), so a request holds
no grid and no array. The compute domain builds its grids from a request.

Stages 1 and 2 carry what stage 0 found (`GridDescription`, from `results`) as plain numbers.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from capex_engine.base.distribution import Distribution
from capex_engine.base.values import CategoryId, Currency, Duration, Money, Rate
from capex_engine.compute.domain.results import AssetFactors, InflationPoint, MoneyGrid


class TimeStep(StrEnum):
    """The time step of the calculation."""

    DAY = "day"
    WEEK = "week"
    MONTH = "month"


class ReportPeriod(StrEnum):
    """The length of one reporting period."""

    MONTH = "month"
    QUARTER = "quarter"
    YEAR = "year"


class View(StrEnum):
    """Which series to compute."""

    PER_PERIOD = "per_period"
    CUMULATIVE = "cumulative"


@dataclass(frozen=True, slots=True)
class AssetRequest:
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

    def __post_init__(self) -> None:
        if self.quantity < 1:
            raise ValueError(f"asset {self.id!r}: quantity must be at least 1, got {self.quantity}")


@dataclass(frozen=True, slots=True)
class CategoryOffset:
    """The inflation offset of one category, on top of the economy's."""

    category: CategoryId
    offset: Distribution[Rate]


@dataclass(frozen=True, slots=True)
class InflationRequest:
    """The shared inflation assumptions: the economy's rate and the offset of each category."""

    economy: Distribution[Rate]
    categories: tuple[CategoryOffset, ...] = ()


STEP_DAYS: dict[TimeStep, float] = {
    TimeStep.DAY: 1.0,
    TimeStep.WEEK: 7.0,
    TimeStep.MONTH: 365.25 / 12,
}
"""The length of one time step in days (a month step is a twelfth of a Julian year)."""


MAX_DATED_MONEY_POINTS = 1 << 22
"""The most `dated_money_points` allowed: as many points as the portfolio's own money grid."""


@dataclass(frozen=True, slots=True)
class StageSettings:
    """What to compute and how finely. `money_step` of `None` lets the compute side choose."""

    start: date
    horizon: Duration
    currency: Currency
    report_period: ReportPeriod
    views: frozenset[View]
    time_step: TimeStep
    money_step: Money | None
    tail_tolerance: float
    inflation_points: int
    dated_money_points: int
    """The most points of the private money grid of the cumulative view priced by date."""
    dated_bin_days: float
    """The widest time bin, in days, of the recursion that prices the cumulative view by date."""
    tail_trim: float | None = None
    """Probability cut from each end of every spend window before windows are convolved; `None`
    cuts `min(tail_tolerance * 1e-3, 1e-12)` and 0 cuts only what is exactly 0."""

    def __post_init__(self) -> None:
        if self.horizon.days <= 0:
            raise ValueError("horizon must be longer than zero")
        if not self.views:
            raise ValueError("views must name at least one view")
        if self.money_step is not None:
            if self.money_step.currency != self.currency:
                raise ValueError(
                    f"money_step is in {self.money_step.currency} but currency is {self.currency}"
                )
            if self.money_step.amount <= 0:
                raise ValueError("money_step must be positive")
        if not 0.0 < self.tail_tolerance < 1.0:
            raise ValueError("tail_tolerance must be between 0 and 1, exclusive")
        if self.inflation_points < 1:
            raise ValueError("inflation_points must be at least 1")
        if self.tail_trim is not None and not 0.0 <= self.tail_trim <= self.tail_tolerance:
            raise ValueError("tail_trim must be between 0 and tail_tolerance, inclusive")
        if not 2 <= self.dated_money_points <= MAX_DATED_MONEY_POINTS:
            raise ValueError(f"dated_money_points must be from 2 to {MAX_DATED_MONEY_POINTS}")
        if not STEP_DAYS[self.time_step] <= self.dated_bin_days < float("inf"):
            raise ValueError(
                f"dated_bin_days must be at least one time step "
                f"({STEP_DAYS[self.time_step]:g} days at time_step {self.time_step}) and finite"
            )


@dataclass(frozen=True, slots=True)
class Stage0Request:
    """Stage 0: size the grids from every asset and the inflation. `run_id` names the forecast
    run."""

    run_id: str
    settings: StageSettings
    assets: tuple[AssetRequest, ...]
    inflation: InflationRequest


@dataclass(frozen=True, slots=True)
class Stage1Request:
    """Stage 1: price a bundle of assets at one inflation point, on the grid stage 0 sized.
    `factors[i]` are stage 0's factors of `assets[i]`."""

    run_id: str
    settings: StageSettings
    assets: tuple[AssetRequest, ...]
    factors: tuple[AssetFactors, ...]
    money: MoneyGrid
    point: InflationPoint


@dataclass(frozen=True, slots=True)
class Stage1Part:
    """One stage 1 result that a stage 2 request needs: its key from the acknowledgement, the
    inflation point it was priced at (`point` is the point's index and `weight` its weight) and
    the ids of its assets, in order."""

    key: str
    point: int
    weight: float
    asset_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Stage2Request:
    """Stage 2: total one report period, `period` counted from 0, of one `view`, from the stage 1
    results in `parts`. The parts of one inflation point are next to each other, in the order of
    the assets; `replacements` is stage 0's."""

    run_id: str
    settings: StageSettings
    money: MoneyGrid
    replacements: int
    period: int
    view: View
    parts: tuple[Stage1Part, ...]


@dataclass(frozen=True, slots=True)
class DiscardRequest:
    """Remove everything kept for a run."""

    run_id: str
