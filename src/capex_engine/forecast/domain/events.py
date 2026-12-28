"""A capital expenditure event: an asset (or identical units) that is replaced. Pure Python."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from capex_engine.base.distribution import Distribution
from capex_engine.base.values import CategoryId, Duration, Money
from capex_engine.forecast.domain.enums import Renewal
from capex_engine.forecast.domain.figures import PresetOrigin


@dataclass(frozen=True, slots=True)
class CapexEvent:
    """One asset that wears out and is replaced, with every assumption stated.

    It is called an event, not an asset, because it stands for the spending: each time the
    asset reaches the end of its `lifetime`, it is replaced at `cost`, and that replacement
    is the capital expenditure event. A `Portfolio` is a tuple of these, one per asset
    (or per group of identical units, see `quantity`).

    `lifetime`, `cost` and `current_age` are per asset. `cost` is in the money of
    `cost_as_of`; inflation applies from that date. `quantity` identical units share one
    computation. `category` picks the layer-2 inflation, or only the economy when `None`.
    `origin` says which preset the event came from, or is `None` for a custom event.
    """

    id: str
    name: str
    lifetime: Distribution[Duration]
    cost: Distribution[Money]
    cost_as_of: date
    current_age: Distribution[Duration]
    quantity: int
    category: CategoryId | None
    renewal: Renewal
    origin: PresetOrigin | None

    def __post_init__(self) -> None:
        if getattr(self.quantity, "__index__", None) is None:
            raise ValueError(f"CapexEvent.quantity must be a whole number, got {self.quantity!r}")
        if self.quantity < 1:
            raise ValueError(f"CapexEvent.quantity must be at least 1, got {self.quantity}")
