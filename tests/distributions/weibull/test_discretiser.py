"""The lifetime discretiser with the real Weibull and Dirac kernels."""

from decimal import Decimal

import numpy as np
import pytest

from capex_engine.distributions.dirac.kernel import DiracKernel
from capex_engine.distributions.dirac.model import Dirac
from capex_engine.distributions.weibull.kernel import WeibullKernel
from capex_engine.distributions.weibull.model import Weibull
from capex_engine.domain.model import Duration
from capex_engine.domain.numerics import Grid, KernelRegistry, Unit, discretise_lifetimes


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
