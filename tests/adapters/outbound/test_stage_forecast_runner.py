"""The temporary runner: a forecast through the compute driver port."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from capex_engine.adapters.compute.driven.memory_stage_store import MemoryStageStore
from capex_engine.adapters.outbound.stage_forecast_runner import StageForecastRunner
from capex_engine.base.families.dirac import Dirac
from capex_engine.composition.compute_registrations import kernels
from capex_engine.compute.application.ports.driven.stage_results import StoredStage
from capex_engine.compute.application.services.compute_service import ComputeService
from capex_engine.domain.model import (
    CapexEvent,
    Currency,
    Duration,
    ForecastSettings,
    InflationModel,
    Money,
    Portfolio,
    Rate,
    Renewal,
)

USD = Currency("USD")
SETTINGS = ForecastSettings(start=date(2030, 1, 1), horizon=Duration.from_years(3), currency=USD)


class Recording(MemoryStageStore):
    def __init__(self) -> None:
        super().__init__()
        self.saved: list[tuple[str, str]] = []
        self.removed: list[str] = []

    def save(self, run_id: str, key: str, stored: StoredStage) -> None:
        self.saved.append((run_id, key))
        super().save(run_id, key, stored)

    def remove_run(self, run_id: str) -> None:
        self.removed.append(run_id)
        super().remove_run(run_id)


def portfolio(*ids: str) -> Portfolio:
    events = tuple(
        CapexEvent(
            id=i,
            name=i,
            lifetime=Dirac(Duration.from_years(2)),
            cost=Dirac(Money(Decimal(1000), USD)),
            cost_as_of=date(2030, 1, 1),
            current_age=Dirac(Duration(Decimal(0))),
            quantity=1,
            category=None,
            renewal=Renewal.LIKE_NEW,
            origin=None,
        )
        for i in ids
    )
    return Portfolio(events, InflationModel(Dirac(Rate(Decimal("0.02"))), {}))


def test_the_run_is_discarded_after_a_forecast() -> None:
    store = Recording()
    result = StageForecastRunner(ComputeService(kernels(), store)).run(portfolio("a"), SETTINGS)
    assert len(result.cumulative) == 3
    assert store.saved and {run for run, _ in store.saved} == set(store.removed)


def test_the_run_is_discarded_when_a_stage_fails() -> None:
    store = Recording()
    runner = StageForecastRunner(ComputeService(kernels(), store))
    with pytest.raises(ValueError, match="unique"):
        runner.run(portfolio("a", "a"), SETTINGS)
    assert len(store.removed) == 1


def test_each_forecast_has_its_own_run() -> None:
    store = Recording()
    runner = StageForecastRunner(ComputeService(kernels(), store))
    runner.run(portfolio("a"), SETTINGS)
    runner.run(portfolio("a"), replace(SETTINGS, inflation_points=1))
    assert len(set(store.removed)) == 2
