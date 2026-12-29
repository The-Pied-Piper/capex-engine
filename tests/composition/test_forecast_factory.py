"""The forecast factory: the n-1 default, what the caller may change, and no NumPy."""

from __future__ import annotations

import os
import subprocess
import sys
from typing import cast

import pytest

from capex_engine.composition import forecast_factory
from capex_engine.composition.forecast_factory import build_forecaster, default_workers
from capex_engine.forecast.application.services.forecast_service import ForecastService


def test_the_default_is_one_fewer_than_the_cores(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("os.cpu_count", lambda: 8)
    assert default_workers() == 7


@pytest.mark.parametrize("cores", [1, 2, None])
def test_the_default_is_at_least_one(monkeypatch: pytest.MonkeyPatch, cores: int | None) -> None:
    monkeypatch.setattr("os.cpu_count", lambda: cores)
    assert default_workers() == 1


def test_the_caller_may_pass_another_number_of_workers_and_bundle_size() -> None:
    forecaster = cast(
        ForecastService, build_forecaster(workers=5, bundle_size=7, folder="somewhere")
    )
    dispatcher = forecaster._work
    assert dispatcher._workers == 5  # type: ignore[attr-defined]
    assert dispatcher._command[-1] == "somewhere"  # type: ignore[attr-defined]
    assert dispatcher._command[-2] == forecast_factory.WORKER_ENTRY_POINT  # type: ignore[attr-defined]
    assert forecaster._bundle_size == 7


def test_the_defaults_are_the_documented_ones(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("os.cpu_count", lambda: 4)
    forecaster = cast(ForecastService, build_forecaster())
    assert forecaster._work._workers == 3  # type: ignore[attr-defined]
    assert forecaster._bundle_size == forecast_factory.DEFAULT_BUNDLE_SIZE == 25
    assert forecaster._work._command[0] == sys.executable  # type: ignore[attr-defined]


def test_a_number_of_workers_below_one_is_refused() -> None:
    with pytest.raises(ValueError, match="workers must be at least 1"):
        build_forecaster(workers=0)


def test_a_bundle_size_below_one_is_refused() -> None:
    with pytest.raises(ValueError, match="bundle_size must be at least 1"):
        build_forecaster(bundle_size=0)


def test_a_new_forecaster_each_time() -> None:
    assert build_forecaster() is not build_forecaster()


NOT_LOADED = (
    "numpy",
    "capex_engine.compute",
    "capex_engine.adapters.compute",
    "capex_engine.distributions.dirac.numerics",
    "capex_engine.distributions.weibull.numerics",
    "capex_engine.distributions.lognormal.numerics",
)


def test_building_the_service_loads_neither_numpy_nor_the_compute_side() -> None:
    code = (
        "import sys\n"
        "from capex_engine.composition.forecast_factory import build_forecaster\n"
        "build_forecaster()\n"
        f"names = {NOT_LOADED!r}\n"
        "loaded = sorted(\n"
        "    m for m in sys.modules if any(m == n or m.startswith(n + '.') for n in names)\n"
        ")\n"
        "print(loaded)\n"
        "sys.exit(1 if loaded else 0)\n"
    )
    done = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, text=True, check=False, timeout=120
    )
    assert done.returncode == 0, done.stdout + done.stderr


def test_the_default_folder_is_under_the_systems_temporary_folder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in ("TMPDIR", "TEMP", "TMP"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(os, "getuid", lambda: 1234, raising=False)
    assert forecast_factory.default_folder() == os.path.join(os.sep + "tmp", "capex-engine-1234")
    monkeypatch.setenv("TMP", "/c/tmp")
    assert forecast_factory.default_folder() == os.path.join("/c/tmp", "capex-engine-1234")
    monkeypatch.setenv("TMPDIR", "/var/scratch")
    assert forecast_factory.default_folder() == os.path.join("/var/scratch", "capex-engine-1234")


def test_two_users_get_two_default_folders(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(os, "getuid", lambda: 1, raising=False)
    first = forecast_factory.default_folder()
    monkeypatch.setattr(os, "getuid", lambda: 2, raising=False)
    assert forecast_factory.default_folder() != first
