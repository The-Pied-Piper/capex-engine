"""The compute service through the driver port, with the folder store."""

from __future__ import annotations

import dataclasses
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from capex_engine.adapters.compute.driven.folder_stage_store import FolderStageStore
from capex_engine.base.distribution import Distribution
from capex_engine.base.values import Money, Rate
from capex_engine.composition import compute_factory
from capex_engine.composition.compute_registrations import kernels
from capex_engine.compute.application.ports.driven.stage_results import (
    StageResultStore,
    StoredStage,
)
from capex_engine.compute.application.ports.driver.stage_computing import StageComputing
from capex_engine.compute.application.services.compute_service import ComputeService
from capex_engine.compute.domain import pipeline
from capex_engine.compute.domain.kernel import KernelRegistry
from capex_engine.compute.domain.keys import item_key, stage1_key
from capex_engine.compute.domain.periods import timeline
from capex_engine.compute.domain.requests import (
    AssetRequest,
    DiscardRequest,
    ReportPeriod,
    Stage0Request,
    Stage1Part,
    Stage1Request,
    Stage2Request,
    View,
)
from capex_engine.compute.domain.results import AssetFactors, PeriodTable
from capex_engine.distributions.dirac.numerics import DiracKernel
from capex_engine.forecast.domain.enums import Renewal
from capex_engine.forecast.domain.events import CapexEvent
from capex_engine.forecast.domain.forecast import ReserveForecast
from capex_engine.forecast.domain.inflation import InflationModel
from capex_engine.forecast.domain.portfolio import Portfolio
from capex_engine.forecast.domain.settings import ForecastSettings
from tests.compute.domain import monte_carlo
from tests.compute.support import RUN, START, USD, asset, inflation, run_stages, settings, years
from tests.forecast_support import forecast


def kept_key(root: Path) -> str:
    """The stage 1 key of a result kept under `RUN`: the start of the name of any of its items."""
    return next((root / RUN).iterdir()).name[:64]


def folder_service(root: Path) -> ComputeService:
    return compute_factory.build_compute_service(FolderStageStore(root))


def test_the_service_meets_the_driver_port(tmp_path: Path) -> None:
    service: StageComputing = folder_service(tmp_path)
    assert service.size_grids is not None


def forecast_of(
    assets: tuple[AssetRequest, ...],
    rate: Distribution[Rate],
    points: int,
    kernels_: KernelRegistry,
) -> ReserveForecast:
    """The same portfolio through today's `forecast()` entry (stages with an in-memory store)."""
    events = tuple(
        CapexEvent(
            id=a.id,
            name=a.id,
            lifetime=a.lifetime,
            cost=a.cost,
            cost_as_of=a.cost_as_of,
            current_age=a.current_age,
            quantity=a.quantity,
            category=a.category,
            renewal=Renewal.LIKE_NEW,
            origin=None,
        )
        for a in assets
    )
    model = InflationModel(economy=rate, categories={})
    forecast_settings = ForecastSettings(
        start=START, horizon=years(10), currency=USD, inflation_points=points
    )
    return forecast(Portfolio(events, model), forecast_settings, kernels_)


def assert_same_tables(got: dict[View, list[PeriodTable]], want: ReserveForecast) -> None:
    for view, tables in ((View.CUMULATIVE, want.cumulative), (View.PER_PERIOD, want.per_period)):
        assert len(got[view]) == len(tables)
        for table, one in zip(got[view], tables, strict=True):
            assert table.table == one.table
            assert table.expected == one.expected
            assert dict(table.drivers) == dict(one.drivers)
            assert (table.start, table.end) == (one.start, one.end)


def test_the_stages_through_the_port_give_the_numbers_of_forecast(tmp_path: Path) -> None:
    """`forecast()` runs the same stages with an in-memory store; the folder store keeps the
    stage 1 results as files and gives exactly the same tables."""
    assets = (
        asset("a"),
        asset("b", shape=2.5, scale=7, cost=2500, quantity=4, category=None),
        asset("c", shape=3.5, scale=9, cost=400, quantity=2),
    )
    got = run_stages(folder_service(tmp_path), assets, inflation(), settings())
    want = forecast_of(assets, inflation().economy, 16, kernels())
    assert_same_tables(got, want)


