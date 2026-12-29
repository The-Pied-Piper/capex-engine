"""The forecast half of the Dirac plugin: a single value has nothing to fit. Pure Python."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from capex_engine.base.distribution import Distribution, Param
from capex_engine.base.families.dirac import FAMILY, Dirac, DiracValue
from capex_engine.forecast.domain.figures import Fit, Quantiles


@dataclass(frozen=True, slots=True)
class DiracFamily:
    """The Dirac family: builds a `Dirac` from its parameters. It cannot be fitted."""

    @property
    def name(self) -> str:
        return FAMILY

    def from_params(self, params: Mapping[str, Param]) -> Distribution[DiracValue]:
        """Build a Dirac from its named values. See `Dirac.from_params`."""
        return Dirac.from_params(params)

    def fit_quantiles(self, q: Quantiles[DiracValue]) -> Fit[Distribution[DiracValue]] | None:
        """A single value has no spread to fit, so there is never a fit."""
        return None
