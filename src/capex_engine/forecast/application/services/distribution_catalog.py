"""DistributionCatalog: describes the distribution families, builds, writes out and fits them."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Never

from capex_engine.base.distribution import Distribution, Param, ValueSpec
from capex_engine.base.lookup import build_distribution, family_names, family_values
from capex_engine.forecast.application.ports.driver.distributions import (
    Distributions,
    WrittenDistribution,
)
from capex_engine.forecast.domain.figures import Fit, Quantiles
from capex_engine.forecast.domain.fitting import DistributionFamily, FamilyRegistry


class DistributionCatalog(Distributions):
    """Implements the driver port for describing distributions.

    Families are listed, their values described and distributions built through the shared
    base's lookup; fitting goes to the `FamilyRegistry` it is given.
    """

    def __init__(self, families: FamilyRegistry) -> None:
        self._families = families

    def families(self) -> tuple[str, ...]:
        return family_names()

    def values_of(self, family: str) -> tuple[ValueSpec, ...]:
        return family_values(family)

    def build[T](self, family: str, values: Mapping[str, Param]) -> Distribution[T]:
        return build_distribution(family, values)

    def write_out(self, distribution: Distribution[Never]) -> WrittenDistribution:
        return WrittenDistribution(distribution.family, dict(distribution.params()))

    def fit[T](self, family: str, figures: Quantiles[T]) -> Fit[Distribution[T]] | None:
        fitter: DistributionFamily[T] = self._families.get(family)
        try:
            return fitter.fit_quantiles(figures)
        except (AttributeError, TypeError) as error:
            raise ValueError(f"cannot fit {family!r} to these figures: {error}") from error
