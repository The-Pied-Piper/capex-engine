"""The folder store: stage results as files under `<root>/<run id>/<key>`."""

from __future__ import annotations

from pathlib import Path

import pytest

from capex_engine.adapters.compute.driven.folder_stage_store import FolderStageStore
from capex_engine.compute.application.ports.driven.stage_results import (
    StageResultNotFound,
    StageResultStore,
    StoredStage,
)

STORED = StoredStage((2, 3), bytes(range(48)))


def test_it_meets_the_port(tmp_path: Path) -> None:
    store: StageResultStore = FolderStageStore(tmp_path)
    store.save("run", "key", STORED)
    assert store.load("run", "key") == STORED


def test_a_result_is_one_file_under_its_run(tmp_path: Path) -> None:
    FolderStageStore(tmp_path).save("run-1", "abc", STORED)
    assert [p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()] == [
        "run-1/abc"
    ]


def test_bytes_that_look_like_a_line_break_survive(tmp_path: Path) -> None:
    store = FolderStageStore(tmp_path)
    tricky = StoredStage((4,), b"\n\n,\r\n")
    store.save("run", "key", tricky)
    assert store.load("run", "key") == tricky


def test_saving_again_replaces(tmp_path: Path) -> None:
    store = FolderStageStore(tmp_path)
    store.save("run", "key", STORED)
    store.save("run", "key", StoredStage((1,), b"12345678"))
    assert store.load("run", "key") == StoredStage((1,), b"12345678")
    assert [p.name for p in (tmp_path / "run").iterdir()] == ["key"]  # no half-written file left


def test_a_result_that_is_not_kept_is_not_found(tmp_path: Path) -> None:
    store = FolderStageStore(tmp_path)
    with pytest.raises(StageResultNotFound, match="nothing is kept"):
        store.load("run", "key")
    store.save("run", "other", STORED)
    with pytest.raises(StageResultNotFound):
        store.load("run", "key")


def test_remove_run_removes_that_run_only(tmp_path: Path) -> None:
    store = FolderStageStore(tmp_path)
    store.save("one", "k", STORED)
    store.save("two", "k", STORED)
    store.remove_run("one")
    store.remove_run("one")  # nothing left: not an error
    with pytest.raises(StageResultNotFound):
        store.load("one", "k")
    assert store.load("two", "k") == STORED


@pytest.mark.parametrize("name", ["", "..", "a/b", "../x", "a.b", "a b", "é", "a\\b", "/abs"])
def test_a_name_cannot_point_out_of_the_folder(tmp_path: Path, name: str) -> None:
    store = FolderStageStore(tmp_path / "root")
    for call in (
        lambda: store.save(name, "k", STORED),
        lambda: store.save("run", name, STORED),
        lambda: store.load(name, "k"),
        lambda: store.load("run", name),
        lambda: store.remove_run(name),
    ):
        with pytest.raises(ValueError, match="plain name"):
            call()
    assert not (tmp_path / "root").exists()
