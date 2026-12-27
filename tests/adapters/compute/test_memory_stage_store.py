"""The in-memory store."""

from __future__ import annotations

import pytest

from capex_engine.adapters.compute.driven.memory_stage_store import MemoryStageStore
from capex_engine.compute.application.ports.driven.stage_results import (
    StageResultNotFound,
    StageResultStore,
    StoredStage,
)

STORED = StoredStage((1,), b"12345678")


def test_it_keeps_and_gives_back_and_removes_by_run() -> None:
    store: StageResultStore = MemoryStageStore()
    store.save("one", "k", STORED)
    store.save("two", "k", STORED)
    assert store.load("one", "k") == STORED
    store.remove_run("one")
    store.remove_run("one")
    with pytest.raises(StageResultNotFound):
        store.load("one", "k")
    assert store.load("two", "k") == STORED
