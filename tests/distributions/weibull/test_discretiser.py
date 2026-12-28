"""The lifetime discretiser with the real Weibull and Dirac kernels."""

from decimal import Decimal

import numpy as np
import pytest
from numpy.typing import NDArray

from capex_engine.base.families.dirac import Dirac
from capex_engine.base.families.weibull import Weibull
from capex_engine.compute.domain.discretiser import discretise_lifetimes
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.kernel import KernelRegistry
from capex_engine.distributions.dirac.numerics import DiracKernel
from capex_engine.distributions.weibull.numerics import WeibullKernel
from capex_engine.domain.model import Duration


def test_weibull_aged_by_a_dirac_matches_the_closed_form() -> None:
    registry = KernelRegistry()
    registry.register("weibull", WeibullKernel())
    registry.register("dirac", DiracKernel())
    w = Weibull(2.5, Duration.from_years(8))
    step, age_days = 30.0, 30.0 * 100
    grid = Grid(Unit.TIME, step=step, size=300)
    result = discretise_lifetimes(w, Dirac(Duration(Decimal(age_days))), registry, grid, 1e-9)

    scale, shape = float(w.scale.days), w.shape
    t = grid.points()
    survival = np.exp(-((age_days / scale) ** shape))
    cdf = 1 - np.exp(-(((age_days + t) / scale) ** shape)) / survival
    cdf[0] = 0.0
    np.testing.assert_allclose(np.cumsum(result.first.probabilities), cdf, atol=1e-12)
    assert result.later.probabilities.sum() == pytest.approx(
        1 - np.exp(-((t[-1] / scale) ** shape))
    )


def test_an_age_between_grid_points_is_off_by_less_than_one_step() -> None:
    registry = KernelRegistry()
    registry.register("weibull", WeibullKernel())
    registry.register("dirac", DiracKernel())
    w = Weibull(2.5, Duration.from_years(8))
    grid = Grid(Unit.TIME, step=1.0, size=300)
    age = Duration.from_years(5)  # 1826.25 days: between points
    result = discretise_lifetimes(w, Dirac(age), registry, grid, 1e-9)
    scale, shape = float(w.scale.days), w.shape
    t = grid.points()

    def conditional(a: float) -> NDArray[np.float64]:
        cdf = 1 - np.exp(-(((a + t) / scale) ** shape)) / np.exp(-((a / scale) ** shape))
        cdf[0] = 0.0
        out: NDArray[np.float64] = cdf
        return out

    got = np.cumsum(result.first.probabilities)
    np.testing.assert_allclose(got, conditional(1827.0), atol=1e-12)  # rounded up to the point
    assert np.max(np.abs(got - conditional(float(age.days)))) < 2e-4
