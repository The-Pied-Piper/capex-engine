from decimal import Decimal

import pytest

from capex_engine.base.distribution import Distribution, Param, ValueSpec
from capex_engine.base.kinds import Kind
from capex_engine.base.lookup import family_names, family_values
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.composition.forecast_factory import build_distribution_catalog
from capex_engine.forecast.application.ports.driver.distributions import (
    Distributions,
    WrittenDistribution,
)
from capex_engine.forecast.domain.figures import Quantiles

YEARS = Duration.from_years


def catalog() -> Distributions:
    return build_distribution_catalog()


def test_the_catalog_lists_every_family_sorted() -> None:
    assert catalog().families() == ("dirac", "lognormal", "uniform-rate", "weibull")
    assert catalog().families() == family_names()


def test_the_values_each_family_needs() -> None:
    assert catalog().values_of("weibull") == (
        ValueSpec("shape", (Kind.NUMBER,)),
        ValueSpec("scale", (Kind.DURATION,)),
        ValueSpec("delay", (Kind.DURATION,), required=False),
    )
    assert catalog().values_of("lognormal") == (
        ValueSpec("median", (Kind.DURATION,)),
        ValueSpec("sigma", (Kind.NUMBER,)),
    )
    assert catalog().values_of("uniform-rate") == (
        ValueSpec("low", (Kind.RATE,)),
        ValueSpec("high", (Kind.RATE,)),
    )
    assert catalog().values_of("dirac") == (
        ValueSpec("value", (Kind.DURATION, Kind.MONEY, Kind.RATE)),
    )


def test_an_unknown_family_is_refused_by_name() -> None:
    with pytest.raises(ValueError, match="unknown family 'gamma'.*known"):
        catalog().values_of("gamma")
    with pytest.raises(ValueError, match="unknown family 'gamma'"):
        catalog().build("gamma", {})


def test_every_value_spec_matches_what_the_family_builds_from() -> None:
    """The required values alone build the family, and a value outside the list is refused."""
    samples: dict[Kind, Param] = {
        Kind.NUMBER: 2.0,
        Kind.DURATION: YEARS(5),
        Kind.MONEY: Money(Decimal(10), Currency("USD")),
        Kind.RATE: Rate("0.02"),
    }
    for family in family_names():
        specs = family_values(family)
        required = {s.name: samples[s.kinds[0]] for s in specs if s.required}
        if family == "uniform-rate":  # the ends must differ
            required["high"] = Rate("0.05")
        built: Distribution[Duration] = catalog().build(family, required)
        assert built.family == family
        assert set(built.params()) >= set(required)
        for spec in specs:
            assert spec.kinds, spec
        with pytest.raises(ValueError):
            catalog().build(family, {**required, "bogus": 1.0})
        if required:
            with pytest.raises(ValueError):
                catalog().build(family, {})


def test_build_and_write_out_round_trip() -> None:
    built: Distribution[Duration] = catalog().build(
        "weibull", {"shape": 3.0, "scale": YEARS(8), "delay": YEARS(1)}
    )
    written = catalog().write_out(built)
    assert written.family == "weibull"
    assert written.values == {"shape": 3.0, "scale": YEARS(8), "delay": YEARS(1)}
    again: Distribution[Duration] = catalog().build(written.family, written.values)
    assert again == built


def test_a_written_distribution_cannot_be_changed() -> None:
    written = WrittenDistribution("weibull", {"shape": 3.0})
    with pytest.raises(TypeError):
        written.values["shape"] = 4.0  # type: ignore[index]


def test_fit_returns_a_fit_and_none_for_dirac() -> None:
    figures = Quantiles(YEARS(4), YEARS(6), YEARS(9))
    fit = catalog().fit("weibull", figures)
    assert fit is not None
    assert fit.distribution.family == "weibull"
    assert fit.misfit <= 0.05
    assert catalog().fit("dirac", figures) is None


def test_fit_refuses_figures_it_cannot_fit() -> None:
    with pytest.raises(ValueError):
        catalog().fit("weibull", Quantiles(YEARS(6), YEARS(4), YEARS(9)))
    money = Money(Decimal(5), Currency("USD"))
    with pytest.raises(ValueError, match="cannot fit 'weibull'"):
        catalog().fit("weibull", Quantiles(money, money, money))
