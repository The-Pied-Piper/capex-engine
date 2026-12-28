from decimal import Decimal

import numpy as np
import pytest

from capex_engine.base.families.weibull import Weibull
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.kernel import Kernel
from capex_engine.distributions.weibull.numerics import WeibullKernel
from capex_engine.domain.model import Duration

YEARS = Duration.from_years


class _Other:
    """A distribution of another family, to check the kernel refuses it."""

    family = "other"

    def cdf(self, x: Duration) -> float:
        return 0.0

    def params(self) -> dict[str, float]:
        return {}


def test_kernel_cdf_matches_scalar_cdf_on_a_grid() -> None:
    w = Weibull(2.7, YEARS(9))
    grid = Grid(Unit.TIME, step=30.0, size=400)
    pmf = WeibullKernel().discretise(w, grid)
    cumulative = np.cumsum(pmf.probabilities)
    scalar = [w.cdf(Duration(Decimal(float(p)))) for p in grid.points()]
    np.testing.assert_allclose(cumulative, scalar, rtol=0, atol=1e-12)


def test_mass_plus_tail_is_one() -> None:
    w = Weibull(1.5, YEARS(10))
    grid = Grid(Unit.TIME, step=30.0, size=100)  # about 8 years: well short of the scale
    pmf = WeibullKernel().discretise(w, grid)
    assert (pmf.probabilities >= 0).all()
    assert pmf.probabilities.sum() == pytest.approx(w.cdf(Duration(Decimal(grid.points()[-1]))))
    assert pmf.probabilities.sum() < 1.0


def test_grid_far_past_the_scale_holds_all_the_mass() -> None:
    w = Weibull(4.0, YEARS(2))
    pmf = WeibullKernel().discretise(w, Grid(Unit.TIME, step=30.0, size=400))
    assert pmf.probabilities.sum() == pytest.approx(1.0)


def test_shifted_grid_start_counts_the_mass_before_it_in_the_first_point() -> None:
    w = Weibull(2.0, YEARS(1))
    grid = Grid(Unit.TIME, step=10.0, size=100, start=100.0)
    pmf = WeibullKernel().discretise(w, grid)
    assert pmf.probabilities[0] == pytest.approx(w.cdf(Duration(Decimal(100))))


def test_rejects_non_time_grid() -> None:
    with pytest.raises(ValueError, match="TIME grid"):
        WeibullKernel().discretise(Weibull(2.0, YEARS(1)), Grid(Unit.MONEY, step=1.0, size=5))


def test_rejects_other_family() -> None:
    with pytest.raises(TypeError, match="needs a Weibull"):
        WeibullKernel().discretise(_Other(), Grid(Unit.TIME, step=1.0, size=5))


def test_satisfies_the_kernel_protocol() -> None:
    kernel: Kernel[Duration] = WeibullKernel()
    assert kernel.discretise(Weibull(2.0, YEARS(1)), Grid(Unit.TIME, step=1.0, size=3)) is not None


def test_large_shape_gives_one_without_warning() -> None:
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        pmf = WeibullKernel().discretise(
            Weibull(3000.0, Duration(Decimal(1))), Grid(Unit.TIME, step=1.0, size=5)
        )
    assert pmf.probabilities.sum() == pytest.approx(1.0)


def test_denormal_scale_gives_one_without_warning() -> None:
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        pmf = WeibullKernel().discretise(
            Weibull(2.0, Duration(Decimal("1e-320"))), Grid(Unit.TIME, step=1.0, size=5)
        )
    assert pmf.probabilities.sum() == pytest.approx(1.0)


def test_kernel_matches_scalar_cdf_below_at_and_above_the_delay() -> None:
    w = Weibull(1.8, YEARS(Decimal("15.9")), YEARS(1))
    grid = Grid(Unit.TIME, step=73.0, size=300)  # 73 days: the delay (365.25) falls between points
    for delay_days in (0, 146, 365, 3000):  # a point exactly at the delay for 146 and 365
        dw = Weibull(w.shape, w.scale, Duration(Decimal(delay_days)))
        pmf = WeibullKernel().discretise(dw, grid)
        scalar = [dw.cdf(Duration(Decimal(float(p)))) for p in grid.points()]
        np.testing.assert_allclose(np.cumsum(pmf.probabilities), scalar, rtol=0, atol=1e-12)
        assert (pmf.probabilities[grid.points() <= delay_days] == 0).all()
    pmf = WeibullKernel().discretise(w, grid)
    assert (pmf.probabilities[grid.points() <= 365.25] == 0).all()
