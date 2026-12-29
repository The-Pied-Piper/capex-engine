"""The driver port for forecasting: what a caller can do to get a forecast.

The inputs are the drafts and settings the port names. It takes them and waits for the answer.
"""

from __future__ import annotations

from typing import Protocol

from capex_engine.forecast.application.inputs import PortfolioDraft
from capex_engine.forecast.domain.forecast import ReserveForecast
from capex_engine.forecast.domain.settings import ForecastSettings


class Forecasting(Protocol):
    """Forecasts the spend of a portfolio."""

    def forecast(self, draft: PortfolioDraft, settings: ForecastSettings) -> ReserveForecast:
        """The spend distribution of `draft` per period and cumulatively.

        Raises `ValueError` naming the event id and field for an input the hexagon rejects,
        and for a work unit that failed (a grid too big).
        """
        ...
