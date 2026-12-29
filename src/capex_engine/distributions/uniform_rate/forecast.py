"""The forecast half of the uniform-rate plugin: a rate has no published quantiles to fit."""

from __future__ import annotations

from dataclasses import dataclass

from capex_engine.base.distribution import Distribution
from capex_engine.base.families.uniform_rate import FAMILY
from capex_engine.base.values import Rate
from capex_engine.forecast.domain.figures import Fit, Quantiles


@dataclass(frozen=True, slots=True)
class UniformRateFamily:
    """The uniform-rate family: builds a `UniformRate` from its parameters. It cannot be fitted."""

    @property
    def name(self) -> str:
        return FAMILY

    def fit_quantiles(self, q: Quantiles[Rate]) -> Fit[Distribution[Rate]] | None:
        """A rate is not fitted to lifetime quantiles, so there is never a fit."""
        return None
