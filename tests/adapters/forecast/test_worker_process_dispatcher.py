"""The worker-process dispatcher, with real worker processes and with workers that misbehave.

Most tests of forecasts use the in-process dispatcher (`tests/forecast_support.py`); these are the
smaller set that spawns processes. A misbehaving worker is `tests/adapters/forecast/fake_worker.py`:
the dispatcher names it as the worker entry point and is not told what it is.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from capex_engine.adapters.forecast.driven.worker_process_dispatcher import (
    WorkerProcessDispatcher,
)
from capex_engine.base.families.dirac import Dirac
from capex_engine.base.families.uniform_rate import UniformRate
from capex_engine.base.families.weibull import Weibull
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.composition import forecast_registrations as registrations
from capex_engine.composition.forecast_factory import build_forecaster
from capex_engine.forecast.application.inputs import EventDraft, InflationDraft, PortfolioDraft
from capex_engine.forecast.application.ports.driven.work_computing import WorkComputingError
from capex_engine.forecast.application.ports.driver.forecasting import ForecastFailedError
from capex_engine.forecast.application.services.forecast_service import ForecastService
from capex_engine.forecast.domain import work_units as wu
from capex_engine.forecast.domain.settings import ForecastSettings
from tests.forecast_support import in_process
from tests.packs.test_rental_examples import SETTINGS as RENTAL_SETTINGS
from tests.packs.test_rental_examples import check_golden, owner_occupied

ROOT = Path(__file__).resolve().parents[3]
FAKE = "tests.adapters.forecast.fake_worker"
REAL = "capex_engine.composition.worker_main"
USD = Currency("USD")
START = date(2030, 1, 1)
SETTINGS = ForecastSettings(start=START, horizon=Duration.from_years(8), currency=USD)


@pytest.fixture(autouse=True)
def from_the_repository_root(monkeypatch: pytest.MonkeyPatch) -> None:
    """The fake worker is `python -m tests...`, found from the repository root."""
    monkeypatch.chdir(ROOT)


def draft() -> PortfolioDraft:
    def event(id_: str, years: int, shape: float, category: str | None) -> EventDraft:
        return EventDraft(
            id=id_,
            name=id_,
            lifetime=Weibull(shape, Duration.from_years(years)),
            cost=Dirac(Money(Decimal(1500), USD)),
            cost_as_of=START,
            current_age=Dirac(Duration.from_years(1)),
            quantity=2,
            category=category,
        )

    return PortfolioDraft(
        (
            event("roof", 9, 3.0, "building"),
            event("boiler", 6, 2.5, "building"),
            event("van", 5, 4.0, None),
            event("fridge", 4, 3.5, None),
            event("floor", 7, 2.0, "building"),
        ),
        InflationDraft(categories={"building": Dirac(Rate("0.01"))}),
    )


def dispatcher(folder: Path, workers: int = 2, worker: str = FAKE) -> WorkerProcessDispatcher:
    return WorkerProcessDispatcher(sys.executable, worker, str(folder), workers)


def pids(folder: Path) -> list[int]:
    return sorted(int(p.name) for p in (folder.parent / "pids").iterdir())


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def a_stage_1_unit() -> wu.Stage1Unit:
    asset = wu.WorkAsset(
        "a",
        Weibull(3.0, Duration.from_years(5)),
        Dirac(Money(Decimal(100), USD)),
        START,
        Dirac(Duration(Decimal(0))),
        1,
        None,
    )
    settings = wu.WorkSettings(
        START,
        Duration.from_years(3),
        USD,
        wu.WorkReportPeriod.YEAR,
        frozenset(wu.WorkView),
        wu.WorkTimeStep.DAY,
        None,
        1e-9,
        1,
        262_144,
        91.3125,
    )
    return wu.Stage1Unit(
        settings,
        (asset,),
        (wu.WorkAssetFactors(1.0, 1.0, 1.0),),
        wu.WorkMoneyGrid(100.0, 1024),
        wu.WorkInflationPoint(1.0, 0.02, ()),
    )


# ---- Real workers: the same numbers as in process ----


@pytest.mark.parametrize("workers", [1, 3])
def test_a_forecast_through_worker_processes_equals_the_in_process_forecast(
    tmp_path: Path, workers: int
) -> None:
    in_one_process = ForecastService(in_process(), registrations.defaults(), 2)
    expected = in_one_process.forecast(draft(), SETTINGS)
    forecaster = build_forecaster(workers=workers, bundle_size=2, folder=str(tmp_path / "store"))
    assert forecaster.forecast(draft(), SETTINGS) == expected


def test_an_uncertain_rate_goes_through_real_worker_processes(tmp_path: Path) -> None:
    """The registered `uniform-rate` crosses the packets and gives the in-process answer."""
    uncertain = replace(
        draft(),
        inflation=InflationDraft(economy=UniformRate(Rate("0"), Rate("0.06"))),
    )
    in_one_process = ForecastService(in_process(), registrations.defaults(), 2)
    forecaster = build_forecaster(workers=2, bundle_size=2, folder=str(tmp_path / "store"))
    expected = in_one_process.forecast(uncertain, SETTINGS)
    assert forecaster.forecast(uncertain, SETTINGS) == expected
    assert expected != in_one_process.forecast(draft(), SETTINGS)


@pytest.mark.parametrize("workers", [1, 3])
def test_the_golden_example_is_the_same_with_worker_processes(tmp_path: Path, workers: int) -> None:
    forecaster = build_forecaster(workers=workers, folder=str(tmp_path / "store"))
    check_golden("owner_occupied", forecaster.forecast(owner_occupied(), RENTAL_SETTINGS))


def test_one_unit_is_one_worker_and_the_discard_is_one_more(tmp_path: Path) -> None:
    folder = tmp_path / "real"
    service = ForecastService(
        dispatcher(folder, workers=2, worker=FAKE), registrations.defaults(), 2
    )
    service.forecast(draft(), SETTINGS)
    counted = in_process()
    ForecastService(counted, registrations.defaults(), 2).forecast(draft(), SETTINGS)
    # stage 0, the stage 1 units and the stage 2 units, and the discard message
    assert len(pids(folder)) == sum(counted.batches) + 1
    assert sum(counted.batches) == len(counted.packets)


def test_the_run_leaves_nothing_in_the_folder_and_no_process_alive(tmp_path: Path) -> None:
    folder = tmp_path / "real"
    ForecastService(dispatcher(folder), registrations.defaults(), 2).forecast(draft(), SETTINGS)
    assert not any(folder.iterdir())
    assert not any(alive(pid) for pid in pids(folder))


def test_a_setting_the_compute_side_rejects_is_a_failed_result_and_not_an_exception(
    tmp_path: Path,
) -> None:
    unit = a_stage_1_unit()
    bad = wu.Stage1Unit(
        replace(unit.settings, tail_trim=0.5),
        unit.assets,
        unit.factors,
        unit.money,
        unit.point,
    )
    folder = tmp_path / "real"
    d = dispatcher(folder)
    (result,) = d.compute("r1", [bad])
    assert result.key is None
    assert result.error is not None
    assert "tail_trim" in result.error
    d.end("r1")


def test_a_non_default_tail_trim_gives_the_same_table_as_in_process(tmp_path: Path) -> None:
    loose = ForecastSettings(
        start=START, horizon=Duration.from_years(8), currency=USD, tail_tolerance=1e-6
    )
    settings = replace(loose, tail_trim=1e-9)
    in_one_process = ForecastService(in_process(), registrations.defaults(), 2)
    expected = in_one_process.forecast(draft(), settings)
    assert expected != in_one_process.forecast(draft(), loose)  # the setting does something
    forecaster = build_forecaster(workers=2, bundle_size=2, folder=str(tmp_path / "store"))
    assert forecaster.forecast(draft(), settings) == expected


# ---- The environment of the workers ----


def test_workers_start_with_the_environment_given_or_else_the_callers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OMP_NUM_THREADS", "8")
    dispatcher(tmp_path / "threads").compute("r1", [a_stage_1_unit()])
    assert (tmp_path / "threads.txt").read_text().split(",")[0] == "8"
    given = tmp_path / "given"
    given.mkdir()
    env = {**os.environ, "OMP_NUM_THREADS": "1"}
    WorkerProcessDispatcher(sys.executable, FAKE, str(given / "threads"), 1, env).compute(
        "r1", [a_stage_1_unit()]
    )
    assert (given / "threads.txt").read_text().split(",")[0] == "1"


# ---- Workers that misbehave ----


@pytest.mark.parametrize(
    ("mode", "message"),
    [
        ("crash", r"exited with code 3: boom: the worker fell over"),
        ("empty", r"exited with code 0"),
        ("garbage", r"could not be read"),
        ("refuse", r"refused the packet \(it reads version 4\): too new for me"),
        ("newer", r"answered in version 4, and this adapter reads version 3"),
    ],
)
def test_a_worker_that_misbehaves_is_the_ports_error(
    tmp_path: Path, mode: str, message: str
) -> None:
    with pytest.raises(WorkComputingError, match=message):
        dispatcher(tmp_path / mode).compute("r1", [a_stage_1_unit()])


def test_a_worker_that_cannot_be_started_is_the_ports_error(tmp_path: Path) -> None:
    broken = WorkerProcessDispatcher(str(tmp_path / "no-such-python"), REAL, str(tmp_path), 1)
    with pytest.raises(WorkComputingError, match="could not be started"):
        broken.compute("r1", [a_stage_1_unit()])


def test_a_discard_that_a_worker_cannot_do_is_the_ports_error(tmp_path: Path) -> None:
    with pytest.raises(WorkComputingError, match="exited with code 3"):
        dispatcher(tmp_path / "crash").end("r1")


def test_a_dead_worker_ends_the_run_and_the_service_raises_its_own_error(tmp_path: Path) -> None:
    class Recording(WorkerProcessDispatcher):
        ended: list[str] = []

        def end(self, run: str) -> None:
            self.ended.append(run)
            super().end(run)

    recording = Recording(sys.executable, FAKE, str(tmp_path / "crash"), 2)
    service = ForecastService(recording, registrations.defaults(), 2)
    with pytest.raises(ForecastFailedError, match="exited with code 3"):
        service.forecast(draft(), SETTINGS)
    assert len(recording.ended) == 1  # ended although the discard worker died too


def test_the_other_workers_are_killed_when_one_dies(tmp_path: Path) -> None:
    folder = tmp_path / "slowcrash"
    unit = a_stage_1_unit()
    crash = replace(unit, assets=(replace(unit.assets[0], id="crash"),))
    threads_before = threading.active_count()
    began = time.monotonic()
    with pytest.raises(WorkComputingError, match="exited with code 3"):
        dispatcher(folder, workers=3).compute("r1", [crash, unit, unit])
    assert threading.active_count() == threads_before  # no thread of the dispatcher is left
    assert time.monotonic() - began < 60  # the siblings sleep 120 s: they were killed, not waited
    started = pids(folder)
    assert len(started) == 3
    assert not any(alive(pid) for pid in started)


def test_a_worker_that_writes_a_lot_to_standard_error_does_not_hang_the_run(
    tmp_path: Path,
) -> None:
    results = dispatcher(tmp_path / "noisy", workers=1).compute("r1", [a_stage_1_unit()])
    assert [r.key for r in results] == ["k"]


def test_a_big_packet_does_not_hang_a_worker_that_fills_standard_error_first(
    tmp_path: Path,
) -> None:
    unit = a_stage_1_unit()
    big = replace(unit, assets=unit.assets * 600, factors=unit.factors * 600)
    results = dispatcher(tmp_path / "noisyfirst", workers=2).compute("r1", [big, big, big])
    assert [r.key for r in results] == ["k"] * 3


def test_a_forecast_in_a_thread_the_main_thread_does_not_wait_for_still_finishes(
    tmp_path: Path,
) -> None:
    script = tmp_path / "script.py"
    script.write_text(
        "import sys, threading\n"
        "from pathlib import Path\n"
        "from tests.adapters.forecast.test_worker_process_dispatcher import (\n"
        "    a_stage_1_unit, dispatcher)\n"
        "folder = Path(sys.argv[1]) / 'count'\n"
        "def run():\n"
        "    results = dispatcher(folder, workers=2).compute('r1', [a_stage_1_unit()] * 3)\n"
        "    (Path(sys.argv[1]) / 'done.txt').write_text(','.join(r.key for r in results))\n"
        "threading.Thread(target=run).start()\n"  # the main thread ends at once
    )
    environment = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    subprocess.run([sys.executable, str(script), str(tmp_path)], check=True, env=environment)
    assert (tmp_path / "done.txt").read_text() == "k,k,k"
    assert not any(alive(pid) for pid in pids(tmp_path / "count"))


def test_at_most_n_workers_run_at_once_and_n_run_when_there_is_work(tmp_path: Path) -> None:
    folder = tmp_path / "count"
    results = dispatcher(folder, workers=3).compute("r1", [a_stage_1_unit()] * 8)
    assert [r.key for r in results] == ["k"] * 8
    seen = [int(line) for line in (folder.parent / "widest.txt").read_text().split()]
    assert len(seen) == 8
    assert max(seen) == 3


def test_one_worker_at_a_time_when_n_is_one(tmp_path: Path) -> None:
    folder = tmp_path / "count"
    dispatcher(folder, workers=1).compute("r1", [a_stage_1_unit()] * 3)
    seen = [int(line) for line in (folder.parent / "widest.txt").read_text().split()]
    assert seen == [1, 1, 1]


def test_the_results_come_back_in_the_order_of_the_units(tmp_path: Path) -> None:
    unit = a_stage_1_unit()
    bad = wu.Stage1Unit(
        replace(unit.settings, tail_trim=0.5),
        unit.assets,
        unit.factors,
        unit.money,
        unit.point,
    )
    results = dispatcher(tmp_path / "real", workers=3, worker=FAKE).compute(
        "r1", [unit, bad, unit, bad]
    )
    assert [r.error is None for r in results] == [True, False, True, False]
    assert results[0] == results[2]
    dispatcher(tmp_path / "real").end("r1")


def test_a_run_id_is_fresh_each_time_and_text() -> None:
    d = dispatcher(Path("unused"))
    first, second = d.begin(), d.begin()
    assert first != second
    assert len(first) == 32
    int(first, 16)


def test_workers_below_one_are_refused() -> None:
    with pytest.raises(ValueError, match="workers"):
        dispatcher(Path("x"), workers=0)
