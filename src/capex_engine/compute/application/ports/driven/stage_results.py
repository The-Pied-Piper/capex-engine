"""The driven port for keeping stage results.

A stage result is kept in plain form: bytes with their shape, under a run id and a key. The port
names no domain type and no technology. A run id and a key are plain
names (letters, digits, `-` and `_`); any other name, and any failure to keep, read or remove, is
a `StageResultStoreError`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class StageResultStoreError(Exception):
    """The store could not keep, read or remove a result."""


class StageResultNotFound(StageResultStoreError):
    """Nothing is kept under the run id and key."""


@dataclass(frozen=True, slots=True)
class StoredStage:
    """A stage result in plain form: `data` holds 64-bit floats, laid out as `shape` says."""

    shape: tuple[int, ...]
    data: bytes


class StageResultStore(Protocol):
    """Keeps stage results under a run id and a key."""

    def save(self, run_id: str, key: str, stored: StoredStage) -> None:
        """Keep `stored`; a result already kept under the same run id and key is replaced.

        Raises `StageResultStoreError` if it cannot be kept.
        """
        ...

    def load(self, run_id: str, key: str) -> StoredStage:
        """What `save` kept. Raises `StageResultNotFound` if nothing is kept under them, and
        `StageResultStoreError` if it cannot be read."""
        ...

    def remove_run(self, run_id: str) -> None:
        """Remove everything kept under `run_id`. A run with nothing kept is not an error; one
        that cannot be removed raises `StageResultStoreError`."""
        ...
