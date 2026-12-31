"""Composition root of the forecast hexagon: builds the forecast service and the worker-process
dispatcher behind it, the preset catalog, the distribution catalog and the three driver adapters
in front of them.

It never imports the compute side: the dispatcher names the worker entry point as text, so a
forecast host does not load NumPy.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass

from capex_engine.adapters.forecast.driven.worker_process_dispatcher import (
    WorkerProcessDispatcher,
)
from capex_engine.adapters.forecast.driven.yaml_preset_source import YamlPresetSource
from capex_engine.adapters.forecast.driver.distribution_adapter import DistributionAdapter
from capex_engine.adapters.forecast.driver.preset_adapter import PresetAdapter
from capex_engine.adapters.forecast.driver.request_adapter import RequestAdapter
from capex_engine.composition import forecast_registrations
from capex_engine.forecast.application.ports.driven.work_computing import WorkComputing
from capex_engine.forecast.application.ports.driver.distributions import Distributions
from capex_engine.forecast.application.ports.driver.forecasting import Forecasting
from capex_engine.forecast.application.ports.driver.presets import Presets
from capex_engine.forecast.application.services.distribution_catalog import DistributionCatalog
from capex_engine.forecast.application.services.forecast_service import ForecastService
from capex_engine.forecast.application.services.preset_catalog import PresetCatalog

WORKER_ENTRY_POINT = "capex_engine.composition.worker_main"
"""The module that starts a worker process, as text (`worker_main` is on the compute side)."""

DEFAULT_BUNDLE_SIZE = 25
"""How many assets go in one stage 1 work unit unless the caller says otherwise."""


DEFAULT_THREADS_PER_WORKER = 1
"""How many threads each worker's maths libraries may use unless the caller says otherwise: the
workers already share the machine's cores, so a pool of threads in each only competes."""


THREAD_VARIABLES = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")
"""The variables that size the thread pools of OpenMP, OpenBLAS and MKL."""


def worker_environment(threads: int) -> dict[str, str]:
    """This process's environment with the thread-pool variables set to `threads`, replacing any
    value they had: the environment the local dispatcher starts its workers with. Raises
    `ValueError` for `threads` below 1."""
    if threads < 1:
        raise ValueError(f"threads_per_worker must be at least 1, got {threads}")
    return {**os.environ, **dict.fromkeys(THREAD_VARIABLES, str(threads))}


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
    *,
    workers: int | None = None,
    bundle_size: int | None = None,
    folder: str | None = None,
    threads_per_worker: int | None = None,
    work: WorkComputing | None = None,
) -> Forecasting:
    """A `ForecastService` that has `work` compute its work units, by default the local
    worker-process dispatcher.

    `workers` is how many worker processes run at once (`default_workers()` if `None`), and
    `folder` where they keep stage results for the length of a forecast (`default_folder()`) and
    `threads_per_worker` how many threads each worker's maths libraries may use
    (`DEFAULT_THREADS_PER_WORKER`, 1); all three belong to the local dispatcher, so giving any of
    them with a `work` raises `ValueError`. `threads_per_worker` changes the run time only; the
    environment the workers get is copied from this process here, when the forecaster is built.
    `bundle_size` is how many assets go in one stage 1 work unit (`DEFAULT_BUNDLE_SIZE`).
    `workers` never changes the answer; `bundle_size` can move a few table entries slightly
    (within the allowance for bundles in docs/architecture.md). Raises `ValueError` for a
    value below 1.
    """
    if work is None:
        work = WorkerProcessDispatcher(
            python=sys.executable,
            worker=WORKER_ENTRY_POINT,
            folder=default_folder() if folder is None else folder,
            workers=default_workers() if workers is None else workers,
            environment=worker_environment(
                DEFAULT_THREADS_PER_WORKER if threads_per_worker is None else threads_per_worker
            ),
        )
    elif workers is not None or folder is not None or threads_per_worker is not None:
        raise ValueError(
            "workers, folder and threads_per_worker belong to the local dispatcher, "
            "not to a given work"
        )
    return ForecastService(
        work,
        forecast_registrations.defaults(),
        DEFAULT_BUNDLE_SIZE if bundle_size is None else bundle_size,
    )


def build_preset_catalog() -> Presets:
    """A `PresetCatalog` over every pack in `forecast_registrations.PACKS`.

    Raises `PresetFileError` if a pack file is invalid.
    """
    return PresetCatalog(YamlPresetSource(forecast_registrations.PACKS.roots()))


def build_distribution_catalog() -> Distributions:
    """A `DistributionCatalog`: lists the families, builds, writes out and fits distributions."""
    return DistributionCatalog(forecast_registrations.fitters())


@dataclass(frozen=True, slots=True)
class ForecastHexagon:
    """The forecast hexagon with its three driver adapters.

    A host's API handler uses only the three adapters, which take and give the dataclasses of
    `capex_engine.api.dto`. A notebook or a test may call the three driver ports directly, with
    domain values.
    """

    request_adapter: RequestAdapter
    preset_adapter: PresetAdapter
    distribution_adapter: DistributionAdapter
    forecasting: Forecasting
    presets: Presets
    distributions: Distributions


def build_forecast_hexagon(
    *,
    workers: int | None = None,
    bundle_size: int | None = None,
    folder: str | None = None,
    threads_per_worker: int | None = None,
    work: WorkComputing | None = None,
) -> ForecastHexagon:
    """The forecast hexagon and the three adapters in front of it.

    The arguments are those of `build_forecaster`. Raises `PresetFileError` if a pack file is
    invalid.
    """
    forecasting = build_forecaster(
        workers=workers,
        bundle_size=bundle_size,
        folder=folder,
        threads_per_worker=threads_per_worker,
        work=work,
    )
    presets = build_preset_catalog()
    distributions = build_distribution_catalog()
    return ForecastHexagon(
        request_adapter=RequestAdapter(forecasting),
        preset_adapter=PresetAdapter(presets),
        distribution_adapter=DistributionAdapter(distributions),
        forecasting=forecasting,
        presets=presets,
        distributions=distributions,
    )
