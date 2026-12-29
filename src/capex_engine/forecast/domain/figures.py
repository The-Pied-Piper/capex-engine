"""The published figures a distribution or preset is fitted from, and what a fit returns.

Pure Python.

They are apart from the fitting logic (`fitting`) so that an adapter can import the types without
it.
"""

from __future__ import annotations

from dataclasses import dataclass

from capex_engine.base.values import Duration, Money, Rate


@dataclass(frozen=True, slots=True)
class Quantiles[T]:
    """Plain-language low, typical and high figures: the 10th, 50th and 90th percentiles."""

    p10: T
    p50: T
    p90: T


@dataclass(frozen=True, slots=True)
class Fit[D]:
    """What a fitter returns: the fitted distribution and how far it is from the quantiles."""

    distribution: D
    misfit: float


type FittedFrom = Quantiles[Duration] | Quantiles[Money] | Quantiles[Rate]
"""The low, typical and high figures a distribution was fitted from."""
