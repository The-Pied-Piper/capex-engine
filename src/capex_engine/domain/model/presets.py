"""Preset types: a ready-made event with its source, and the pack it came from. Pure Python."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from types import MappingProxyType

from capex_engine.base.distribution import Distribution
from capex_engine.base.values import CategoryId, Duration, Money, Rate
from capex_engine.domain.model.distribution import Quantiles
from capex_engine.domain.model.enums import Renewal

type FittedFrom = Quantiles[Duration] | Quantiles[Money] | Quantiles[Rate]
"""The low, typical and high figures a distribution was fitted from."""


ASSUMPTIONS = ("lifetime", "cost")
"""The assumptions of a preset that can be an estimate."""


def _size(figure: Duration | Money | Rate) -> Decimal:
    """A figure as a plain number, for checking the order of quantiles."""
    if isinstance(figure, Money):
        return figure.amount
    return figure.days if isinstance(figure, Duration) else figure


@dataclass(frozen=True, slots=True)
class Source:
    """Where some of a preset's numbers come from. Every preset number needs one.

    `covers` names the assumptions ("lifetime", "cost") this source backs. It is both by
    default, so a preset whose life and cost come from one document needs one source; a
    preset whose life and cost come from different documents has one source for each.
    """

    title: str
    url: str
    retrieved: date
    covers: tuple[str, ...] = ASSUMPTIONS

    def __post_init__(self) -> None:
        if not self.title.strip():
            raise ValueError("a source needs a title")
        if not self.url.strip():
            raise ValueError("a source needs a url")
        object.__setattr__(self, "covers", tuple(self.covers))
        if not self.covers:
            raise ValueError("a source must cover lifetime, cost or both")
        for name in self.covers:
            if name not in ASSUMPTIONS:
                raise ValueError(f"covers {name!r}: must be one of {', '.join(ASSUMPTIONS)}")


@dataclass(frozen=True, slots=True)
class PresetOrigin:
    """Which preset an event came from, what its distributions were fitted from, and the sources.

    `fitted_from` maps an assumption name, such as "lifetime", to the `Quantiles` that
    assumption was fitted from. `estimates` maps an assumption name ("lifetime" or "cost") to a
    note saying what was assumed rather than read from the source; it is empty when every
    assumption is sourced. `sources` lists the sources, and together they must cover both the
    lifetime and the cost.
    """

    preset_id: str
    fitted_from: Mapping[str, FittedFrom]
    sources: tuple[Source, ...]
    estimates: Mapping[str, str] = MappingProxyType({})

    def __post_init__(self) -> None:
        # Keep read-only copies so the caller's dicts can't change this value later.
        object.__setattr__(self, "fitted_from", MappingProxyType(dict(self.fitted_from)))
        object.__setattr__(self, "estimates", MappingProxyType(dict(self.estimates)))
        object.__setattr__(self, "sources", tuple(self.sources))
        for name in ASSUMPTIONS:
            if not any(name in source.covers for source in self.sources):
                raise ValueError(f"no source covers the {name}")
        for name, note in self.estimates.items():
            if name not in ASSUMPTIONS:
                raise ValueError(f"estimates {name!r}: must be one of {', '.join(ASSUMPTIONS)}")
            if not note.strip():
                raise ValueError(f"estimates {name!r}: an estimate needs a note")
        for name, q in self.fitted_from.items():
            figures = (q.p10, q.p50, q.p90)
            if len({f.currency for f in figures if isinstance(f, Money)}) > 1:
                raise ValueError(f"fitted_from {name!r}: p10, p50 and p90 must be in one currency")
            sizes = [_size(f) for f in figures]
            if not sizes[0] <= sizes[1] <= sizes[2]:
                raise ValueError(f"fitted_from {name!r}: p10, p50 and p90 must not decrease")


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