def test_several_inflation_points_through_the_port_give_the_numbers_of_forecast(
    tmp_path: Path,
) -> None:
    """An uncertain rate: four inflation points, each priced by its own stage 1 request."""
    registry = monte_carlo.kernels()
    spread = monte_carlo.UniformRate(Rate("0.0"), Rate("0.06"))
    assets = (asset("a"), asset("b", shape=2.5, scale=7, cost=2500, quantity=3))
    service = ComputeService(registry, FolderStageStore(tmp_path))
    got = run_stages(
        service,
        assets,
        dataclasses.replace(inflation(), economy=spread),
        settings(inflation_points=4),
    )
    sized = service.size_grids(
        Stage0Request(
            RUN,
            settings(inflation_points=4),
            assets,
            dataclasses.replace(inflation(), economy=spread),
        )
    )
    assert sized.grids is not None and len(sized.grids.points) == 4
    assert sum(p.weight for p in sized.grids.points) == pytest.approx(1.0)
    assert_same_tables(got, forecast_of(assets, spread, 4, registry))


def test_bundles_give_the_same_forecast_up_to_rounding(tmp_path: Path) -> None:
    assets = (
        asset("a"),
        asset("b", shape=2.5, scale=7, cost=2500, quantity=3),
        asset("c", shape=3.5, scale=9, cost=400, quantity=2),
    )
    one = run_stages(folder_service(tmp_path / "one"), assets, inflation(), settings())
    three = run_stages(
        folder_service(tmp_path / "three"), assets, inflation(), settings(), bundle_size=1
    )
    for view in View:
        for a, b in zip(one[view], three[view], strict=True):
            assert float(b.expected.amount) == pytest.approx(float(a.expected.amount), rel=1e-9)
            assert dict(b.drivers) == dict(a.drivers)
            for (p, x), (q, y) in zip(a.table, b.table, strict=True):
                assert p == q
                assert float(y.amount) == pytest.approx(float(x.amount), rel=2e-3)


def test_stage_0_gives_plain_grids(tmp_path: Path) -> None:
    result = folder_service(tmp_path).size_grids(
        Stage0Request(RUN, settings(), (asset("a"), asset("b")), inflation())
    )
    assert result.error is None and result.grids is not None
    grids = result.grids
    assert grids.money.step > 0 and grids.money.size > 1
    assert len(grids.factors) == 2
    assert len(grids.points) == 1 and grids.points[0].weight == 1.0
    assert grids.replacements >= 2


def test_stage_1_keeps_its_result_and_returns_only_the_key(tmp_path: Path) -> None:
    service = folder_service(tmp_path)
    grids = service.size_grids(Stage0Request(RUN, settings(), (asset("a"),), inflation())).grids
    assert grids is not None
    request = Stage1Request(
        RUN, settings(), (asset("a"),), grids.factors, grids.money, grids.points[0]
    )
    result = service.price_assets(request)
    assert result.error is None and result.key is not None
    assert result == type(result)(key=result.key)  # nothing else comes back
    kept = sorted(p.name for p in (tmp_path / RUN).iterdir())
    ends = len(timeline(settings()).ends)
    assert kept == sorted(
        item_key(result.key, view, end) for view in View for end in range(ends)
    )  # one stored item for each view and period end, none whole
    assert service.price_assets(request).key == result.key  # the same request, the same key


