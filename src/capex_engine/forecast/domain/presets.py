"""Preset types: a ready-made event with its source, and the pack it came from. Pure Python."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from capex_engine.base.distribution import Distribution
from capex_engine.base.values import CategoryId, Duration, Money, Rate
from capex_engine.forecast.domain.enums import Renewal
from capex_engine.forecast.domain.figures import PresetOrigin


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

    def __post_init__(self) -> None:
        if any(isinstance(v, Money | Rate) for v in self.lifetime.params().values()):
            raise ValueError("lifetime must be in time (Duration), not money or a rate")
        if any(isinstance(v, Duration | Rate) for v in self.cost.params().values()):
            raise ValueError("cost must be in money, not time or a rate")
        currencies = {v.currency for v in self.cost.params().values() if isinstance(v, Money)}
        fit = self.origin.fitted_from.get("cost")
        if fit is not None and isinstance(fit.p50, Money):
            currencies.add(fit.p50.currency)
        if len(currencies) > 1:
            raise ValueError("cost and its fitted_from must be in one currency")


@dataclass(frozen=True, slots=True)
class PackInfo:
    """A preset pack's name and version. The version is a string, so 2026.10 stays 2026.10."""

    name: str
    version: str
