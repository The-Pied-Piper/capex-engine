"""Preset types: a ready-made event with its source, and the pack it came from. Pure Python."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType

from capex_engine.domain.model.distribution import Distribution, Quantiles
from capex_engine.domain.model.enums import Renewal
from capex_engine.domain.model.values import CategoryId, Duration, Money, Rate

type FittedFrom = Quantiles[Duration] | Quantiles[Money] | Quantiles[Rate]
"""The low, typical and high figures a distribution was fitted from."""


@dataclass(frozen=True, slots=True)
class Source:
    """Where a preset's numbers come from. Every preset number needs one."""

    title: str
    url: str
    retrieved: date

    def __post_init__(self) -> None:
        if not self.title.strip():
            raise ValueError("a source needs a title")
        if not self.url.strip():
            raise ValueError("a source needs a url")


@dataclass(frozen=True, slots=True)
class PresetOrigin:
    """Which preset an event came from, what its distributions were fitted from, and the source.

    `fitted_from` maps an assumption name, such as "lifetime", to the `Quantiles` that
    assumption was fitted from.
    """

    preset_id: str
    fitted_from: Mapping[str, FittedFrom]
    source: Source

    def __post_init__(self) -> None:
        # Keep a read-only copy so the caller's dict can't change this value later.
        object.__setattr__(self, "fitted_from", MappingProxyType(dict(self.fitted_from)))


@dataclass(frozen=True, slots=True)
class Preset:
    """A ready-made event from a pack. `renewal` is required; `category` is optional."""

    id: str
    name: str
    lifetime: Distribution[Duration]
    cost: Distribution[Money]
    cost_as_of: date
    renewal: Renewal
    origin: PresetOrigin
    category: CategoryId | None = None


@dataclass(frozen=True, slots=True)
class PackInfo:
    """A preset pack's name and version. The version is a string, so 2026.10 stays 2026.10."""

    name: str
    version: str
