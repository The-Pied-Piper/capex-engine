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


class InflationPricing(StrEnum):
    """How a replacement is priced under inflation: an accuracy knob (architecture.md, step 4)."""

    AVERAGE = "average"
    """One factor for a period's or a cumulative spend: the expected spend is exact, but the upper
    quantiles of cumulative spend read low (the default, and the quickest)."""
    BY_DATE = "by_date"
    """Cumulative spend prices every replacement at its own date: accurate quantiles, slower."""
