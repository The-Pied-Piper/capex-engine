"""Speed, memory and answers of `forecast()` through worker processes.

Not a test and not run by pytest (the name does not start with `test_`). Run it from the
repository root, one case and one worker count per process, so the memory it prints belongs to
that run alone:

    uv run python -m tests.benchmarks.parallel_benchmark --case small --workers 3
    uv run python -m tests.benchmarks.parallel_benchmark --case certain --workers in-process
    uv run python -m tests.benchmarks.parallel_benchmark --case uncertain16 --workers 1

Cases (30 years, annual periods, both views, the automatic money step, the default settings; the
portfolio is the one of `tests.compute.domain.pipeline_benchmark`):

- `small`: 5 assets, certain inflation rate;
- `certain`: 100 assets, certain inflation rate;
- `uncertain16`: 100 assets, an uncertain rate, 16 inflation points.

`--threads N` sets the threads each worker's maths libraries may use (default 1, the default of
`build_forecaster`); `--threads 0` leaves the thread pools alone, the behaviour before #122. It is
ignored with `in-process`. `--money-step 3000` sets the money step in dollars (the default is the
automatic step).
`--workers` is a number (real worker processes, that many at a time, bundles of 25 assets) or
`in-process` (the units run one after the other in this process, through the packet
mappings, as a worker would: the reference for the answers). The workers are the real worker
process, `capex_engine.composition.worker_main`.

It prints the wall time, the CPU time of this process and of its workers, the peak memory of this
process, the peak memory of the largest single worker, the peak of the whole process tree's
resident memory (this process and its workers, summed, sampled every 50 ms from /proc; Linux
only), the same two peaks for each stage, the number of work units and the wall time of each
stage, and a digest of the forecast's numbers. The digest is a SHA-256 of every period's dates,
expected spend and quantile table in both views (not of the per-event `drivers`); it is the same at every worker
count if the answers match.
"""

import argparse
import hashlib
import os
import platform
import resource
import sys
import tempfile
import threading
import time
from collections.abc import Sequence
from decimal import Decimal

from capex_engine.adapters.forecast.driven.worker_process_dispatcher import (
    WorkerProcessDispatcher,
)
from capex_engine.base.values import Duration, Money
from capex_engine.composition.forecast_factory import (
    DEFAULT_BUNDLE_SIZE,
    DEFAULT_THREADS_PER_WORKER,
    worker_environment,
)
from capex_engine.forecast.application.ports.driven.work_computing import WorkComputing
from capex_engine.forecast.application.services.forecast_service import ForecastService
from capex_engine.forecast.domain import work_units as wu
from capex_engine.forecast.domain.enums import View
from capex_engine.forecast.domain.forecast import ReserveForecast
from capex_engine.forecast.domain.settings import ForecastSettings
from tests.compute.domain import pipeline_benchmark as pb
from tests.forecast_support import defaults, in_process, to_draft

CASES = {
    "small": (5, False, 16),
    "certain": (100, False, 16),
    "uncertain16": (100, True, 16),
}
WORKER_MODULE = "capex_engine.composition.worker_main"


class CountingDispatcher:
    """Passes everything to `inner` and counts the work units of each stage."""

    def __init__(self, inner: WorkComputing, memory: "TreeMemory") -> None:
        self._inner = inner
        self._memory = memory
        self.units = {"stage 0": 0, "stage 1": 0, "stage 2": 0}
        self.wall = {"stage 0": 0.0, "stage 1": 0.0, "stage 2": 0.0}
        """Seconds spent waiting for the units of each stage (one call computes one stage)."""

    def begin(self) -> str:
        return self._inner.begin()

    def compute[R](self, run: str, units: Sequence[wu.WorkUnit[R]]) -> tuple[R, ...]:
        stage = "stage 2"
        for unit in units:
            stage = {wu.Stage0Unit: "stage 0", wu.Stage1Unit: "stage 1"}.get(type(unit), "stage 2")
            self.units[stage] += 1
            self._memory.stage = stage
        started = time.perf_counter()
        try:
            return self._inner.compute(run, units)
        finally:
            self.wall[stage] += time.perf_counter() - started

    def end(self, run: str) -> None:
        self._inner.end(run)


def digest(result: ReserveForecast) -> str:
    """A SHA-256 of every period's date, expected spend and quantile table, in both views."""
    h = hashlib.sha256()
    for view in (result.per_period, result.cumulative):
        for period in view:
            h.update(repr((period.start, period.end, period.expected.amount)).encode())
            for level, amount in period.table:
                h.update(repr((level, amount.amount)).encode())
    return h.hexdigest()


