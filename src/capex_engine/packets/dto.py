"""The packets: the compute side's published contract. Plain frozen dataclasses of text, numbers
and tuples, one packet and one packet result for each stage, the discard message, the failed
packet result and the refusal reply.

This package imports nothing of the engine. The form of every value is fixed:

- a duration is its number of days, a money amount is its amount in the currency's smallest
  unit with its currency code, both as decimal text that keeps every digit, so a value comes
  back as it went;
- a rate and a probability are plain numbers, a date is ISO 8601 text (`2027-01-31`), and an
  enum is its text value;
- a distribution is its family name and its named parameters, each with its kind;
- the run id is plain text.

`wire` writes and reads these as JSON, under a version number.
"""

from __future__ import annotations

from dataclasses import dataclass

# ---- Values that travel inside packets ----


@dataclass(frozen=True, slots=True)
class MoneyDto:
    """An amount in the currency's smallest unit (as decimal text) and the currency's code."""

    minor: str
    currency: str


@dataclass(frozen=True, slots=True)
class ParamDto:
    """One named value of a distribution and its kind: `"number"` and `"rate"` carry a plain
    number, `"duration"` carries days as text and `"money"` carries a `MoneyDto`."""

    name: str
    kind: str
    value: float | str | MoneyDto


@dataclass(frozen=True, slots=True)
class DistributionDto:
    """A distribution as its family name and its named parameters."""

    family: str
    params: tuple[ParamDto, ...]


@dataclass(frozen=True, slots=True)
class AssetDto:
    id: str
    lifetime: DistributionDto
    cost: DistributionDto
    cost_as_of: str
    current_age: DistributionDto
    quantity: int
    category: str | None


@dataclass(frozen=True, slots=True)
class CategoryOffsetDto:
    category: str
    offset: DistributionDto


@dataclass(frozen=True, slots=True)
class InflationDto:
    economy: DistributionDto
    categories: tuple[CategoryOffsetDto, ...]


@dataclass(frozen=True, slots=True)
class SettingsDto:
    start: str
    horizon_days: str
    currency: str
    report_period: str
    views: tuple[str, ...]
    time_step: str
    money_step: MoneyDto | None
    tail_tolerance: float
    inflation_points: int
    tail_trim: float | None
    dated_money_points: int
    dated_bin_days: float


@dataclass(frozen=True, slots=True)
class MoneyGridDto:
    """The money grid. `step` is a plain number in the currency's smallest unit, with no
    currency code (the forecast's currency is in the settings)."""

    step: float
    size: int


@dataclass(frozen=True, slots=True)
class OffsetDto:
    category: str
    offset: float


@dataclass(frozen=True, slots=True)
class InflationPointDto:
    weight: float
    economy: float
    offsets: tuple[OffsetDto, ...]


@dataclass(frozen=True, slots=True)
class AssetFactorsDto:
    smallest: float
    largest: float
    largest_from_start: float


@dataclass(frozen=True, slots=True)
class GridDescriptionDto:
    money: MoneyGridDto
    points: tuple[InflationPointDto, ...]
    factors: tuple[AssetFactorsDto, ...]
    replacements: int
    periods: int


@dataclass(frozen=True, slots=True)
class Stage1PartDto:
    key: str
    point: int
    weight: float
    asset_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class QuantileDto:
    """One point of a quantile table: a cumulative probability and the amount at it."""

    probability: float
    amount: MoneyDto


@dataclass(frozen=True, slots=True)
class DriverDto:
    """One asset's expected share of a period's spend."""

    asset_id: str
    amount: MoneyDto


@dataclass(frozen=True, slots=True)
class PeriodTableDto:
    start: str
    end: str
    table: tuple[QuantileDto, ...]
    expected: MoneyDto
    drivers: tuple[DriverDto, ...]


# ---- Packets: one for each stage, and the discard message ----


@dataclass(frozen=True, slots=True)
class Stage0Packet:
    run_id: str
    settings: SettingsDto
    assets: tuple[AssetDto, ...]
    inflation: InflationDto


@dataclass(frozen=True, slots=True)
class Stage1Packet:
    run_id: str
    settings: SettingsDto
    assets: tuple[AssetDto, ...]
    factors: tuple[AssetFactorsDto, ...]
    money: MoneyGridDto
    point: InflationPointDto


@dataclass(frozen=True, slots=True)
class Stage2Packet:
    run_id: str
    settings: SettingsDto
    money: MoneyGridDto
    replacements: int
    period: int
    view: str
    parts: tuple[Stage1PartDto, ...]


@dataclass(frozen=True, slots=True)
class DiscardPacket:
    """The discard message: remove everything kept for the run."""

    run_id: str


type Packet = Stage0Packet | Stage1Packet | Stage2Packet | DiscardPacket

# ---- Packet results ----


@dataclass(frozen=True, slots=True)
class Stage0PacketResult:
    grids: GridDescriptionDto | None
    error: str | None


@dataclass(frozen=True, slots=True)
class Stage1PacketResult:
    key: str | None
    error: str | None


@dataclass(frozen=True, slots=True)
class Stage2PacketResult:
    period: PeriodTableDto | None
    error: str | None


@dataclass(frozen=True, slots=True)
class DiscardPacketResult:
    error: str | None


@dataclass(frozen=True, slots=True)
class FailedPacketResult:
    """The packet was well formed, but a value in it was rejected, by the shared base or by its
    own type. `error` is the reason."""

    error: str


type PacketResult = (
    Stage0PacketResult
    | Stage1PacketResult
    | Stage2PacketResult
    | DiscardPacketResult
    | FailedPacketResult
)


@dataclass(frozen=True, slots=True)
class Refusal:
    """The reply to a packet that the receiver could not read. It has this form in every
    version. `reason` says what was wrong and `version` is the version the receiver speaks."""

    reason: str
    version: int
