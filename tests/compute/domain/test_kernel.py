from collections.abc import Mapping
from dataclasses import dataclass

import pytest

from capex_engine.base.distribution import Distribution, Param
from capex_engine.base.values import Duration
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.kernel import Kernel, KernelRegistry
from capex_engine.compute.domain.pmf import Pmf

GRID = Grid(Unit.TIME, step=1.0, size=3)


@dataclass(frozen=True)
class _Fixed:
    family: str = "fixed"

    def cdf(self, x: Duration) -> float:
        return 1.0

    def params(self) -> Mapping[str, Param]:
        return {}


class _AllAtZero:
    def discretise(self, dist: Distribution[Duration], grid: Grid) -> Pmf:
        return Pmf(grid, [1.0] + [0.0] * (grid.size - 1))


def _registry() -> KernelRegistry:
    registry = KernelRegistry()
    registry.register("fixed", _AllAtZero())
    return registry


def test_registered_kernel_discretises() -> None:
    registry = KernelRegistry()
    registry.register("fixed", _AllAtZero())
    kernel: Kernel[Duration] = registry.get("fixed")
    assert kernel.discretise(_Fixed(), GRID).probabilities.tolist() == [1.0, 0.0, 0.0]


def test_contains_and_len() -> None:
    registry = _registry()
    assert "fixed" in registry
    assert "other" not in registry
    assert len(registry) == 1


def test_duplicate_family_raises() -> None:
    registry = _registry()
    with pytest.raises(ValueError, match="already registered"):
        registry.register("fixed", _AllAtZero())


def test_unknown_family_raises_and_lists_known() -> None:
    registry = _registry()
    with pytest.raises(ValueError, match="'weibull'.*fixed"):
        registry.get("weibull")


def test_unknown_family_in_empty_registry() -> None:
    with pytest.raises(ValueError, match="registered: none"):
        KernelRegistry().get("weibull")
