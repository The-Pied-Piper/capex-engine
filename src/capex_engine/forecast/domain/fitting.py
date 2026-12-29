"""The protocol of the forecast half of a family, which fits. Pure Python.

The `Distribution` protocol and `Param` live in the shared base (`capex_engine.base`), and the
figures a fit starts from and returns (`Quantiles`, `Fit`) in `figures`. The domain names no
family: Dirac, Weibull, lognormal and uniform rate are plugins whose forecast halves satisfy
`DistributionFamily`, are listed by `composition.forecast_registrations` and are reached by name
through `DistributionCatalog.fit`. Building a distribution from a family name is
`capex_engine.base.lookup`.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from capex_engine.base.distribution import Distribution
from capex_engine.forecast.domain.figures import Fit, Quantiles


@runtime_checkable
class DistributionFamily[T](Protocol):
    """The forecast half of a kind of distribution over values of type `T`: it may fit one."""

    @property
    def name(self) -> str:
        """The family name distributions of this family report as `family`."""
        ...

    def fit_quantiles(self, q: Quantiles[T]) -> Fit[Distribution[T]] | None:
        """Fit a distribution to `q`, or `None` when the family can't be fitted (e.g. Dirac)."""
        ...
