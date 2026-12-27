"""The kinds a distribution parameter can have. Pure Python."""

from __future__ import annotations

from enum import Enum


class Kind(Enum):
    """What a named distribution value is: a plain number or one of the basic value types."""

    NUMBER = "number"
    DURATION = "duration"
    MONEY = "money"
    RATE = "rate"
