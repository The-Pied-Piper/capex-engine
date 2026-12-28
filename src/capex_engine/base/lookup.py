"""The fixed lookup: picks a distribution family by name and builds its definition.

It is a table in code. No composition root fills it and nothing registers into it. Adding a
family is its definition file in `capex_engine.base.families` and one line in `_FAMILIES`.
The definition checks itself as it is built, so a value it rejects raises here.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Never, cast

from capex_engine.base.distribution import Distribution, Param, ValueSpec
from capex_engine.base.families import dirac, lognormal, weibull

_VALUES: Mapping[str, tuple[ValueSpec, ...]] = MappingProxyType(
    {dirac.FAMILY: dirac.VALUES, lognormal.FAMILY: lognormal.VALUES, weibull.FAMILY: weibull.VALUES}
)

_FAMILIES: Mapping[str, Callable[[Mapping[str, Param]], Distribution[Never]]] = MappingProxyType(
    {
        dirac.FAMILY: dirac.Dirac.from_params,
        lognormal.FAMILY: lognormal.Lognormal.from_params,
        weibull.FAMILY: weibull.Weibull.from_params,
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
        build = _FAMILIES[family]
    except KeyError:
        known = ", ".join(family_names())
        raise ValueError(f"unknown family {family!r}; known: {known}") from None
    return cast("Distribution[T]", build(params))


def family_values(family: str) -> tuple[ValueSpec, ...]:
    """The named values `family` takes, each with its kinds and whether it is required.

    Raises `ValueError` naming the family and the known ones if there is no such family.
    """
    try:
        return _VALUES[family]
    except KeyError:
        known = ", ".join(family_names())
        raise ValueError(f"unknown family {family!r}; known: {known}") from None
