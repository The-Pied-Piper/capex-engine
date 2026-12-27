"""`forecast()` for the tests of the numbers: the three stages through a compute service with the
given kernels and an in-memory store, run by the temporary forecast runner."""

from __future__ import annotations

from capex_engine.adapters.compute.driven.memory_stage_store import MemoryStageStore
from capex_engine.adapters.outbound.stage_forecast_runner import StageForecastRunner
from capex_engine.application.inputs import Defaults
from capex_engine.application.services import ForecastService
from capex_engine.compute.application.services.compute_service import ComputeService
from capex_engine.compute.domain.kernel import KernelRegistry
from capex_engine.domain.model import ForecastSettings, Portfolio, ReserveForecast


def forecast(
    portfolio: Portfolio, settings: ForecastSettings, kernels: KernelRegistry
) -> ReserveForecast:
    """The spend distribution of `portfolio` per reporting period and cumulatively."""
    runner = StageForecastRunner(ComputeService(kernels, MemoryStageStore()))
    return runner.run(portfolio, settings)


def forecast_service(kernels: KernelRegistry, defaults: Defaults) -> ForecastService:
    """A `ForecastService` that calculates with `kernels` through the three stages."""
    return ForecastService(
        StageForecastRunner(ComputeService(kernels, MemoryStageStore())), defaults
    )
