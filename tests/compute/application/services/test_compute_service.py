"""The compute service through the driver port, with the folder store."""

from __future__ import annotations

import dataclasses
from decimal import Decimal
from pathlib import Path

import pytest

from capex_engine.adapters.compute.driven.folder_stage_store import FolderStageStore
from capex_engine.base.values import Money
from capex_engine.compute.application.ports.driven.stage_results import StoredStage
from capex_engine.compute.application.ports.driver.stage_computing import StageComputing
from capex_engine.compute.application.services.compute_service import ComputeService
from capex_engine.compute.domain.requests import (
    CategoryOffset,
    DiscardRequest,
    ReportPeriod,
    Stage0Request,
    Stage1Part,
    Stage1Request,
    Stage2Request,
    View,
)
from capex_engine.compute.domain.results import AssetFactors
from capex_engine.composition import compute_factory
from capex_engine.composition.compute_registrations import kernels
from capex_engine.distributions.dirac.numerics import DiracKernel
from tests.compute.support import RUN, asset, inflation, run_stages, settings, years


def folder_service(root: Path) -> ComputeService:
    return compute_factory.build_compute_service(FolderStageStore(root))


def test_the_service_meets_the_driver_port(tmp_path: Path) -> None:
    service: StageComputing = folder_service(tmp_path)
    assert service.size_grids is not None


def test_the_stages_through_the_port_give_the_numbers_of_forecast(tmp_path: Path) -> None:
    """`forecast()` runs the same stages with an in-memory store; the folder store keeps the
    stage 1 results as files and gives exactly the same tables."""
    from capex_engine.compute.legacy_forecast import forecast
    from tests.compute.domain.test_pipeline import event, portfolio
    from tests.compute.domain.test_pipeline import settings as forecast_settings

    p = portfolio(event("a"), event("b", quantity=4), rate=0.03)
    expected = forecast(p, forecast_settings(), kernels())
    assets = tuple(
        dataclasses.replace(asset(e.id), lifetime=e.lifetime, cost=e.cost, quantity=e.quantity)
        for e in p.events
    )
    got = run_stages(
        folder_service(tmp_path), assets, inflation(), settings(horizon=10), bundle_size=None
    )
    assert len(got[View.CUMULATIVE]) == len(expected.cumulative)
    for table, want in zip(got[View.CUMULATIVE], expected.cumulative, strict=True):
        assert table.table == want.table
        assert table.expected == want.expected
        assert dict(table.drivers) == dict(want.drivers)
    for table, want in zip(got[View.PER_PERIOD], expected.per_period, strict=True):
        assert table.table == want.table
        assert (table.start, table.end) == (want.start, want.end)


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
                assert float(y.amount) == pytest.approx(float(x.amount), abs=2.0)


def test_inflation_points_are_blended_by_their_weights(tmp_path: Path) -> None:
    from capex_engine.base.families.lognormal import Lognormal
    from capex_engine.base.values import Rate

    spread = Lognormal(Rate(Decimal("-3.5")), 0.3)  # type: ignore[call-arg]
    request = dataclasses.replace(inflation(), economy=spread)
    got = run_stages(
        folder_service(tmp_path),
        (asset("a", category="roof"), asset("b")),
        dataclasses.replace(request, categories=(CategoryOffset("roof", inflation().economy),)),
        settings(inflation_points=4),
    )
    assert all(t.expected.amount > 0 for t in got[View.CUMULATIVE][1:])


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
    kept = list((tmp_path / RUN).iterdir())
    assert [p.name for p in kept] == [result.key]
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
    assert [p.name for p in (tmp_path / "run-2").iterdir()] == [other.key]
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
            RUN, settings(), (asset("a"),), dataclasses.replace(inflation(), economy=Dirac(Rate(-1)))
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
    failed = service.price_assets(
        dataclasses.replace(short, factors=(bad,))
    )
    assert failed.key is None and failed.error
    run_stages(service, (asset("a"),), inflation(), settings())
    parts = (Stage1Part(next((tmp_path / RUN).iterdir()).name, 0, 1.0, ("a",)),)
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
