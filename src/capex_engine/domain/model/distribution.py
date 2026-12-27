"""Quantile fit types, the family protocol and the registry of families that fit. Pure Python.

The `Distribution` protocol and `Param` live in the shared base (`capex_engine.base`) and are
re-exported here. The domain names no family: Dirac, Weibull and lognormal are plugins whose
forecast halves satisfy `DistributionFamily` and are put into a `FamilyRegistry` by
`registrations`. Building a distribution from a family name does not need the registry: that is
`capex_engine.base.lookup`.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Never, Protocol, cast, runtime_checkable

from capex_engine.base.distribution import Distribution, Param


@dataclass(frozen=True, slots=True)
class Quantiles[T]:
    """Plain-language low, typical and high figures: the 10th, 50th and 90th percentiles."""

    p10: T
    p50: T
    p90: T


@dataclass(frozen=True, slots=True)
class Fit[D]:
    """What a fitter returns: the fitted distribution and how far it is from the quantiles."""

    distribution: D
    misfit: float


@runtime_checkable
class DistributionFamily[T](Protocol):
    """A kind of distribution over values of type `T`: builds one, and may fit one."""

    @property
    def name(self) -> str:
        """The family name distributions of this family report as `family`."""
        ...

    def from_params(self, params: Mapping[str, Param]) -> Distribution[T]:
        """Build a distribution from parsed parameters."""
        ...

    def fit_quantiles(self, q: Quantiles[T]) -> Fit[Distribution[T]] | None:
        """Fit a distribution to `q`, or `None` when the family can't be fitted (e.g. Dirac)."""
        ...


class FamilyRegistry:
    """Maps a family name to its `DistributionFamily`.

    There is no module-level instance: `registrations` builds a new one each time.
    """

    def __init__(self, families: Iterable[DistributionFamily[Never]] = ()) -> None:
        self._families: dict[str, DistributionFamily[Never]] = {}
        for family in families:
            self.register(family)

    def register[T](self, family: DistributionFamily[T]) -> None:
        """Add `family` under its name. Raises `ValueError` if that name is already taken."""
        if family.name in self._families:
            raise ValueError(f"family {family.name!r} is already registered")
        self._families[family.name] = family

    def get[T](self, name: str) -> DistributionFamily[T]:
        """The family called `name`, for the value type `T` the caller expects.

        The registry holds families of different value types, so it can't check `T`: the
        caller states it, e.g. `family: DistributionFamily[Duration] = registry.get("weibull")`.
        Raises `ValueError` naming the known families if there is none.
        """
        try:
            return cast("DistributionFamily[T]", self._families[name])
        except KeyError:
            known = ", ".join(sorted(self._families)) or "none"
            raise ValueError(f"unknown family {name!r}; registered: {known}") from None

    def __contains__(self, name: object) -> bool:
        return name in self._families

    def __iter__(self) -> Iterator[str]:
        return iter(self._families)

    def __len__(self) -> int:
        return len(self._families)
