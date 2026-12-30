"""Keeps stage results in a folder: `<root>/<run id>/<key>`, one file for each stored item."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from capex_engine.compute.application.ports.driven.stage_results import (
    StageResultNotFound,
    StageResultStoreError,
    StoredStage,
)


class FolderStageStore:
    """Implements the store port on a folder it is given.

    A file is the shape as comma-separated numbers on one line, then the bytes. A run id and a
    key may hold letters, digits, `-` and `_` only, so a name cannot point out of the folder.
    """

    def __init__(self, root: Path | str) -> None:
        self._root = Path(root)

    def save(self, run_id: str, key: str, stored: StoredStage) -> None:
        run = self._run(run_id)
        target = run / _name(key)
        partial = run / f".{_name(key)}.{uuid.uuid4().hex}.part"  # one for each writer
        header = ",".join(str(n) for n in stored.shape).encode() + b"\n"
        try:
            run.mkdir(parents=True, exist_ok=True)
            partial.write_bytes(header + stored.data)
            partial.replace(target)  # a reader never sees half a file
        except OSError as error:
            try:
                partial.unlink(missing_ok=True)
            except OSError:
                pass  # nothing more can be done: the first error is the one to report
            raise StageResultStoreError(
                f"cannot keep {key!r} of run {run_id!r}: {error}"
            ) from error

    def load(self, run_id: str, key: str) -> StoredStage:
        path = self._run(run_id) / _name(key)
        try:
            content = path.read_bytes()
        except FileNotFoundError:
            raise StageResultNotFound(f"nothing is kept for run {run_id!r} under {key!r}") from None
        except OSError as error:
            raise StageResultStoreError(
                f"cannot read {key!r} of run {run_id!r}: {error}"
            ) from error
        header, _, data = content.partition(b"\n")
        try:
            shape = tuple(int(n) for n in header.decode().split(",") if n)
        except ValueError as error:  # also a damaged file that is not text
            raise StageResultStoreError(f"{key!r} of run {run_id!r} is damaged") from error
        return StoredStage(shape, data)

    def remove_run(self, run_id: str) -> None:
        run = self._run(run_id)
        try:
            shutil.rmtree(run)
        except FileNotFoundError:
            pass  # nothing kept: not an error
        except OSError as error:
            raise StageResultStoreError(f"cannot remove run {run_id!r}: {error}") from error

    def _run(self, run_id: str) -> Path:
        return self._root / _name(run_id)


def _name(text: str) -> str:
    if not text or not all(c.isascii() and (c.isalnum() or c in "-_") for c in text):
        raise StageResultStoreError(f"{text!r} is not a plain name (letters, digits, - and _ only)")
    return text
