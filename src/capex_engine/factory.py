"""Composition root: wires registrations into the objects callers use."""

from __future__ import annotations

from capex_engine import registrations
from capex_engine.application.services import ForecastService


def build_forecaster() -> ForecastService:
    """A `ForecastService` with every kernel and the default assumptions."""
    return ForecastService(registrations.kernels(), registrations.defaults())
