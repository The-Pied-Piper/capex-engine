"""The `Kernel` protocol and the `KernelRegistry` that maps a family name to its kernel."""

from __future__ import annotations

from typing import Never, Protocol, cast

from capex_engine.base.distribution import Distribution
from capex_engine.compute.domain.grid import Grid
from capex_engine.compute.domain.pmf import Pmf


class Kernel[T](Protocol):
    """Turns a distribution of one family into probabilities on a grid.

    One method serves every grid: lifetimes on the time grid, costs on the money grid and
    shared rates on the fine grid that is cut to quadrature points. Each distribution plugin
    has one.
    """

    def discretise(self, dist: Distribution[T], grid: Grid) -> Pmf:
        """The probability that `dist` falls in each grid cell."""
        ...


class KernelRegistry:
    """Maps a family name to its `Kernel`.

    There is no module-level instance: `registrations` builds a new one each time.
    """

    def __init__(self) -> None:
        self._kernels: dict[str, Kernel[Never]] = {}

    def register[T](self, family: str, kernel: Kernel[T]) -> None:
        """Add `kernel` for `family`. Raises `ValueError` if that family already has one."""
        if family in self._kernels:
            raise ValueError(f"kernel for family {family!r} is already registered")
        self._kernels[family] = cast("Kernel[Never]", kernel)

    def get[T](self, family: str) -> Kernel[T]:
        """The kernel for `family`, for the value type `T` the caller expects.

        The registry holds kernels for different value types, so it can't check `T`: the
        caller states it, e.g. `kernel: Kernel[Duration] = registry.get("weibull")`.
        Raises `ValueError` naming the known families if there is none.
        """
        try:
            return cast("Kernel[T]", self._kernels[family])
        except KeyError:
            known = ", ".join(sorted(self._kernels)) or "none"
            raise ValueError(f"no kernel for family {family!r}; registered: {known}") from None

    def __contains__(self, family: object) -> bool:
        return family in self._kernels

    def __len__(self) -> int:
        return len(self._kernels)
