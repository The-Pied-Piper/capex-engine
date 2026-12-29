"""Settings enums."""

from enum import StrEnum


class Renewal(StrEnum):
    """What an asset is replaced with. More kinds may come later."""

    LIKE_NEW = "like_new"


class Period(StrEnum):
    """The length of one reporting period."""

    MONTH = "month"
    QUARTER = "quarter"
    YEAR = "year"


class View(StrEnum):
    """Which series of a forecast to report."""

    PER_PERIOD = "per_period"
    CUMULATIVE = "cumulative"


class Step(StrEnum):
    """Time step of the calculation: an accuracy knob. DAY is the default."""

    DAY = "day"
    WEEK = "week"
    MONTH = "month"
