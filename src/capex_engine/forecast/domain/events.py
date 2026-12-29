"""A capital expenditure event: an asset (or identical units) that is replaced. Pure Python."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from types import MappingProxyType

from capex_engine.base.distribution import Distribution
from capex_engine.base.values import CategoryId, Duration, Money, Rate
from capex_engine.forecast.domain.enums import Renewal
from capex_engine.forecast.domain.figures import FittedFrom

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
class CapexEvent:
    """One asset that wears out and is replaced, with every assumption stated.

    It is called an event, not an asset, because it stands for the spending: each time the
    asset reaches the end of its `lifetime`, it is replaced at `cost`, and that replacement
    is the capital expenditure event. A `Portfolio` is a tuple of these, one per asset
    (or per group of identical units, see `quantity`).

    `lifetime`, `cost` and `current_age` are per asset. `cost` is in the money of
    `cost_as_of`; inflation applies from that date. `quantity` identical units share one
    computation. `category` picks the layer-2 inflation, or only the economy when `None`.
    `origin` says which preset the event came from, or is `None` for a custom event.

    The `lifetime` must be longer than zero: no probability at 0 days or less (a Weibull or a
    lognormal has none; a certain lifetime of 0 days or less does).
    """

    id: str
    name: str
    lifetime: Distribution[Duration]
    cost: Distribution[Money]
    cost_as_of: date
    current_age: Distribution[Duration]
    quantity: int
    category: CategoryId | None
    renewal: Renewal
    origin: PresetOrigin | None

    def __post_init__(self) -> None:
        if getattr(self.quantity, "__index__", None) is None:
            raise ValueError(
                f"CapexEvent {self.id!r}: quantity must be a whole number, got {self.quantity!r}"
            )
        if self.quantity < 1:
            raise ValueError(f"CapexEvent.quantity must be at least 1, got {self.quantity}")
        if self.lifetime.cdf(Duration(Decimal(0))) > 0.0:
            raise ValueError(f"event {self.id!r}: lifetime must be longer than zero")
