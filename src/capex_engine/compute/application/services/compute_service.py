"""The compute service: has the domain run a stage, keeps or loads stage results, and returns
the result. A stage 1 result is kept as one item for each view and period end; stage 2 loads
only the item it totals."""

from __future__ import annotations

from capex_engine.compute.application.ports.driven.stage_results import (
    StageResultStore,
    StageResultStoreError,
    StoredStage,
)
from capex_engine.compute.domain import pipeline
from capex_engine.compute.domain.kernel import KernelRegistry
from capex_engine.compute.domain.keys import item_key, stage1_key
from capex_engine.compute.domain.requests import (
    DiscardRequest,
    Stage0Request,
    Stage1Request,
    Stage2Request,
)
from capex_engine.compute.domain.results import (
    DiscardResult,
    Stage0Result,
    Stage1Result,
    Stage2Result,
)
from capex_engine.compute.domain.stage_output import Stage1Output

_FAILURES = (ValueError, ArithmeticError, MemoryError, StageResultStoreError)
"""What a stage may raise for its input: a value the calculation rejects, a result too big for
the memory, or a result that is not kept. They come back as an `error` in the result."""


class ComputeService:
    """Runs the stages of `StageComputing` for the kernels and the store it is given."""

    def __init__(self, kernels: KernelRegistry, store: StageResultStore) -> None:
        self._kernels = kernels
        self._store = store

    def size_grids(self, request: Stage0Request) -> Stage0Result:
        try:
            return Stage0Result(grids=pipeline.size_grids(request, self._kernels))
        except _FAILURES as error:
            return Stage0Result(error=str(error))

    def price_assets(self, request: Stage1Request) -> Stage1Result:
        try:
            key = stage1_key(request)
            output = pipeline.price_assets(request, self._kernels)
            for view, end, item in output.items():
                shape, data = item.to_plain()
                self._store.save(request.run_id, item_key(key, view, end), StoredStage(shape, data))
            return Stage1Result(key=key)
        except _FAILURES as error:
            return Stage1Result(error=str(error))

    def total_report_date(self, request: Stage2Request) -> Stage2Result:
        try:
            loaded: dict[str, Stage1Output] = {}
            needed = pipeline.stage2_item(request)
            if needed is not None:  # only the one view and period end that the unit totals
                view, end = needed
                for part in request.parts:
                    if part.key not in loaded:
                        stored = self._store.load(request.run_id, item_key(part.key, view, end))
                        loaded[part.key] = Stage1Output.from_plain(stored.shape, stored.data)
            return Stage2Result(period=pipeline.total_report_date(request, loaded))
        except _FAILURES as error:
            return Stage2Result(error=str(error))

    def discard_run(self, request: DiscardRequest) -> DiscardResult:
        try:
            self._store.remove_run(request.run_id)
            return DiscardResult()
        except _FAILURES as error:
            return DiscardResult(error=str(error))
