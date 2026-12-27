"""ForecastService: resolve a draft into a complete portfolio and run the forecast."""

from __future__ import annotations

from capex_engine.application.inputs import Defaults, EventDraft, InflationDraft, PortfolioDraft
from capex_engine.application.ports.forecast_runner import ForecastRunner
from capex_engine.domain.model import (
    CapexEvent,
    CategoryInflation,
    ForecastSettings,
    InflationModel,
    Portfolio,
    ReserveForecast,
)


class ForecastService:
    """Fills every assumption a draft leaves empty from `Defaults`, then has the runner
    calculate.

    It holds one port, `ForecastRunner`, and does no I/O. It never changes the draft it is
    given.
    """

    def __init__(self, runner: ForecastRunner, defaults: Defaults) -> None:
        self._runner = runner
        self._defaults = defaults

    def forecast(self, draft: PortfolioDraft, settings: ForecastSettings) -> ReserveForecast:
        """The spend distribution of `draft` per period and cumulatively.

        Raises `ValueError` naming the event id and field for a repeated id, and for whatever
        the domain rejects (a portfolio without events, a grid too big).
        """
        return self._runner.run(self._resolve(draft), settings)

    def _resolve(self, draft: PortfolioDraft) -> Portfolio:
        seen: set[str] = set()
        for event in draft.events:
            if event.id in seen:
                raise ValueError(f"event {event.id!r}: id is used by more than one event")
            seen.add(event.id)
        events = tuple(self._resolve_event(event) for event in draft.events)
        return Portfolio(events=events, inflation=self._resolve_inflation(draft.inflation, events))

    def _resolve_event(self, event: EventDraft) -> CapexEvent:
        defaults = self._defaults
        return CapexEvent(
            id=event.id,
            name=event.name,
            lifetime=event.lifetime,
            cost=event.cost,
            cost_as_of=event.cost_as_of,
            current_age=defaults.current_age if event.current_age is None else event.current_age,
            quantity=defaults.quantity if event.quantity is None else event.quantity,
            category=event.category,
            renewal=defaults.renewal if event.renewal is None else event.renewal,
            origin=event.origin,
        )

    def _resolve_inflation(
        self, inflation: InflationDraft, events: tuple[CapexEvent, ...]
    ) -> InflationModel:
        """The caller's categories, plus the default offset for each one an event uses without."""
        offsets = {c: o for c, o in inflation.categories.items() if o is not None}
        for event in events:
            if event.category is not None and event.category not in offsets:
                offsets[event.category] = self._defaults.category_offset
        economy = inflation.economy
        return InflationModel(
            economy=self._defaults.economy_inflation if economy is None else economy,
            categories={c: CategoryInflation(o) for c, o in offsets.items()},
        )
