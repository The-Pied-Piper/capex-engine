"""ForecastService: resolve a draft into a complete portfolio and run the forecast."""

from __future__ import annotations

from capex_engine.forecast.application.inputs import (
    Defaults,
    EventDraft,
    InflationDraft,
    PortfolioDraft,
)
from capex_engine.forecast.application.ports.driven.work_computing import (
    WorkComputing,
    WorkComputingError,
)
from capex_engine.forecast.application.ports.driver.forecasting import (
    ForecastFailedError,
    Forecasting,
    InputsRejectedError,
)
from capex_engine.forecast.domain.assembly import assemble
from capex_engine.forecast.domain.events import CapexEvent
from capex_engine.forecast.domain.forecast import ReserveForecast
from capex_engine.forecast.domain.inflation import CategoryInflation, InflationModel
from capex_engine.forecast.domain.portfolio import Portfolio
from capex_engine.forecast.domain.settings import ForecastSettings
from capex_engine.forecast.domain.work_breakdown import (
    check_currencies,
    stage0_unit,
    stage1_units,
    stage2_units,
)


class ForecastService(Forecasting):
    """Fills every assumption a draft leaves empty from `Defaults`, has the domain break the
    forecast down into work units, gets them computed stage by stage through its driven port
    and has the domain put the results together.

    It holds one port, `WorkComputing`, and does no I/O. It never changes the draft it is given.
    `bundle_size` is how many assets go in one stage 1 work unit.
    """

    def __init__(self, work: WorkComputing, defaults: Defaults, bundle_size: int) -> None:
        if bundle_size < 1:
            raise ValueError(f"bundle_size must be at least 1, got {bundle_size}")
        self._work = work
        self._defaults = defaults
        self._bundle_size = bundle_size

    def forecast(self, draft: PortfolioDraft, settings: ForecastSettings) -> ReserveForecast:
        """The spend distribution of `draft` per period and cumulatively.

        Raises `InputsRejectedError` (a `ValueError`) naming the event id and field for a
        repeated id and for whatever the domain rejects (a portfolio without events, a cost in
        another currency, a lifetime of zero or less). Raises `ForecastFailedError` for a work unit that failed (a grid too
        big, a stage result that could not be kept) and if work units could not be delivered or
        answered. The run is ended in every case.
        """
        try:
            portfolio = self._resolve(draft)
            check_currencies(portfolio, settings)
        except ValueError as error:
            raise InputsRejectedError(str(error)) from error
        try:
            run = self._work.begin()
        except WorkComputingError as error:
            raise ForecastFailedError(str(error)) from error
        try:
            forecast = self._compute(run, portfolio, settings)
        except BaseException as error:
            try:
                self._work.end(run)
            except WorkComputingError:
                pass  # the first error is the one to report
            declared = _declared(error)
            if declared is error:
                raise
            raise declared from error
        try:
            self._work.end(run)
        except WorkComputingError as error:
            raise ForecastFailedError(str(error)) from error
        return forecast

    def _compute(
        self, run: str, portfolio: Portfolio, settings: ForecastSettings
    ) -> ReserveForecast:
        work = self._work
        (sized,) = work.compute(run, (stage0_unit(portfolio, settings),))
        if sized.grids is None:
            raise ForecastFailedError(sized.error or "stage 0 gave no grids")
        grids = sized.grids
        priced_units = stage1_units(portfolio, settings, grids, self._bundle_size)
        priced = work.compute(run, priced_units)
        for result in priced:
            if result.key is None:
                raise ForecastFailedError(result.error or "a stage 1 result has no key")
        totals_units = stage2_units(settings, grids, priced_units, priced)
        totals = work.compute(run, totals_units)
        try:
            return assemble(totals_units, totals)
        except ValueError as error:  # a stage 2 unit that failed, or gave no table
            raise ForecastFailedError(str(error)) from error

    def _resolve(self, draft: PortfolioDraft) -> Portfolio:
        if not draft.events:
            raise ValueError("the portfolio has no events")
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


def _declared(error: BaseException) -> BaseException:
    """The port's own error for `error`. Once the inputs are checked, a `ValueError` from the
    work (a faulty answer from the compute side) is a failed forecast."""
    if isinstance(error, ForecastFailedError):
        return error
    if isinstance(error, WorkComputingError | ValueError):
        return ForecastFailedError(str(error))
    return error
