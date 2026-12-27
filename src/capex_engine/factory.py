"""Composition root: wires registrations into the objects callers use."""

from __future__ import annotations

from capex_engine import registrations
from capex_engine.adapters.compute.driven.memory_stage_store import MemoryStageStore
from capex_engine.adapters.outbound.stage_forecast_runner import StageForecastRunner
from capex_engine.adapters.outbound.yaml_preset_source import YamlPresetSource
from capex_engine.application.services import ForecastService, PresetCatalog
from capex_engine.composition import compute_factory
from capex_engine.domain.model import FamilyRegistry


def build_forecaster() -> ForecastService:
    """A `ForecastService` with every kernel and the default assumptions.

    The calculation runs through a compute service that keeps its stage results in memory.
    """
    runner = StageForecastRunner(compute_factory.build_compute_service(MemoryStageStore()))
    return ForecastService(runner, registrations.defaults())


def build_families() -> FamilyRegistry:
    """A new registry of the families that can build and fit distributions.

    For callers that parse or write distributions (`from_params`, `params()`) or fit them
    (`fit_quantiles`) without importing registrations or plugins.
    """
    return registrations.families()


def build_preset_catalog() -> PresetCatalog:
    """A `PresetCatalog` over every pack in `registrations.PACKS`.

    Raises `PresetFileError` if a pack file is invalid.
    """
    source = YamlPresetSource(registrations.PACKS.roots())
    return PresetCatalog(source)
