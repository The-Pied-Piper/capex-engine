"""The driven port for keeping stage results.

A stage result is kept in plain form: bytes with their shape, under a run id and a key. The port
names no domain type and no technology.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class StageResultNotFound(Exception):  # noqa: N818
    """Nothing is kept under the run id and key."""


@dataclass(frozen=True, slots=True)
class StoredStage:
    """A stage result in plain form: `data` holds 64-bit floats, laid out as `shape` says."""

    shape: tuple[int, ...]
    data: bytes


class StageResultStore(Protocol):
    """Keeps stage results under a run id and a key."""

    def save(self, run_id: str, key: str, stored: StoredStage) -> None:
        """Keep `stored`; a result already kept under the same run id and key is replaced."""
        ...

    def load(self, run_id: str, key: str) -> StoredStage:
        """What `save` kept. Raises `StageResultNotFound` if nothing is kept under them."""
        ...

    def remove_run(self, run_id: str) -> None:
        """Remove everything kept under `run_id`. A run with nothing kept is not an error."""
        ...
