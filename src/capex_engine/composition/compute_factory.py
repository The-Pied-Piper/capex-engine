"""Composition root of the compute hexagon: builds the compute service from a store."""

from __future__ import annotations

from capex_engine.composition import compute_registrations
from capex_engine.compute.application.ports.driven.stage_results import StageResultStore
from capex_engine.compute.application.services.compute_service import ComputeService


def build_compute_service(store: StageResultStore) -> ComputeService:
    """A `ComputeService` with every kernel, keeping its stage results in `store`."""
    return ComputeService(compute_registrations.kernels(), store)
