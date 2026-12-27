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


def test_threads_may_share_one_store() -> None:
    import threading

    store = MemoryStageStore()
    failures: list[Exception] = []

    def work(run: str) -> None:
        try:
            for i in range(300):
                store.save(run, f"k{i}", STORED)
                store.load(run, f"k{i}")
                if i % 10 == 9:
                    store.remove_run(run)
                    store.save(run, "again", STORED)
        except Exception as error:  # noqa: BLE001 - the test reports any failure
            failures.append(error)

    threads = [threading.Thread(target=work, args=(f"run{n}",)) for n in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert failures == []


def test_names_must_be_plain_as_in_the_folder_store() -> None:
    from capex_engine.compute.application.ports.driven.stage_results import StageResultStoreError

    with pytest.raises(StageResultStoreError):
        MemoryStageStore().save("run.1", "k", STORED)
