from collections.abc import Mapping
from dataclasses import dataclass

import pytest

from capex_engine.base.distribution import Distribution, Param
from capex_engine.base.values import Duration
from capex_engine.forecast.domain.figures import Fit, Quantiles
from capex_engine.forecast.domain.fitting import DistributionFamily, FamilyRegistry


@dataclass(frozen=True)
class _Step:
    value: float
    family: str = "step"

    def cdf(self, x: float) -> float:
        return 1.0 if x >= self.value else 0.0

    def params(self) -> Mapping[str, Param]:
        return {"value": self.value}


@dataclass(frozen=True)
class _StepFamily:
    name: str = "step"

    def from_params(self, params: Mapping[str, Param]) -> _Step:
        value = params["value"]
        assert isinstance(value, float)
        return _Step(value)

    def fit_quantiles(self, q: Quantiles[object]) -> Fit[_Step] | None:
        return None


def test_a_family_builds_a_distribution_that_round_trips_its_params() -> None:
    dist = _StepFamily().from_params({"value": 3.0})
    assert dist.cdf(2.0) == 0.0
    assert dist.cdf(3.0) == 1.0
    assert _StepFamily().from_params(dist.params()) == dist


def test_protocols_are_runtime_checkable() -> None:
    assert isinstance(_Step(1.0), Distribution)
    assert isinstance(_StepFamily(), DistributionFamily)
    assert not isinstance(object(), Distribution)
    assert not isinstance(object(), DistributionFamily)


def test_fit_quantiles_may_return_none() -> None:
    assert _StepFamily().fit_quantiles(Quantiles(1.0, 2.0, 3.0)) is None


def test_quantiles_and_fit_hold_their_values() -> None:
    q = Quantiles(Duration.from_years(5), Duration.from_years(7), Duration.from_years(10))
    assert (q.p10, q.p50, q.p90) == (
        Duration.from_years(5),
        Duration.from_years(7),
        Duration.from_years(10),
    )
    fit = Fit(_Step(1.0), 0.25)
    assert fit.distribution == _Step(1.0)
    assert fit.misfit == 0.25


def test_registry_returns_a_registered_family() -> None:
    family = _StepFamily()
    registry = FamilyRegistry([family])
    assert registry.get("step") is family
    assert "step" in registry
    assert list(registry) == ["step"]
    assert len(registry) == 1


def test_registry_rejects_an_unknown_name_and_lists_the_known_ones() -> None:
    registry = FamilyRegistry([_StepFamily()])
    with pytest.raises(ValueError, match=r"unknown family 'weibull'; registered: step"):
        registry.get("weibull")


def test_registry_rejects_a_duplicate_name() -> None:
    registry = FamilyRegistry([_StepFamily()])
    with pytest.raises(ValueError, match="family 'step' is already registered"):
        registry.register(_StepFamily())


def test_each_registry_is_new_and_empty() -> None:
    first = FamilyRegistry()
    first.register(_StepFamily())
    assert len(FamilyRegistry()) == 0


def test_a_family_from_the_registry_is_usable_through_the_protocol() -> None:
    registry = FamilyRegistry([_StepFamily()])
    family: DistributionFamily[float] = registry.get("step")
    dist = family.from_params({"value": 3.0})
    assert dist.cdf(4.0) == 1.0
    assert family.fit_quantiles(Quantiles(1.0, 2.0, 3.0)) is None
