"""Inflation assumptions shared by events. Pure Python."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from capex_engine.domain.model._checks import require_distribution
from capex_engine.domain.model.distribution import Distribution
from capex_engine.domain.model.values import CategoryId, Rate


@dataclass(frozen=True, slots=True)
class CategoryInflation:
    """Layer 2: inflation shared within one category, riding on top of the economy."""

    offset: Distribution[Rate]

    def __post_init__(self) -> None:
        require_distribution("CategoryInflation", "offset", self.offset)


@dataclass(frozen=True, slots=True)
class InflationModel:
    """The inflation assumptions shared by every event.

    `economy` is layer 1, shared by all. `categories` is layer 2, shared within a category.
    Layer 3 sits on each event's cost. Every assumption is required.
    """

    economy: Distribution[Rate]
    categories: Mapping[CategoryId, CategoryInflation]

    def __post_init__(self) -> None:
        require_distribution("InflationModel", "economy", self.economy)
        for category, inflation in self.categories.items():
            if not isinstance(inflation, CategoryInflation):
                raise TypeError(
                    f"InflationModel.categories[{category!r}] must be a CategoryInflation"
                )
        # A read-only copy, so changing the caller's dict afterwards can't change the model.
        object.__setattr__(self, "categories", MappingProxyType(dict(self.categories)))
