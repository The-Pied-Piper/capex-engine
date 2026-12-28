"""Composition root of the forecast hexagon: builds the forecast service and the worker-process
dispatcher behind it.

It never imports the compute side: the dispatcher names the worker entry point as text, so a
forecast host does not load NumPy.
"""

from __future__ import annotations

import os
import sys

from capex_engine import registrations
from capex_engine.adapters.forecast.driven.worker_process_dispatcher import (
    WorkerProcessDispatcher,
)
from capex_engine.application.services import ForecastService

WORKER_ENTRY_POINT = "capex_engine.composition.worker_main"
"""The module that starts a worker process, as text (`worker_main` is on the compute side)."""

DEFAULT_BUNDLE_SIZE = 25
"""How many assets go in one stage 1 work unit unless the caller says otherwise."""


def default_workers() -> int:
    """One fewer than the machine's cores, and at least 1: the number of work packets that run at
    once. It changes the run time only, never the answer."""
    return max(1, (os.cpu_count() or 1) - 1)


def default_folder() -> str:
    """Where the workers keep stage results unless the caller says: `capex-engine` under the
    system's temporary folder (`TMPDIR`, `TEMP` or `TMP`, else `/tmp`), with the user's id after
    it where the platform has one, so that two users on one machine do not share a folder."""
    name = "capex-engine"
    getuid = getattr(os, "getuid", None)
    if getuid is not None:
        name = f"{name}-{getuid()}"
    for variable in ("TMPDIR", "TEMP", "TMP"):
        found = os.environ.get(variable)
        if found:
            return os.path.join(found, name)
    return os.path.join(os.sep + "tmp", name)


def build_forecaster(
    *, workers: int | None = None, bundle_size: int | None = None, folder: str | None = None
) -> ForecastService:
    """A `ForecastService` that has worker processes compute its work units.

    `workers` is how many run at once (`default_workers()` if `None`), `bundle_size` how many
    assets go in one stage 1 work unit (`DEFAULT_BUNDLE_SIZE`), and `folder` where the workers
    keep stage results for the length of a forecast (`default_folder()`). `workers` never changes
    the answer; `bundle_size` can move a few table entries slightly (within the allowance for
    bundles in docs/architecture.md). Raises `ValueError` for a
    value below 1.
    """
    dispatcher = WorkerProcessDispatcher(
        python=sys.executable,
        worker=WORKER_ENTRY_POINT,
        folder=default_folder() if folder is None else folder,
        workers=default_workers() if workers is None else workers,
    )
    return ForecastService(
        dispatcher,
        registrations.defaults(),
        DEFAULT_BUNDLE_SIZE if bundle_size is None else bundle_size,
    )
