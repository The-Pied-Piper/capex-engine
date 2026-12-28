"""Test double: keeps stage results in a dict, for one process."""

from __future__ import annotations

import threading

from capex_engine.compute.application.ports.driven.stage_results import (
    StageResultNotFound,
    StageResultStoreError,
    StoredStage,
)


class MemoryStageStore:
    """Implements the store port in memory. Nothing outlives the object. Safe for threads."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._kept: dict[str, dict[str, StoredStage]] = {}

    def save(self, run_id: str, key: str, stored: StoredStage) -> None:
        _check(run_id)
        _check(key)
        with self._lock:
            self._kept.setdefault(run_id, {})[key] = stored

    def load(self, run_id: str, key: str) -> StoredStage:
        _check(run_id)
        _check(key)
        with self._lock:
            try:
                return self._kept[run_id][key]
            except KeyError:
                raise StageResultNotFound(
                    f"nothing is kept for run {run_id!r} under {key!r}"
                ) from None

    def remove_run(self, run_id: str) -> None:
        _check(run_id)
        with self._lock:
            self._kept.pop(run_id, None)


def _check(name: str) -> None:
    if not name or not all(c.isascii() and (c.isalnum() or c in "-_") for c in name):
        raise StageResultStoreError(f"{name!r} is not a plain name (letters, digits, - and _ only)")
