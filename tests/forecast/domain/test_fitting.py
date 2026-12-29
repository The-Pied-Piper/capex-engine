from collections.abc import Mapping
from dataclasses import dataclass

from capex_engine.base.distribution import Distribution, Param
from capex_engine.base.values import Duration
from capex_engine.forecast.domain.figures import Fit, Quantiles
from capex_engine.forecast.domain.fitting import DistributionFamily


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

    def fit_quantiles(self, q: Quantiles[object]) -> Fit[_Step] | None:
        return None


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
