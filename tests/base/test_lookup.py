from decimal import Decimal

import pytest

from capex_engine.base.distribution import Distribution, kinds_of
from capex_engine.base.kinds import Kind
from capex_engine.base.lookup import build_distribution, family_names
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.composition import compute_registrations
from capex_engine.composition import forecast_registrations as registrations

Y = Duration.from_years


def test_the_lookup_lists_the_four_families() -> None:
    assert family_names() == ("dirac", "lognormal", "uniform-rate", "weibull")


def test_every_family_in_the_lookup_has_both_plugin_halves_registered() -> None:
    fitting = {f.name for f in registrations.fitters()}
    kernels = compute_registrations.kernels()
    for name in family_names():
        assert name in fitting, f"{name} has no forecast half in registrations.fitters()"
        assert name in kernels, f"{name} has no numerics half in compute_registrations.kernels()"
    assert sorted(fitting) == sorted(family_names())
    assert len(kernels) == len(family_names())


def test_an_unknown_family_is_rejected_by_name() -> None:
    with pytest.raises(
        ValueError, match="unknown family 'gamma'.*dirac, lognormal, uniform-rate, weibull"
    ):
        build_distribution("gamma", {})


def test_the_lookup_builds_each_family_and_the_family_name_comes_back() -> None:
    weibull: Distribution[Duration] = build_distribution("weibull", {"shape": 2.0, "scale": Y(8)})
    lognormal: Distribution[Duration] = build_distribution(
        "lognormal", {"median": Y(8), "sigma": 0.4}
    )
    dirac: Distribution[Rate] = build_distribution("dirac", {"value": Rate(Decimal("0.02"))})
    assert [d.family for d in (weibull, lognormal, dirac)] == ["weibull", "lognormal", "dirac"]
    assert build_distribution(weibull.family, weibull.params()) == weibull


@pytest.mark.parametrize(
    ("family", "params", "message"),
    [
        ("weibull", {"shape": 0.0, "scale": Y(1)}, "shape must be positive"),
        ("weibull", {"shape": 2.0, "scale": Y(0)}, "scale must be a positive"),
        ("weibull", {"shape": 2.0, "scale": Y(1), "delay": Y(-1)}, "must not be negative"),
        ("weibull", {"shape": 2.0}, "takes 'shape' and 'scale'"),
        ("lognormal", {"median": Y(8), "sigma": -1.0}, "sigma must be positive"),
        ("lognormal", {"median": Y(0), "sigma": 1.0}, "median must be positive"),
        ("lognormal", {"median": Y(8)}, "takes exactly 'median' and 'sigma'"),
        ("uniform-rate", {"low": Rate("0.05"), "high": Rate("0.01")}, "needs low below high"),
        ("uniform-rate", {"low": Rate("0.01")}, "takes exactly 'low' and 'high'"),
        ("uniform-rate", {"low": 0.01, "high": Rate("0.05")}, "must be Rates"),
        ("dirac", {"value": Duration(Decimal("NaN"))}, "must be finite"),
        ("dirac", {"value": 3.0}, "must be a Duration, Money or Rate"),
        ("dirac", {}, "exactly one parameter"),
    ],
)
def test_a_definition_built_with_invalid_values_raises(
    family: str, params: dict[str, object], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        build_distribution(family, params)  # type: ignore[arg-type]


def test_kinds_of_names_the_kind_of_each_value() -> None:
    weibull: Distribution[Duration] = build_distribution("weibull", {"shape": 2.0, "scale": Y(8)})
    assert kinds_of(weibull) == {
        "shape": Kind.NUMBER,
        "scale": Kind.DURATION,
        "delay": Kind.DURATION,
    }
    money: Distribution[Money] = build_distribution(
        "dirac", {"value": Money(Decimal(5), Currency("USD"))}
    )
    assert kinds_of(money) == {"value": Kind.MONEY}
    rate: Distribution[Rate] = build_distribution("dirac", {"value": Rate(Decimal("0.02"))})
    assert kinds_of(rate) == {"value": Kind.RATE}


@pytest.mark.parametrize(
    ("family", "params"),
    [
        ("weibull", {"shape": 10**400, "scale": Y(8)}),
        ("lognormal", {"median": Y(8), "sigma": 10**400}),
    ],
)
def test_a_number_too_large_for_a_float_is_a_value_error(
    family: str, params: dict[str, object]
) -> None:
    with pytest.raises(ValueError, match="too large"):
        build_distribution(family, params)  # type: ignore[arg-type]
