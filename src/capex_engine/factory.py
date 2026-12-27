"""Composition root: wires registrations into the objects callers use."""

from __future__ import annotations

from capex_engine import registrations
from capex_engine.adapters.outbound.yaml_preset_source import YamlPresetSource
from capex_engine.application.services import ForecastService, PresetCatalog
from capex_engine.composition import compute_registrations
from capex_engine.domain.model import FamilyRegistry


def build_forecaster() -> ForecastService:
    """A `ForecastService` with every kernel and the default assumptions."""
    return ForecastService(compute_registrations.kernels(), registrations.defaults())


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
