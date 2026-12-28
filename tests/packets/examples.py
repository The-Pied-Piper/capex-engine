"""Test helper: every kind of compute request and the result a real compute service gives it."""

from __future__ import annotations

from capex_engine.adapters.compute.driven.memory_stage_store import MemoryStageStore
from capex_engine.base.families.dirac import Dirac
from capex_engine.base.values import Rate
from capex_engine.composition import compute_factory
from capex_engine.compute.domain.requests import (
    CategoryOffset,
    DiscardRequest,
    Stage0Request,
    Stage1Part,
    Stage1Request,
    Stage2Request,
    View,
)
from capex_engine.compute.domain.results import (
    DiscardResult,
    Stage0Result,
    Stage1Result,
    Stage2Result,
)
from tests.compute.support import RUN, asset, inflation, settings

type Request = Stage0Request | Stage1Request | Stage2Request | DiscardRequest
type Result = Stage0Result | Stage1Result | Stage2Result | DiscardResult


def conversation() -> list[tuple[Request, Result]]:
    """Stage 0, stage 1, stage 2 and discard, each with the result of a real service."""
    service = compute_factory.build_compute_service(MemoryStageStore())
    assets = (asset("a", category="roof"), asset("b", shape=2.0, scale=8, quantity=3))
    offsets = (CategoryOffset("roof", Dirac(Rate("0.01"))),)
    s = settings(horizon=6, inflation_points=1)
    stage0 = Stage0Request(RUN, s, assets, inflation(offsets=offsets))
    sized = service.size_grids(stage0)
    assert sized.grids is not None, sized.error
    grids = sized.grids
    stage1 = Stage1Request(RUN, s, assets, grids.factors, grids.money, grids.points[0])
    priced = service.price_assets(stage1)
    assert priced.key is not None, priced.error
    parts = (Stage1Part(priced.key, 0, grids.points[0].weight, ("a", "b")),)
    stage2 = Stage2Request(RUN, s, grids.money, grids.replacements, 1, View.CUMULATIVE, parts)
    total = service.total_report_date(stage2)
    assert total.period is not None, total.error
    discard = DiscardRequest(RUN)
    return [
        (stage0, sized),
        (stage1, priced),
        (stage2, total),
        (discard, service.discard_run(discard)),
    ]