def test_stage_2_loads_the_stage_1_results_it_names(tmp_path: Path) -> None:
    service = folder_service(tmp_path)
    got = run_stages(service, (asset("a"),), inflation(), settings())
    assert got[View.CUMULATIVE][-1].expected.amount > Decimal(0)
    # stage 2 on a key that was never kept is a failed result
    grids = service.size_grids(Stage0Request(RUN, settings(), (asset("a"),), inflation())).grids
    assert grids is not None
    missing = service.total_report_date(
        Stage2Request(
            RUN,
            settings(),
            grids.money,
            grids.replacements,
            0,
            View.CUMULATIVE,
            (Stage1Part("0" * 64, 0, 1.0, ("a",)),),
        )
    )
    assert missing.period is None and "nothing is kept" in str(missing.error)


def test_discard_removes_the_files_of_a_run_and_only_that_run(tmp_path: Path) -> None:
    service = folder_service(tmp_path)
    run_stages(service, (asset("a"),), inflation(), settings())
    grids = service.size_grids(Stage0Request("run-2", settings(), (asset("a"),), inflation()))
    assert grids.grids is not None
    other = service.price_assets(
        Stage1Request(
            "run-2",
            settings(),
            (asset("a"),),
            grids.grids.factors,
            grids.grids.money,
            grids.grids.points[0],
        )
    )
    assert other.key is not None
    assert (tmp_path / RUN).is_dir()
    assert service.discard_run(DiscardRequest(RUN)).error is None
    assert not (tmp_path / RUN).exists()
    left = [p.name for p in (tmp_path / "run-2").iterdir()]
    assert left and all(
        name.startswith(other.key + "-") for name in left
    )  # its items are still kept
    assert service.discard_run(DiscardRequest(RUN)).error is None  # nothing left: not an error


@pytest.mark.parametrize(
    ("assets", "message"),
    [
        ((), "no events"),
        ((asset("a"), asset("a")), "unique"),
    ],
)
def test_a_calculation_that_fails_comes_back_as_data(
    tmp_path: Path, assets: tuple[object, ...], message: str
) -> None:
    result = folder_service(tmp_path).size_grids(
        Stage0Request(RUN, settings(), assets, inflation())  # type: ignore[arg-type]
    )
    assert result.grids is None
    assert message in str(result.error)


def test_a_rate_of_minus_100_percent_is_a_failed_stage_0(tmp_path: Path) -> None:
    from capex_engine.base.families.dirac import Dirac
    from capex_engine.base.values import Rate

    result = folder_service(tmp_path).size_grids(
        Stage0Request(
            RUN,
            settings(),
            (asset("a"),),
            dataclasses.replace(inflation(), economy=Dirac(Rate(-1))),
        )
    )
    assert result.grids is None and result.error


def test_a_cost_in_another_currency_is_a_failed_stage_0(tmp_path: Path) -> None:
    from capex_engine.base.families.dirac import Dirac
    from capex_engine.base.values import Currency

    euro = dataclasses.replace(asset("a"), cost=Dirac(Money(Decimal(5), Currency("EUR"))))
    result = folder_service(tmp_path).size_grids(
        Stage0Request(RUN, settings(), (euro,), inflation())
    )
    assert result.grids is None and "EUR" in str(result.error)


def test_a_failed_stage_1_and_stage_2_come_back_as_data(tmp_path: Path) -> None:
    service = folder_service(tmp_path)
    grids = service.size_grids(Stage0Request(RUN, settings(), (asset("a"),), inflation())).grids
    assert grids is not None
    short = Stage1Request(
        RUN, settings(), (asset("a"),), (), grids.money, grids.points[0]
    )  # no factors for the asset
    failed = service.price_assets(short)
    assert failed.key is None and "factors" in str(failed.error)
    bad = AssetFactors(2.0, 1.0, 1.0)  # smallest above largest
    failed = service.price_assets(dataclasses.replace(short, factors=(bad,)))
    assert failed.key is None and failed.error
    run_stages(service, (asset("a"),), inflation(), settings())
    parts = (Stage1Part(kept_key(tmp_path), 0, 1.0, ("a",)),)
    late = service.total_report_date(
        Stage2Request(RUN, settings(), grids.money, grids.replacements, 99, View.CUMULATIVE, parts)
    )
    assert late.period is None and "does not exist" in str(late.error)
    unasked = service.total_report_date(
        Stage2Request(
            RUN,
            settings(views=frozenset({View.PER_PERIOD})),
            grids.money,
            grids.replacements,
            0,
            View.CUMULATIVE,
            parts,
        )
    )
    assert unasked.period is None and "views" in str(unasked.error)


