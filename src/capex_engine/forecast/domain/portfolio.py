"""A portfolio: the events to forecast and the inflation they share. Pure Python."""

from __future__ import annotations

from dataclasses import dataclass

from capex_engine.forecast.domain.events import CapexEvent
from capex_engine.forecast.domain.inflation import InflationModel


@dataclass(frozen=True, slots=True)
class Portfolio:
    """The complete input to a forecast. Every category an event uses must have inflation."""

    events: tuple[CapexEvent, ...]
    inflation: InflationModel

    def __post_init__(self) -> None:
        for event in self.events:
            category = event.category
            if category is not None and category not in self.inflation.categories:
                known = ", ".join(sorted(self.inflation.categories)) or "none"
                raise ValueError(
                    f"event {event.id!r} uses category {category!r}, which is missing from "
                    f"InflationModel.categories (known: {known})"
                )
