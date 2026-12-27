"""Keeps stage results in a dict, for one process."""

from __future__ import annotations

from capex_engine.compute.application.ports.driven.stage_results import (
    StageResultNotFound,
    StoredStage,
)


class MemoryStageStore:
    """Implements the store port in memory. Nothing outlives the object."""

    def __init__(self) -> None:
        self._kept: dict[tuple[str, str], StoredStage] = {}

    def save(self, run_id: str, key: str, stored: StoredStage) -> None:
        self._kept[run_id, key] = stored

    def load(self, run_id: str, key: str) -> StoredStage:
        try:
            return self._kept[run_id, key]
        except KeyError:
            raise StageResultNotFound(f"nothing is kept for run {run_id!r} under {key!r}") from None

    def remove_run(self, run_id: str) -> None:
        self._kept = {k: v for k, v in self._kept.items() if k[0] != run_id}
