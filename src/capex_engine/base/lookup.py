"""The fixed lookup: picks a distribution family by name and builds its definition.

It is a table in code. No composition root fills it and nothing registers into it. Adding a
family is its definition file in `capex_engine.base.families` and one entry in `_FAMILIES`.
The definition checks itself as it is built, so a value it rejects raises here.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Never, cast

from capex_engine.base.distribution import Distribution, Param, ValueSpec
from capex_engine.base.families import dirac, lognormal, uniform_rate, weibull


@dataclass(frozen=True, slots=True)
class _Entry:
    """One family: how to build its definition and the named values it takes."""

    build: Callable[[Mapping[str, Param]], Distribution[Never]]
    values: tuple[ValueSpec, ...]


_FAMILIES: Mapping[str, _Entry] = MappingProxyType(
    {
        dirac.FAMILY: _Entry(dirac.Dirac.from_params, dirac.VALUES),
        lognormal.FAMILY: _Entry(lognormal.Lognormal.from_params, lognormal.VALUES),
        uniform_rate.FAMILY: _Entry(uniform_rate.UniformRate.from_params, uniform_rate.VALUES),
        weibull.FAMILY: _Entry(weibull.Weibull.from_params, weibull.VALUES),
    }
)


def family_names() -> tuple[str, ...]:
    """The name of every family, sorted."""
    return tuple(sorted(_FAMILIES))


def build_distribution[T](family: str, params: Mapping[str, Param]) -> Distribution[T]:
    """Build the distribution of `family` from its named values.

    The table holds families of different value types, so it can't check `T`: the caller
    states it, e.g. `lifetime: Distribution[Duration] = build_distribution("weibull", ...)`.
    Raises `ValueError` naming the family and the known ones if there is no such family, and
    `ValueError` or `TypeError` from the definition if it rejects its values.
    """
    try:
        entry = _FAMILIES[family]
    except KeyError:
        known = ", ".join(family_names())
        raise ValueError(f"unknown family {family!r}; known: {known}") from None
    return cast("Distribution[T]", entry.build(params))


def family_values(family: str) -> tuple[ValueSpec, ...]:
    """The named values `family` takes, each with its kinds and whether it is required.

    Raises `ValueError` naming the family and the known ones if there is no such family.
    """
    try:
        return _FAMILIES[family].values
    except KeyError:
        known = ", ".join(family_names())
        raise ValueError(f"unknown family {family!r}; known: {known}") from None
