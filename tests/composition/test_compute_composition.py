"""The compute side's registrations and factory."""

from __future__ import annotations

from capex_engine.base.lookup import family_names
from capex_engine.composition import compute_factory, compute_registrations
from capex_engine.compute.application.ports.driver.stage_computing import StageComputing
from capex_engine.compute.domain.requests import Stage0Request
from capex_engine.distributions.dirac.numerics import DiracKernel
from capex_engine.distributions.lognormal.numerics import LognormalKernel
from capex_engine.distributions.uniform_rate.numerics import UniformRateKernel
from capex_engine.distributions.weibull.numerics import WeibullKernel
from tests.compute.support import RUN, asset, inflation, settings


class Nothing:
    """A store that keeps nothing: stage 0 does not use it."""

    def save(self, run_id: str, key: str, stored: object) -> None: ...

    def load(self, run_id: str, key: str) -> object:
        raise AssertionError

    def remove_run(self, run_id: str) -> None: ...


def test_every_family_of_the_lookup_has_its_kernel() -> None:
    registry = compute_registrations.kernels()
    assert len(registry) == len(family_names())
    for name in family_names():
        assert name in registry
    assert isinstance(registry.get("dirac"), DiracKernel)
    assert isinstance(registry.get("lognormal"), LognormalKernel)
    assert isinstance(registry.get("uniform-rate"), UniformRateKernel)
    assert isinstance(registry.get("weibull"), WeibullKernel)


def test_each_call_builds_a_new_registry() -> None:
    assert compute_registrations.kernels() is not compute_registrations.kernels()


def test_the_factory_builds_a_service_that_runs_a_stage() -> None:
    service: StageComputing = compute_factory.build_compute_service(Nothing())  # type: ignore[arg-type]
    result = service.size_grids(Stage0Request(RUN, settings(), (asset("a"),), inflation()))
    assert result.error is None and result.grids is not None
