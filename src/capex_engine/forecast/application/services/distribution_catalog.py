"""DistributionCatalog: describes the distribution families, builds, writes out and fits them."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Never, cast

from capex_engine.base.distribution import Distribution, Param, ValueSpec
from capex_engine.base.lookup import build_distribution, family_names, family_values
from capex_engine.forecast.application.ports.driver.distributions import (
    Distributions,
    WrittenDistribution,
)
from capex_engine.forecast.domain.figures import Fit, Quantiles
from capex_engine.forecast.domain.fitting import DistributionFamily


class DistributionCatalog(Distributions):
    """Implements the driver port for describing distributions.

    Families are listed, their values described and distributions built through the shared
    base's lookup; fitting goes by family name to the forecast halves it is given.
    """

    def __init__(self, fitters: Iterable[DistributionFamily[Never]]) -> None:
        """Raises `ValueError` if two forecast halves have the same family name."""
        self._fitters: dict[str, DistributionFamily[Never]] = {}
        for fitter in fitters:
            if fitter.name in self._fitters:
                raise ValueError(f"family {fitter.name!r} has more than one forecast half")
            self._fitters[fitter.name] = fitter

    def families(self) -> tuple[str, ...]:
        return family_names()

    def values_of(self, family: str) -> tuple[ValueSpec, ...]:
        return family_values(family)

    def build[T](self, family: str, values: Mapping[str, Param]) -> Distribution[T]:
        return build_distribution(family, values)

    def write_out(self, distribution: Distribution[Never]) -> WrittenDistribution:
        return WrittenDistribution(distribution.family, dict(distribution.params()))

    def fit[T](self, family: str, figures: Quantiles[T]) -> Fit[Distribution[T]] | None:
        if family not in self._fitters:
            known = ", ".join(family_names())
            raise ValueError(f"unknown family {family!r}; known: {known}")
        fitter = cast("DistributionFamily[T]", self._fitters[family])
        try:
            return fitter.fit_quantiles(figures)
        except (AttributeError, TypeError) as error:
            raise ValueError(f"cannot fit {family!r} to these figures: {error}") from error
