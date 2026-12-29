"""The driver port for forecasting: what a caller can do to get a forecast.

The inputs are the drafts and settings the port names. It takes them and waits for the answer.
"""

from __future__ import annotations

from typing import Protocol

from capex_engine.forecast.application.inputs import PortfolioDraft
from capex_engine.forecast.domain.forecast import ReserveForecast
from capex_engine.forecast.domain.settings import ForecastSettings


class InputsRejectedError(ValueError):
    """The hexagon rejects the inputs: a repeated event id, a portfolio without events, a cost in
    another currency than the forecast's, a lifetime of zero or less. The message names the event
    id and field."""


class ForecastFailedError(Exception):
    """The inputs were accepted but the forecast could not be computed: a work unit failed (a
    grid too big, a stage result that could not be kept), or work units could not be delivered or
    answered."""


class Forecasting(Protocol):
    """Forecasts the spend of a portfolio."""

    def forecast(self, draft: PortfolioDraft, settings: ForecastSettings) -> ReserveForecast:
        """The spend distribution of `draft` per period and cumulatively.

        Raises `InputsRejectedError` (a `ValueError`) naming the event id and field for an
        input the hexagon rejects, and `ForecastFailedError` for a work unit that failed and if
        work units could not be delivered or answered.
        """
        ...