def test_stage_2_for_a_period_without_a_grid_point_of_its_own(tmp_path: Path) -> None:
    """A month against a coarse step: the period spends nothing, and its cumulative spend is the
    earlier period's."""
    from capex_engine.compute.domain.requests import TimeStep

    coarse = dataclasses.replace(
        settings(horizon=2, report_period=ReportPeriod.MONTH), time_step=TimeStep.MONTH
    )
    got = run_stages(folder_service(tmp_path), (asset("a", scale=1),), inflation(), coarse)
    assert len(got[View.PER_PERIOD]) == len(got[View.CUMULATIVE]) > 1


def test_a_store_that_fails_comes_back_as_data() -> None:
    class Full:
        def save(self, run_id: str, key: str, stored: StoredStage) -> None:
            raise MemoryError("the store is full")

        def load(self, run_id: str, key: str) -> StoredStage:
            raise AssertionError

        def remove_run(self, run_id: str) -> None:
            raise ValueError("cannot remove")

    service = ComputeService(kernels(), Full())
    grids = service.size_grids(Stage0Request(RUN, settings(), (asset("a"),), inflation())).grids
    assert grids is not None
    result = service.price_assets(
        Stage1Request(RUN, settings(), (asset("a"),), grids.factors, grids.money, grids.points[0])
    )
    assert result.key is None and "full" in str(result.error)
    assert "cannot remove" in str(service.discard_run(DiscardRequest(RUN)).error)


def test_the_compute_hexagon_reads_no_kernel_it_was_not_given() -> None:
    from capex_engine.compute.domain.kernel import KernelRegistry

    service = ComputeService(KernelRegistry(), FolderStageStore(Path("/nonexistent")))
    result = service.size_grids(Stage0Request(RUN, settings(), (asset("a"),), inflation()))
    assert result.grids is None and "no kernel" in str(result.error)
    assert DiracKernel is not None and years(1) is not None


def test_a_store_error_comes_back_as_data(tmp_path: Path) -> None:
    (tmp_path / "root").write_text("a file where the folder should be")
    service = folder_service(tmp_path / "root")
    grids = service.size_grids(Stage0Request(RUN, settings(), (asset("a"),), inflation())).grids
    assert grids is not None
    result = service.price_assets(
        Stage1Request(RUN, settings(), (asset("a"),), grids.factors, grids.money, grids.points[0])
    )
    assert result.key is None and "cannot keep" in str(result.error)


def test_a_stage_1_request_that_cannot_be_priced_comes_back_as_data(tmp_path: Path) -> None:
    service = folder_service(tmp_path)
    grids = service.size_grids(Stage0Request(RUN, settings(), (asset("a"),), inflation())).grids
    assert grids is not None
    empty = service.price_assets(
        Stage1Request(RUN, settings(), (), (), grids.money, grids.points[0])
    )
    assert "at least one asset" in str(empty.error)
    roofed = service.price_assets(
        Stage1Request(
            RUN,
            settings(),
            (asset("a", category="roof"),),
            grids.factors,
            grids.money,
            grids.points[0],
        )
    )
    assert "category" in str(roofed.error)


