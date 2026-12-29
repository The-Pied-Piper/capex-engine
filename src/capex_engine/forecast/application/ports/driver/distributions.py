"""The driver port for describing distributions: what a caller can do with them.

List the families and the values each needs, build a distribution from named values, write one
out, and fit one to figures. The port names the general `Distribution`, never a family.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Never, Protocol

from capex_engine.base.distribution import Distribution, Param, ValueSpec
from capex_engine.forecast.domain.figures import Fit, Quantiles


@dataclass(frozen=True, slots=True)
class WrittenDistribution:
    """A distribution written out: its family name and its named values."""

    family: str
    values: Mapping[str, Param]

    def __post_init__(self) -> None:
        # A read-only copy, so changing the caller's dict afterwards can't change this value.
        object.__setattr__(self, "values", MappingProxyType(dict(self.values)))


class Distributions(Protocol):
    """Describes the distribution families."""

    def families(self) -> tuple[str, ...]:
        """The name of every family, sorted."""
        ...

    def values_of(self, family: str) -> tuple[ValueSpec, ...]:
        """The named values `family` takes, with their kinds and whether each is required.

        Raises `ValueError` if there is no such family.
        """
        ...

    def build[T](self, family: str, values: Mapping[str, Param]) -> Distribution[T]:
        """Build a distribution of `family` from its named values.

        Raises `ValueError` or `TypeError` if there is no such family or it rejects the values.
        """
        ...

    def write_out(self, distribution: Distribution[Never]) -> WrittenDistribution:
        """The family name and the named values of `distribution`."""
        ...

    def fit[T](self, family: str, figures: Quantiles[T]) -> Fit[Distribution[T]] | None:
        """Fit a distribution of `family` to the figures, or `None` if the family can't be fitted.

        Raises `ValueError` if there is no such family or the figures can't be fitted.
        """
        ...
