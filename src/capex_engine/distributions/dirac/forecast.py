"""The forecast half of the Dirac plugin: a single value has nothing to fit. Pure Python."""

from __future__ import annotations

from dataclasses import dataclass

from capex_engine.base.distribution import Distribution
from capex_engine.base.families.dirac import FAMILY, DiracValue
from capex_engine.forecast.domain.figures import Fit, Quantiles


@dataclass(frozen=True, slots=True)
class DiracFamily:
    """The Dirac family: builds a `Dirac` from its parameters. It cannot be fitted."""

    @property
    def name(self) -> str:
        return FAMILY

    def fit_quantiles(self, q: Quantiles[DiracValue]) -> Fit[Distribution[DiracValue]] | None:
        """A single value has no spread to fit, so there is never a fit."""
        return None
