"""Keeps stage results in a folder: `<root>/<run id>/<key>`, one file for each result."""

from __future__ import annotations

import shutil
from pathlib import Path

from capex_engine.compute.application.ports.driven.stage_results import (
    StageResultNotFound,
    StoredStage,
)


class FolderStageStore:
    """Implements the store port on a folder it is given.

    A file is the shape as comma-separated numbers on one line, then the bytes. A run id and a
    key may hold letters, digits, `-` and `_` only, so a name cannot point out of the folder.
    """

    def __init__(self, root: Path) -> None:
        self._root = root

    def save(self, run_id: str, key: str, stored: StoredStage) -> None:
        run = self._run(run_id)
        run.mkdir(parents=True, exist_ok=True)
        target = run / _name(key)
        partial = run / f".{_name(key)}.part"
        header = ",".join(str(n) for n in stored.shape).encode() + b"\n"
        partial.write_bytes(header + stored.data)
        partial.replace(target)  # a reader never sees half a file

    def load(self, run_id: str, key: str) -> StoredStage:
        path = self._run(run_id) / _name(key)
        try:
            content = path.read_bytes()
        except FileNotFoundError:
            raise StageResultNotFound(f"nothing is kept for run {run_id!r} under {key!r}") from None
        header, _, data = content.partition(b"\n")
        return StoredStage(tuple(int(n) for n in header.decode().split(",") if n), data)

    def remove_run(self, run_id: str) -> None:
        shutil.rmtree(self._run(run_id), ignore_errors=True)

    def _run(self, run_id: str) -> Path:
        return self._root / _name(run_id)


def _name(text: str) -> str:
    if not text or not all(c.isascii() and (c.isalnum() or c in "-_") for c in text):
        raise ValueError(f"{text!r} is not a plain name (letters, digits, - and _ only)")
    return text
