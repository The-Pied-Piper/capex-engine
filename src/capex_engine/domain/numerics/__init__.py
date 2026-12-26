"""Domain numerics: the forecast pipeline and the grid types plugin kernels build on. NumPy."""

from capex_engine.domain.numerics.discretiser import Lifetimes, discretise_lifetimes
from capex_engine.domain.numerics.dollars import (
    AssetSpend,
    SpendBound,
    asset_spend,
    money_grid,
    spend_bound,
)
from capex_engine.domain.numerics.grid import Grid, Unit
from capex_engine.domain.numerics.kernel import Kernel, KernelRegistry
from capex_engine.domain.numerics.pipeline import forecast
from capex_engine.domain.numerics.pmf import Pmf
from capex_engine.domain.numerics.portfolio import PortfolioSpend, ScenarioSpend, combine_spend
from capex_engine.domain.numerics.quadrature import (
    Scenario,
    factor_bounds,
    inflate_spend,
    inflation_factors,
    inflation_scenarios,
)
from capex_engine.domain.numerics.renewal import ReplacementCounts, replacement_counts

__all__ = [
    "AssetSpend",
    "Grid",
    "Kernel",
    "KernelRegistry",
    "Lifetimes",
    "Pmf",
    "PortfolioSpend",
    "ReplacementCounts",
    "Scenario",
    "ScenarioSpend",
    "SpendBound",
    "Unit",
    "asset_spend",
    "combine_spend",
    "discretise_lifetimes",
    "factor_bounds",
    "forecast",
    "inflate_spend",
    "inflation_factors",
    "inflation_scenarios",
    "money_grid",
    "replacement_counts",
    "spend_bound",
]
