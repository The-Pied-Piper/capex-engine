"""The key of a stage 1 result: a hash of the request's content, the same in every process."""

from __future__ import annotations

import dataclasses
import hashlib
import numbers
from collections.abc import Mapping
from decimal import Decimal
from enum import Enum

from capex_engine.base.distribution import Distribution, kinds_of
from capex_engine.base.values import Currency, Duration, Money
from capex_engine.compute.domain.requests import Stage1Request, View


def stage1_key(request: Stage1Request) -> str:
    """The key under which the result of `request` is kept: a SHA-256 of everything in the
    request except its run id, written out in a fixed form (`float.hex` for floats, the digits
    of a `Decimal`), so that two processes, two machines and two runs agree on it."""
    content = dataclasses.replace(request, run_id="")
    return hashlib.sha256(_text(content).encode()).hexdigest()


def item_key(key: str, view: View, end: int) -> str:
    """The key under which one stored item of the stage 1 result `key` is kept: the item of
    `view` for the report-period end `end` (an index into the time grid's period ends). It is
    made of plain name characters only (letters, digits, `-` and `_`), as the store requires."""
    return f"{key}-{view.value}-{end}"


def _text(value: object) -> str:
    """A fixed, unambiguous text for `value`, built from the types a request is made of."""
    if isinstance(value, Distribution):
        params = ",".join(
            f"{name}:{kinds_of(value)[name].value}={_text(item)}"
            for name, item in sorted(value.params().items())
        )
        return f"dist({value.family};{params})"
    if isinstance(value, Money):
        return f"money({_text(value.amount)};{value.currency.code})"
    if isinstance(value, Currency):
        return f"currency({value.code})"
    if isinstance(value, Duration):
        return f"days({_text(value.days)})"
    if isinstance(value, Decimal):
        return f"dec({value})"  # `Rate` is a `Decimal` too
    if isinstance(value, bool):
        return f"bool({value})"
    if isinstance(value, float):
        return f"float({value.hex()})"
    if isinstance(value, Enum):
        return f"{type(value).__name__}.{value.name}"
    if isinstance(value, str):
        return f"str({len(value)}:{value})"
    if value is None:
        return "None"
    if isinstance(value, numbers.Integral):  # also a NumPy whole number
        return repr(int(value))
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        fields = ",".join(
            f"{f.name}={_text(getattr(value, f.name))}" for f in dataclasses.fields(value)
        )
        return f"{type(value).__name__}({fields})"
    if isinstance(value, Mapping):
        return "{" + ",".join(f"{_text(k)}:{_text(v)}" for k, v in sorted(value.items())) + "}"
    if isinstance(value, tuple):
        return "(" + ",".join(_text(item) for item in value) + ")"
    if isinstance(value, frozenset):
        return "{" + ",".join(sorted(_text(item) for item in value)) + "}"
    if hasattr(value, "isoformat"):  # a date
        return f"date({value.isoformat()})"
    raise TypeError(f"cannot write a {type(value).__name__} into a stage key")
