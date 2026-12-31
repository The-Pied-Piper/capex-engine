from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from capex_engine.adapters.forecast.driven.worker_process_dispatcher import (
    WorkerProcessDispatcher,
)
from capex_engine.adapters.forecast.driver.distribution_adapter import DistributionAdapter
from capex_engine.adapters.forecast.driver.preset_adapter import PresetAdapter
from capex_engine.adapters.forecast.driver.request_adapter import RequestAdapter
from capex_engine.base.distribution import Distribution
from capex_engine.base.families.dirac import Dirac
from capex_engine.base.families.weibull import Weibull
from capex_engine.base.values import Currency, Duration, Money
from capex_engine.composition import forecast_factory as factory
from capex_engine.composition import forecast_registrations as registrations
from capex_engine.composition.forecast_factory import (
    DEFAULT_THREADS_PER_WORKER,
    THREAD_VARIABLES,
    build_distribution_catalog,
    build_forecast_hexagon,
    build_forecaster,
    build_preset_catalog,
    worker_environment,
)
from capex_engine.composition.preset_packs import PresetPacks
from capex_engine.forecast.application.inputs import EventDraft, PortfolioDraft
from capex_engine.forecast.application.services.distribution_catalog import DistributionCatalog
from capex_engine.forecast.application.services.forecast_service import ForecastService
from capex_engine.forecast.application.services.preset_catalog import PresetCatalog
from capex_engine.forecast.domain.figures import Quantiles
from capex_engine.forecast.domain.presets import PackInfo
from capex_engine.forecast.domain.settings import ForecastSettings
from tests.adapters.forecast.driver.support import request
from tests.adapters.forecast.driver.support import response as support_response
from tests.composition.test_preset_packs import make_pack
from tests.forecast_support import in_process

USD = Currency("USD")


def test_a_small_draft_forecasts_end_to_end() -> None:
    draft = PortfolioDraft(
        events=(
            EventDraft(
                id="roof",
                name="Roof",
                lifetime=Weibull(3.0, Duration.from_years(8)),
                cost=Dirac(Money(Decimal(10000), USD)),
                cost_as_of=date(2030, 1, 1),
            ),
        )
    )
    settings = ForecastSettings(
        start=date(2030, 1, 1), horizon=Duration.from_years(5), currency=USD
    )
    result = build_forecaster().forecast(draft, settings)
    assert result.per_period
    assert float(result.cumulative[-1].expected.amount) == pytest.approx(2364.01, abs=0.01)
    assert build_forecaster() is not build_forecaster()


def test_the_distribution_catalog_builds_and_fits_by_name_without_plugin_imports() -> None:
    catalog = build_distribution_catalog()
    parsed: Distribution[Duration] = catalog.build(
        "weibull", {"shape": 3.0, "scale": Duration.from_years(8)}
    )
    assert parsed.params()["shape"] == 3.0
    fit = catalog.fit(
        "weibull",
        Quantiles(Duration.from_years(4), Duration.from_years(6), Duration.from_years(9)),
    )
    assert fit is not None
    assert fit.misfit <= 0.05
    assert build_distribution_catalog() is not build_distribution_catalog()


def test_the_shipped_packs_load() -> None:
    assert len(build_preset_catalog().packs()) == len(registrations.PACKS.packages)


def test_a_temporary_pack_is_one_line_in_packs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pack = make_pack(tmp_path, monkeypatch, "temp_pack")
    monkeypatch.setattr(registrations, "PACKS", PresetPacks((pack,)))
    catalog = build_preset_catalog()
    assert catalog.packs() == (PackInfo("temp", "1"),)
    draft = catalog.event_from("temp.widget")
    assert draft.name == "Widget"
    assert isinstance(draft.lifetime, Weibull)


def test_the_forecast_hexagon_hands_back_the_three_adapters_and_the_three_ports() -> None:
    hexagon = build_forecast_hexagon()
    assert isinstance(hexagon.request_adapter, RequestAdapter)
    assert isinstance(hexagon.preset_adapter, PresetAdapter)
    assert isinstance(hexagon.distribution_adapter, DistributionAdapter)
    assert isinstance(hexagon.forecasting, ForecastService)
    assert isinstance(hexagon.presets, PresetCatalog)
    assert isinstance(hexagon.distributions, DistributionCatalog)
    assert hexagon.distribution_adapter.families() == (
        "dirac",
        "lognormal",
        "uniform-rate",
        "weibull",
    )
    assert len(hexagon.preset_adapter.packs()) == len(registrations.PACKS.packages)
    assert build_forecast_hexagon() is not build_forecast_hexagon()


def test_the_adapters_forecast_over_the_work_they_are_given() -> None:
    work = in_process()
    hexagon = build_forecast_hexagon(work=work)
    settings = ForecastSettings(
        start=date(2030, 1, 1), horizon=Duration.from_years(3), currency=USD
    )
    draft = PortfolioDraft(
        events=(
            EventDraft(
                id="roof",
                name="Roof",
                lifetime=Weibull(3.0, Duration.from_years(8)),
                cost=Dirac(Money(Decimal(10000), USD)),
                cost_as_of=date(2030, 1, 1),
            ),
        )
    )
    response = hexagon.request_adapter.forecast(request(draft, settings))
    assert response == support_response(hexagon.forecasting.forecast(draft, settings))
    assert work.batches, "the work given was the work used"


def test_workers_and_a_folder_belong_to_the_local_dispatcher_not_to_a_given_work() -> None:
    with pytest.raises(ValueError, match="belong to the local dispatcher"):
        build_forecaster(work=in_process(), workers=2)
    with pytest.raises(ValueError, match="belong to the local dispatcher"):
        build_forecaster(work=in_process(), folder="/tmp/x")
    with pytest.raises(ValueError, match="belong to the local dispatcher"):
        build_forecaster(work=in_process(), threads_per_worker=2)


def test_workers_get_one_thread_in_each_maths_library_unless_told_more(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OMP_NUM_THREADS", "8")  # the caller's own value is replaced
    monkeypatch.setenv("KEEP_ME", "yes")
    one = worker_environment(DEFAULT_THREADS_PER_WORKER)
    assert [one[v] for v in THREAD_VARIABLES] == ["1", "1", "1"]
    assert one["KEEP_ME"] == "yes"
    assert {worker_environment(3)[v] for v in THREAD_VARIABLES} == {"3"}
    with pytest.raises(ValueError, match="at least 1"):
        worker_environment(0)
    with pytest.raises(ValueError, match="at least 1"):
        build_forecaster(threads_per_worker=0)


def test_the_default_and_the_given_threads_reach_the_dispatcher_through_both_builders(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[dict[str, str] | None] = []

    class Recorder(WorkerProcessDispatcher):
        def __init__(
            self, python: str, worker: str, folder: str, workers: int, environment: dict[str, str]
        ) -> None:
            seen.append(environment)
            super().__init__(python, worker, folder, workers, environment)

    monkeypatch.setattr(factory, "WorkerProcessDispatcher", Recorder)
    build_forecaster()
    build_forecaster(threads_per_worker=3)
    build_forecast_hexagon()
    build_forecast_hexagon(threads_per_worker=3)
    limits = [{v: (e or {}).get(v) for v in THREAD_VARIABLES} for e in seen]
    one, three = dict.fromkeys(THREAD_VARIABLES, "1"), dict.fromkeys(THREAD_VARIABLES, "3")
    assert limits == [one, three, one, three]