def test_stage_2_refuses_parts_that_do_not_fit_together(tmp_path: Path) -> None:
    service = folder_service(tmp_path)
    run_stages(service, (asset("a"),), inflation(), settings())
    key = kept_key(tmp_path)
    grids = service.size_grids(Stage0Request(RUN, settings(), (asset("a"),), inflation())).grids
    assert grids is not None

    def total(*parts: Stage1Part) -> str:
        result = service.total_report_date(
            Stage2Request(
                RUN, settings(), grids.money, grids.replacements, 0, View.CUMULATIVE, parts
            )
        )
        return str(result.error)

    assert "add up to 1" in total(Stage1Part(key, 0, 0.5, ("a",)))
    assert "same assets" in total(Stage1Part(key, 0, 0.5, ("a",)), Stage1Part(key, 1, 0.5, ("b",)))
    assert "twice" in total(Stage1Part(key, 0, 0.5, ("a",)), Stage1Part(key, 1, 0.5, ("a",)))
    assert "non-negative" in total(Stage1Part(key, 0, -1.0, ("a",)))


def test_stage_2_with_a_money_step_too_big_for_a_float_comes_back_as_data(tmp_path: Path) -> None:
    """A money step of 1e306 overflows the amounts of the table: an error result, not a crash."""
    service = folder_service(tmp_path)
    run_stages(service, (asset("a"),), inflation(), settings())
    key = kept_key(tmp_path)
    grids = service.size_grids(Stage0Request(RUN, settings(), (asset("a"),), inflation())).grids
    assert grids is not None
    huge = dataclasses.replace(grids.money, step=1e306)
    result = service.total_report_date(
        Stage2Request(
            RUN,
            settings(),
            huge,
            grids.replacements,
            0,
            View.CUMULATIVE,
            (Stage1Part(key, 0, 1.0, ("a",)),),
        )
    )
    assert result.period is None
    assert "out of range" in str(result.error)


def test_stage_2_refuses_a_stage_1_result_without_the_view(tmp_path: Path) -> None:
    service = folder_service(tmp_path)
    only = settings(views=frozenset({View.CUMULATIVE}))
    run_stages(service, (asset("a"),), inflation(), only)
    key = kept_key(tmp_path)
    grids = service.size_grids(Stage0Request(RUN, only, (asset("a"),), inflation())).grids
    assert grids is not None
    both = settings(views=frozenset({View.CUMULATIVE, View.PER_PERIOD}))
    result = service.total_report_date(
        Stage2Request(
            RUN,
            both,
            grids.money,
            grids.replacements,
            0,
            View.PER_PERIOD,
            (Stage1Part(key, 0, 1.0, ("a",)),),
        )
    )
    # the item of the view was never kept, so there is nothing to load
    assert result.period is None and "nothing is kept" in str(result.error)


def test_settings_check_themselves() -> None:
    good = settings()
    changes: list[dict[str, Any]] = [
        {"tail_tolerance": 2.0},
        {"horizon": years(0)},
        {"views": frozenset()},
        {"inflation_points": 0},
        {"tail_trim": -1.0},
        {"tail_trim": 0.5},
        {"dated_money_points": 1},
        {"dated_money_points": 10**400},
        {"dated_money_points": (1 << 22) + 1},
        {"dated_bin_days": 0.0},
        {"dated_bin_days": 0.5},
        {"dated_bin_days": float("inf")},
        {"dated_bin_days": float("nan")},
        {"money_step": Money(Decimal(-1), USD)},
    ]
    for change in changes:
        with pytest.raises(ValueError):
            dataclasses.replace(good, **change)


class CountingStore:
    """A store that passes everything to `inner` and notes each key it is asked to load."""

    def __init__(self, inner: StageResultStore) -> None:
        self._inner = inner
        self.loaded: list[str] = []

    def save(self, run_id: str, key: str, stored: StoredStage) -> None:
        self._inner.save(run_id, key, stored)

    def load(self, run_id: str, key: str) -> StoredStage:
        self.loaded.append(key)
        return self._inner.load(run_id, key)

    def remove_run(self, run_id: str) -> None:
        self._inner.remove_run(run_id)


def stage_1_requests(
    service: ComputeService, assets: tuple[AssetRequest, ...], points: int = 1
) -> tuple[list[Stage1Request], Any]:
    grids = service.size_grids(
        Stage0Request(RUN, settings(inflation_points=points), assets, inflation())
    ).grids
    assert grids is not None
    return [
        Stage1Request(
            RUN, settings(inflation_points=points), assets, grids.factors, grids.money, point
        )
        for point in grids.points
    ], grids


