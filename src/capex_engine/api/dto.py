"""The request and response dataclasses of the engine's three forecast driver adapters, and the
errors those adapters raise.

They are plain frozen dataclasses of text, numbers, dates and tuples, tied to no transport and no
framework. A host such as capex-service turns its JSON POST into a `ForecastRequest`, calls an
adapter and reads the answer; it never touches a domain value. A host needs nothing else from
the engine to handle the errors, which are defined here.

Forms, all plain:

- Money is its amount in the currency's smallest unit (cents for USD) as decimal text with every
  digit kept, and the currency's code.
- A duration is its number of days as decimal text.
- A rate or a plain number is a number.
- A distribution is a family name and named values; each value says its kind.
- Every field the service can fill in is `None` for "not given". The adapters decide nothing and
  fill in nothing; the service applies its defaults.

This module imports only plain standard-library modules, nothing of the engine.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


class InvalidRequestError(Exception):
    """A request holds something the engine cannot accept.

    `field` names the field of the dataclass that is at fault, as a path from the dataclass the
    caller passed, such as `events[2].lifetime.values[0].number`. It is `request` when the
    forecast service rejects the inputs as a whole (a repeated event id, no events, a cost in
    another currency than the forecast's, a lifetime of zero or less; the `reason` then names
    the event and the field), or when a field is not of the type its dataclass declares.
    """

    def __init__(self, field: str, reason: str) -> None:
        super().__init__(f"{field}: {reason}")
        self.field = field
        self.reason = reason


class ForecastFailedError(Exception):
    """The forecast could not be computed: a work unit failed, or work could not be delivered.

    A work unit can fail on a mistake in the request that only it finds, such as a `tail_trim` too
    large for the portfolio.
    """


# ---- values and distributions ----


@dataclass(frozen=True, slots=True)
class ValueDto:
    """One plain value of a kind: `number`, `duration`, `money` or `rate`.

    A number or a rate is `number`. A duration is `text`, its days. Money is `text`, its amount
    in the smallest unit of the currency, and `currency`, the code. The fields a kind does not
    use are `None`.
    """

    kind: str
    number: float | None = None
    text: str | None = None
    currency: str | None = None


@dataclass(frozen=True, slots=True)
class NamedValueDto:
    """A value under the name its distribution family gives it, such as `shape`."""

    name: str
    value: ValueDto


@dataclass(frozen=True, slots=True)
class DistributionDto:
    """A distribution: a family name, such as `weibull`, and its named values."""

    family: str
    values: tuple[NamedValueDto, ...]


@dataclass(frozen=True, slots=True)
class QuantilesDto:
    """Plain-language low, typical and high figures: the 10th, 50th and 90th percentiles, all of
    one kind and, for money, one currency."""

    p10: ValueDto
    p50: ValueDto
    p90: ValueDto


@dataclass(frozen=True, slots=True)
class ValueSpecDto:
    """One named value a family takes: its name, the kinds it may be and whether it is needed."""

    name: str
    kinds: tuple[str, ...]
    required: bool


@dataclass(frozen=True, slots=True)
class FitDto:
    """A distribution fitted to figures, and how far it is from them (0.0 for an exact fit)."""

    distribution: DistributionDto
    misfit: float


# ---- where an event came from ----


@dataclass(frozen=True, slots=True)
class SourceDto:
    """Where some of a preset's numbers come from. `covers` holds `lifetime`, `cost` or both."""

    title: str
    url: str
    retrieved: date
    covers: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class FittedFromDto:
    """The figures that the distribution of an assumption (`lifetime` or `cost`) was fitted
    from."""

    assumption: str
    figures: QuantilesDto


@dataclass(frozen=True, slots=True)
class EstimateDto:
    """A note saying what was assumed rather than read from the source, for an assumption."""

    assumption: str
    note: str


@dataclass(frozen=True, slots=True)
class OriginDto:
    """Which preset an event came from, what its distributions were fitted from, the sources."""

    preset_id: str
    fitted_from: tuple[FittedFromDto, ...]
    sources: tuple[SourceDto, ...]
    estimates: tuple[EstimateDto, ...] = ()


