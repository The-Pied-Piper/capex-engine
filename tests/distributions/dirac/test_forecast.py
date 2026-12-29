from decimal import Decimal

import pytest

from capex_engine.base.distribution import Distribution
from capex_engine.base.families.dirac import Dirac
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.distributions.dirac.forecast import DiracFamily
from capex_engine.forecast.domain.figures import Quantiles
from capex_engine.forecast.domain.fitting import DistributionFamily, FamilyRegistry

USD = Currency("USD")
VALUES = [Duration.from_years(7), Money(Decimal("25000"), USD), Rate("0.02")]


@pytest.mark.parametrize("value", VALUES)
def test_params_round_trip(value: Duration | Money | Rate) -> None:
    dirac = Dirac(value)
    assert DiracFamily().from_params(dirac.params()) == dirac


def test_family_name_and_protocols() -> None:
    assert Dirac(Rate("0.02")).family == "dirac" == DiracFamily().name
    assert isinstance(Dirac(Rate("0.02")), Distribution)
    assert isinstance(DiracFamily(), DistributionFamily)


def test_cdf_steps_at_the_value() -> None:
    d = Dirac(Duration.from_years(7))
    assert d.cdf(Duration.from_years(6)) == 0.0
    assert d.cdf(Duration.from_years(7)) == 1.0
    assert d.cdf(Duration.from_years(8)) == 1.0
    m = Dirac(Money(Decimal(100), USD))
    assert (m.cdf(Money(Decimal(99), USD)), m.cdf(Money(Decimal(100), USD))) == (0.0, 1.0)
    r = Dirac(Rate("0.02"))
    assert (r.cdf(Rate("0.01")), r.cdf(Rate("0.02"))) == (0.0, 1.0)


def test_money_cdf_rejects_another_currency() -> None:
    with pytest.raises(ValueError, match="mix currencies"):
        Dirac(Money(Decimal(1), USD)).cdf(Money(Decimal(1), Currency("EUR")))


def test_fit_quantiles_is_none() -> None:
    q = Quantiles(Rate("0.01"), Rate("0.02"), Rate("0.03"))
    assert DiracFamily().fit_quantiles(q) is None


def test_bad_values_are_rejected() -> None:
    with pytest.raises(ValueError, match="finite"):
        Dirac(Rate("NaN"))
    with pytest.raises(TypeError):
        Dirac(3.0)  # type: ignore[type-var]
    with pytest.raises(ValueError, match="exactly one"):
        DiracFamily().from_params({})
    with pytest.raises(ValueError, match="Duration, Money or Rate"):
        DiracFamily().from_params({"value": 3.0})


def test_family_registers_under_its_name() -> None:
    families = FamilyRegistry()
    families.register(DiracFamily())
    family: DistributionFamily[Rate] = families.get("dirac")
    assert family.from_params({"value": Rate("0.02")}).cdf(Rate("0.02")) == 1.0


def test_cdf_rejects_another_kind_of_value() -> None:
    with pytest.raises(TypeError, match="expected Duration"):
        Dirac(Duration(Decimal(1))).cdf(Money(Decimal(5), USD))  # type: ignore[arg-type]
