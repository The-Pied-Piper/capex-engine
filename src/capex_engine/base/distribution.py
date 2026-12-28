"""The interface every distribution definition meets. Pure Python.

A definition is an immutable value that checks itself when it is built. It gives its family
name, its named values (`params()`; `kinds_of` gives their kinds) and the single-number
function that defines what the distribution means (`cdf`). The families themselves are in
`capex_engine.base.families`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Never, Protocol, runtime_checkable

from capex_engine.base.kinds import Kind
from capex_engine.base.values import Duration, Money, Rate

type Param = float | Duration | Money | Rate
"""A distribution parameter as a parsed value, never a unit string like "7.0y"."""


@dataclass(frozen=True, slots=True)
class ValueSpec:
    """One named value a family takes: its name, the kinds it may be and whether it is required."""

    name: str
    kinds: tuple[Kind, ...]
    required: bool = True


def kind_of(value: Param) -> Kind:
    """The `Kind` of a parameter value."""
    if isinstance(value, Duration):
        return Kind.DURATION
    if isinstance(value, Money):
        return Kind.MONEY
    if isinstance(value, Rate):
        return Kind.RATE
    return Kind.NUMBER


@runtime_checkable
class Distribution[T](Protocol):
    """A probability distribution over values of type `T` (a `Duration`, `Money` or `Rate`)."""

    @property
    def family(self) -> str:
        """Name of the family that built this distribution, such as "weibull"."""
        ...

    def cdf(self, x: T) -> float:
        """Probability of a value at most `x`. Scalar, for previews and fits."""
        ...

    def params(self) -> Mapping[str, Param]:
        """The named values that the family's `from_params` turns back into this one."""
        ...


def kinds_of(distribution: Distribution[Never]) -> Mapping[str, Kind]:
    """The kind of each named value in `distribution.params()`, under the same names."""
    return {name: kind_of(value) for name, value in distribution.params().items()}