# ---- presets ----


@dataclass(frozen=True, slots=True)
class PackDto:
    """A preset pack's name and version (text, so 2026.10 stays 2026.10)."""

    name: str
    version: str


@dataclass(frozen=True, slots=True)
class PresetDto:
    """A ready-made event of a pack."""

    id: str
    name: str
    lifetime: DistributionDto
    cost: DistributionDto
    cost_as_of: date
    renewal: str
    origin: OriginDto
    category: str | None = None


# ---- the forecast request ----


@dataclass(frozen=True, slots=True)
class EventEntry:
    """One asset, or a group of identical ones, to forecast.

    `id`, `name`, `lifetime`, `cost` and `cost_as_of` are required. The rest is `None` for "not
    given": the service fills in the current age, the quantity and the renewal. `category` is not
    defaulted: `None` means no category. A request does not carry where an event came from (a
    preset's `OriginDto`): it changes no number of the forecast, and the response does not echo it.
    """

    id: str
    name: str
    lifetime: DistributionDto
    cost: DistributionDto
    cost_as_of: date
    current_age: DistributionDto | None = None
    quantity: int | None = None
    renewal: str | None = None
    category: str | None = None


@dataclass(frozen=True, slots=True)
class CategoryInflationDto:
    """The inflation of a category above the economy's, or `None` for the service's default."""

    category: str
    offset: DistributionDto | None = None


@dataclass(frozen=True, slots=True)
class InflationEntry:
    """The inflation assumptions of a request. `economy` is `None` for the service's default."""

    economy: DistributionDto | None = None
    categories: tuple[CategoryInflationDto, ...] = ()


@dataclass(frozen=True, slots=True)
class SettingsEntry:
    """What to forecast and how finely to compute it.

    `start`, `horizon_days` and `currency` (a code such as `USD`) are required. Every other field
    is `None` for "not given", and then the engine's own default applies: `report_period` is
    `month`, `quarter` or `year`; `views` hold `per_period` and `cumulative`; `time_step` is
    `day`, `week` or `month`; `money_step` is an amount in the smallest unit of `currency`.
    """

    start: date
    horizon_days: str
    currency: str
    report_period: str | None = None
    views: tuple[str, ...] | None = None
    time_step: str | None = None
    money_step: str | None = None
    tail_tolerance: float | None = None
    inflation_points: int | None = None
    tail_trim: float | None = None
    dated_money_points: int | None = None
    dated_bin_days: float | None = None


@dataclass(frozen=True, slots=True)
class ForecastRequest:
    """Everything a forecast needs: the events, the inflation and the settings."""

    events: tuple[EventEntry, ...]
    settings: SettingsEntry
    inflation: InflationEntry | None = None


# ---- the forecast response ----


@dataclass(frozen=True, slots=True)
class TablePointDto:
    """One point of a spend distribution: the chance of spending at most `amount`."""

    probability: float
    amount: str
    """In the smallest unit of the period's currency, as decimal text."""


@dataclass(frozen=True, slots=True)
class DriverDto:
    """An event's expected share of the spend, in the smallest unit of the period's currency."""

    event_id: str
    amount: str


@dataclass(frozen=True, slots=True)
class PeriodDto:
    """The distribution of spend over one period, or from the start to its end.

    `table` holds points whose probabilities and amounts never decrease, from probability 0 to 1;
    between points the distribution is linear. Every amount is in the smallest unit of
    `currency`, as decimal text.
    """

    start: date
    end: date
    currency: str
    table: tuple[TablePointDto, ...]
    expected: str
    drivers: tuple[DriverDto, ...]


@dataclass(frozen=True, slots=True)
class ForecastResponse:
    """The forecast: spend per reporting period and cumulatively."""

    per_period: tuple[PeriodDto, ...]
    cumulative: tuple[PeriodDto, ...]