def test_stage_2_loads_only_the_item_of_its_view_and_period(tmp_path: Path) -> None:
    store = CountingStore(FolderStageStore(tmp_path))
    service = ComputeService(kernels(), store)
    assets = (asset("a"), asset("b", shape=2.5, scale=7, cost=2500))
    requests, grids = stage_1_requests(service, assets)
    keys = [service.price_assets(r).key for r in requests]
    assert keys == [stage1_key(r) for r in requests]
    line = timeline(settings())
    for view in View:
        for period in (0, 3, len(line.periods) - 1):
            store.loaded.clear()
            parts = tuple(Stage1Part(k, i, 1.0, ("a", "b")) for i, k in enumerate(keys) if k)
            got = service.total_report_date(
                Stage2Request(RUN, settings(), grids.money, grids.replacements, period, view, parts)
            )
            assert got.error is None
            assert store.loaded == [item_key(k, view, line.owner[period]) for k in keys if k]


def test_a_period_without_an_end_of_its_own_loads_nothing(tmp_path: Path) -> None:
    from capex_engine.compute.domain.requests import TimeStep

    coarse = dataclasses.replace(
        settings(horizon=5, report_period=ReportPeriod.MONTH), time_step=TimeStep.WEEK
    )
    store = CountingStore(FolderStageStore(tmp_path))
    service = ComputeService(kernels(), store)
    grids = service.size_grids(Stage0Request(RUN, coarse, (asset("a"),), inflation())).grids
    assert grids is not None
    line = timeline(coarse)
    bare = [j for j, owned in enumerate(line.owned) if not owned]
    assert bare, "the case must have a period with no end of its own"
    request = Stage1Request(RUN, coarse, (asset("a"),), grids.factors, grids.money, grids.points[0])
    key = service.price_assets(request).key
    assert key is not None
    store.loaded.clear()
    got = service.total_report_date(
        Stage2Request(
            RUN,
            coarse,
            grids.money,
            grids.replacements,
            bare[0],
            View.PER_PERIOD,
            (Stage1Part(key, 0, 1.0, ("a",)),),
        )
    )
    assert got.error is None and store.loaded == []


def test_split_items_give_the_tables_of_the_whole_result(tmp_path: Path) -> None:
    """Stage 2 over the stored items returns exactly the tables that the domain gives for the
    whole stage 1 output held in memory, for every period and view and for two points."""
    service = ComputeService(monte_carlo.kernels(), CountingStore(FolderStageStore(tmp_path)))
    spread = monte_carlo.UniformRate(Rate("0.0"), Rate("0.06"))
    assets = (asset("a"), asset("b", shape=2.5, scale=7, cost=2500, quantity=3))
    changed = dataclasses.replace(inflation(), economy=spread)
    sized = service.size_grids(Stage0Request(RUN, settings(inflation_points=2), assets, changed))
    assert sized.grids is not None
    grids = sized.grids
    requests = [
        Stage1Request(RUN, settings(inflation_points=2), assets, grids.factors, grids.money, p)
        for p in grids.points
    ]
    whole = {stage1_key(r): pipeline.price_assets(r, monte_carlo.kernels()) for r in requests}
    parts = tuple(
        Stage1Part(stage1_key(r), i, grids.points[i].weight, ("a", "b"))
        for i, r in enumerate(requests)
    )
    for r in requests:
        assert service.price_assets(r).key == stage1_key(r)
    for view in View:
        for period in range(grids.periods):
            request = Stage2Request(
                RUN,
                settings(inflation_points=2),
                grids.money,
                grids.replacements,
                period,
                view,
                parts,
            )
            got = service.total_report_date(request)
            assert got.error is None
            assert got.period == pipeline.total_report_date(request, whole)
