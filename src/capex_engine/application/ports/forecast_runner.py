"""The outbound port that runs a forecast on a resolved portfolio. Adapters implement it;
application owns it. Temporary: the forecast hexagon's work port replaces it (ticket #106)."""

from __future__ import annotations

from typing import Protocol

from capex_engine.domain.model import ForecastSettings, Portfolio, ReserveForecast


class ForecastRunner(Protocol):
    """Where the calculation of a forecast is done. Application never does it itself."""

    def run(self, portfolio: Portfolio, settings: ForecastSettings) -> ReserveForecast:
        """The spend distribution of `portfolio` per reporting period and cumulatively.

        Raises `ValueError` for a portfolio without events, two events with one id, and for
        whatever the calculation reports (a grid too big, a rate of -100%).
        """
        ...
