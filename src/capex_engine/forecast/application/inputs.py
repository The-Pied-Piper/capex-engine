"""Input types: drafts the caller fills in, and the defaults for what they leave empty.

A draft mirrors a domain type but lets the caller skip assumptions that have a fallback;
`None` means "use `Defaults`". The domain never sees a draft or a default.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from types import MappingProxyType

from capex_engine.base.distribution import Distribution
from capex_engine.base.values import CategoryId, Duration, Money, Rate
from capex_engine.forecast.domain.enums import Renewal
from capex_engine.forecast.domain.figures import PresetOrigin


@dataclass(frozen=True, slots=True)
class EventDraft:
    """A `CapexEvent` with the optional assumptions left empty (`None` = use `Defaults`).

    `id`, `name`, `lifetime`, `cost` and `cost_as_of` are required. `category` and `origin`
    are not defaulted: `None` means no category and a custom event, and both pass through.
    """

    id: str
    name: str
    lifetime: Distribution[Duration]
    cost: Distribution[Money]
    cost_as_of: date
    current_age: Distribution[Duration] | None = None
    quantity: int | None = None
    renewal: Renewal | None = None
    category: CategoryId | None = None
    origin: PresetOrigin | None = None

    def __post_init__(self) -> None:
        if self.quantity is not None and self.quantity < 1:
            raise ValueError(f"event {self.id!r}: quantity must be at least 1, got {self.quantity}")


@dataclass(frozen=True, slots=True)
class InflationDraft:
    """The inflation assumptions of a portfolio, each optional.

    `economy` of `None` takes `Defaults.economy_inflation`. A category that an event uses but
    that is missing from `categories`, or maps to `None`, takes `Defaults.category_offset`.
    """

    economy: Distribution[Rate] | None = None
    categories: Mapping[CategoryId, Distribution[Rate] | None] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # A read-only copy, so changing the caller's dict afterwards can't change the draft.
        object.__setattr__(self, "categories", MappingProxyType(dict(self.categories)))


@dataclass(frozen=True, slots=True)
class PortfolioDraft:
    """The events to forecast and the inflation they share, before defaults are applied."""

    events: tuple[EventDraft, ...]
    inflation: InflationDraft = field(default_factory=InflationDraft)


@dataclass(frozen=True, slots=True)
class Defaults:
    """The fallback for every assumption a draft may leave empty."""

    economy_inflation: Distribution[Rate]
    category_offset: Distribution[Rate]
    current_age: Distribution[Duration]
    quantity: int
    renewal: Renewal

    def __post_init__(self) -> None:
        if self.quantity < 1:
            raise ValueError(f"Defaults.quantity must be at least 1, got {self.quantity}")
