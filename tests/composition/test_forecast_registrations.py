from decimal import Decimal

from capex_engine.base.values import Duration, Rate
from capex_engine.composition import compute_registrations
from capex_engine.composition import forecast_registrations as registrations
from capex_engine.distributions.dirac.numerics import DiracKernel
from capex_engine.distributions.lognormal.numerics import LognormalKernel
from capex_engine.distributions.uniform_rate.numerics import UniformRateKernel
from capex_engine.distributions.weibull.numerics import WeibullKernel
from capex_engine.forecast.domain.enums import Renewal


def test_fitters_and_kernels_list_the_same_plugins() -> None:
    assert sorted(f.name for f in registrations.fitters()) == [
        "dirac",
        "lognormal",
        "uniform-rate",
        "weibull",
    ]
    registry = compute_registrations.kernels()
    assert isinstance(registry.get("dirac"), DiracKernel)
    assert isinstance(registry.get("lognormal"), LognormalKernel)
    assert isinstance(registry.get("uniform-rate"), UniformRateKernel)
    assert isinstance(registry.get("weibull"), WeibullKernel)


def test_each_call_builds_new_values() -> None:
    assert registrations.fitters() is not registrations.fitters()
    assert registrations.fitters()[0] is not registrations.fitters()[0]
    assert compute_registrations.kernels() is not compute_registrations.kernels()


def test_defaults() -> None:
    d = registrations.defaults()
    assert d.economy_inflation.params() == {"value": Rate(Decimal("0.02"))}
    assert d.category_offset.params() == {"value": Rate(Decimal(0))}
    assert d.current_age.params() == {"value": Duration(Decimal(0))}
    assert d.quantity == 1
    assert d.renewal is Renewal.LIKE_NEW
