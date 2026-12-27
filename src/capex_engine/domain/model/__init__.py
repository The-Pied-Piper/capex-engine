"""Domain model: pure-Python types, no arrays.

The value types and the `Distribution` protocol are in the shared base (`capex_engine.base`) and
are re-exported here so callers keep their imports.
"""

from capex_engine.base.distribution import Distribution, Param
from capex_engine.base.values import (
    DAYS_PER_YEAR,
    CategoryId,
    Currency,
    Duration,
    Money,
    Rate,
)
from capex_engine.domain.model.distribution import (
    DistributionFamily,
    FamilyRegistry,
    Fit,
    Quantiles,
)
from capex_engine.domain.model.enums import Period, Renewal, Step, View
from capex_engine.domain.model.events import CapexEvent
from capex_engine.domain.model.forecast import PeriodDistribution, ReserveForecast
from capex_engine.domain.model.inflation import CategoryInflation, InflationModel
from capex_engine.domain.model.portfolio import Portfolio
from capex_engine.domain.model.presets import (
    ASSUMPTIONS,
    FittedFrom,
    PackInfo,
    Preset,
    PresetOrigin,
    Source,
)
from capex_engine.domain.model.settings import ForecastSettings

__all__ = [
    "ASSUMPTIONS",
    "DAYS_PER_YEAR",
    "CapexEvent",
    "CategoryId",
    "CategoryInflation",
    "Currency",
    "Distribution",
    "DistributionFamily",
    "Duration",
    "ForecastSettings",
    "FamilyRegistry",
    "Fit",
    "InflationModel",
    "FittedFrom",
    "Money",
    "PackInfo",
    "Param",
    "Period",
    "Portfolio",
    "PeriodDistribution",
    "Preset",
    "PresetOrigin",
    "Quantiles",
    "Rate",
    "Renewal",
    "ReserveForecast",
    "Source",
    "Step",
    "View",
]