class TreeMemory:
    """Samples the resident memory of this process and its descendants, and keeps the peak sum."""

    def __init__(self) -> None:
        self.peak_mb = 0.0
        self.stage = "stage 0"
        self.by_stage: dict[str, tuple[float, float]] = {}
        """For each stage: the peak of the summed memory, and of the largest worker's."""
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def __enter__(self) -> "TreeMemory":
        self._thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._stop.set()
        self._thread.join()

    def _run(self) -> None:
        while not self._stop.is_set():
            total, largest = _tree_rss_mb(os.getpid())
            self.peak_mb = max(self.peak_mb, total)
            seen_total, seen_largest = self.by_stage.get(self.stage, (0.0, 0.0))
            self.by_stage[self.stage] = (max(seen_total, total), max(seen_largest, largest))
            self._stop.wait(0.05)


def _children() -> dict[int, list[int]]:
    tree: dict[int, list[int]] = {}
    for entry in os.listdir("/proc"):
        if entry.isdigit():
            try:
                with open(f"/proc/{entry}/stat") as f:
                    parent = int(f.read().rsplit(")", 1)[1].split()[1])
            except (OSError, ValueError, IndexError):
                continue
            tree.setdefault(parent, []).append(int(entry))
    return tree


def _tree_rss_mb(root: int) -> tuple[float, float]:
    """The summed resident memory of `root` and its descendants, and the largest descendant's."""
    tree, total, largest, todo = _children(), 0, 0, [root]
    while todo:
        pid = todo.pop()
        todo.extend(tree.get(pid, []))
        try:
            with open(f"/proc/{pid}/statm") as f:
                pages = int(f.read().split()[1])
        except (OSError, ValueError, IndexError):
            continue
        total += pages
        if pid != root:
            largest = max(largest, pages)
    scale = os.sysconf("SC_PAGE_SIZE") / 2**20
    return total * scale, largest * scale


def run(
    case: str,
    workers: str,
    money_step: str | None = None,
    threads: int = DEFAULT_THREADS_PER_WORKER,
    dated_money_points: int | None = None,
) -> dict[str, object]:
    assets, uncertain, points = CASES[case]
    registry = pb.kernels()
    portfolio = pb.build_portfolio(assets, uncertain)
    defaults_ = ForecastSettings(pb.START, Duration.from_years(1), pb.USD)
    grid_points = defaults_.dated_money_points if dated_money_points is None else dated_money_points
    settings = ForecastSettings(
        start=pb.START,
        horizon=Duration.from_years(pb.YEARS),
        currency=pb.USD,
        money_step=None if money_step is None else Money(Decimal(money_step), pb.USD),
        tail_tolerance=pb.TOLERANCE,
        inflation_points=points,
        views=frozenset(View),
        dated_money_points=grid_points,
    )
    with tempfile.TemporaryDirectory() as folder:
        inner: WorkComputing
        if workers == "in-process":
            inner = in_process(registry)
        else:
            inner = WorkerProcessDispatcher(
                sys.executable,
                WORKER_MODULE,
                folder,
                int(workers),
                None if threads == 0 else worker_environment(threads),
            )
        tree = TreeMemory()
        counting = CountingDispatcher(inner, tree)
        service = ForecastService(counting, defaults(), DEFAULT_BUNDLE_SIZE)
        wall, cpu = time.perf_counter(), time.process_time()
        with tree:
            result = service.forecast(to_draft(portfolio), settings)
        wall = time.perf_counter() - wall
        cpu = time.process_time() - cpu
        own = resource.getrusage(resource.RUSAGE_SELF)
        kids = resource.getrusage(resource.RUSAGE_CHILDREN)
    return {
        "wall s": round(wall, 1),
        "cpu s (this process)": round(cpu, 1),
        "cpu s (workers)": round(kids.ru_utime + kids.ru_stime, 1),
        "peak MB (this process)": round(own.ru_maxrss / 1024),
        "peak MB (largest worker)": round(kids.ru_maxrss / 1024),
        "peak MB (process tree, summed)": round(tree.peak_mb),
        "peak MB by stage (summed, largest worker)": {
            stage: (round(total), round(largest))
            for stage, (total, largest) in sorted(tree.by_stage.items())
        },
        "units": counting.units,
        "wall s by stage": {k: round(v, 1) for k, v in counting.wall.items()},
        "digest": digest(result),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--case", choices=sorted(CASES), required=True)
    parser.add_argument("--workers", required=True, help="a number, or in-process")
    parser.add_argument(
        "--threads",
        type=int,
        default=DEFAULT_THREADS_PER_WORKER,
        help="threads per worker (0 = no limit)",
    )
    parser.add_argument("--money-step", default=None, help="in dollars (default: automatic)")
    parser.add_argument(
        "--dated-money-points",
        type=int,
        default=None,
        help="the private grid of the by-date pricing (default: the setting's default)",
    )
    args = parser.parse_args()
    print(
        f"machine: {os.cpu_count()} CPUs, {platform.machine()}, {platform.system()}, "
        f"Python {platform.python_version()}; case {args.case}, workers {args.workers}, "
        f"money step {args.money_step or 'automatic'}"
    )
    for name, value in run(
        args.case, args.workers, args.money_step, args.threads, args.dated_money_points
    ).items():
        print(f"{name}: {value}")


if __name__ == "__main__":
    main()
