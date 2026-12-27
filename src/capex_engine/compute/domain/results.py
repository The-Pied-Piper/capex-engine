"""Compute results: what each stage returns. Frozen values of plain data, no grid and no array.

A result that failed carries its reason in `error` and holds no figures, so a failed calculation
comes back as data and not as an exception through the port. Money is the shared base's `Money`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from capex_engine.base.values import Money


@dataclass(frozen=True, slots=True)
class MoneyGrid:
    """The money grid, in the currency's smallest unit: `size` points spaced `step` apart from 0."""

    step: float
    size: int


@dataclass(frozen=True, slots=True)
class InflationPoint:
    """One point of the shared inflation assumptions: its weight, the economy's rate and each
    category's offset (rates per year as plain fractions: 0.02 is 2%). The weights of all points
    add up to 1."""

    weight: float
    economy: float
    offsets: tuple[tuple[str, float], ...]


@dataclass(frozen=True, slots=True)
class AssetFactors:
    """The most and the least that inflation scales one asset's spend by, over every point:
    for a cost dated as of its own date, and the biggest for a cost dated at the start."""

    smallest: float
    largest: float
    largest_from_start: float


@dataclass(frozen=True, slots=True)
class GridDescription:
    """Stage 0's answer in plain numbers: the money grid, the inflation points, each asset's
    factors (in the order of the request's assets) and the most replacements counted, summed
    over the assets."""

    money: MoneyGrid
    points: tuple[InflationPoint, ...]
    factors: tuple[AssetFactors, ...]
    replacements: int
    periods: int  # how many report periods the forecast has


@dataclass(frozen=True, slots=True)
class PeriodTable:
    """The spend of one report period as a plain quantile table: `(cumulative probability,
    amount)` points, the expected spend and each asset's expected share."""

    start: date
    end: date
    table: tuple[tuple[float, Money], ...]
    expected: Money
    drivers: tuple[tuple[str, Money], ...]


@dataclass(frozen=True, slots=True)
class Stage0Result:
    """The answer of stage 0: the grids, or why they could not be sized."""

    grids: GridDescription | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class Stage1Result:
    """The acknowledgement of stage 1. The priced assets stay on the compute side, kept under
    `key`, which stage 2 names to load them."""

    key: str | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class Stage2Result:
    """The answer of stage 2: the table of one report date and view, or why it failed."""

    period: PeriodTable | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class DiscardResult:
    """The answer to discarding a run: `error` is set if what was kept could not be removed."""

    error: str | None = None
