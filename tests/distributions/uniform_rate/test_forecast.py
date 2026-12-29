from decimal import Decimal

import pytest

from capex_engine.base.distribution import Distribution
from capex_engine.base.families.uniform_rate import UniformRate
from capex_engine.base.values import Duration, Rate
from capex_engine.distributions.uniform_rate.forecast import UniformRateFamily
from capex_engine.forecast.domain.figures import Quantiles
from capex_engine.forecast.domain.fitting import DistributionFamily


def spread() -> UniformRate:
    return UniformRate(Rate("0.01"), Rate("0.05"))


def test_params_round_trip() -> None:
    assert UniformRate.from_params(spread().params()) == spread()


def test_family_name_and_protocols() -> None:
    assert spread().family == "uniform-rate" == UniformRateFamily().name
    assert isinstance(spread(), Distribution)
    assert isinstance(UniformRateFamily(), DistributionFamily)


def test_cdf_rises_evenly_from_low_to_high() -> None:
    d = spread()
    assert d.cdf(Rate("0.00")) == 0.0
    assert d.cdf(Rate("0.01")) == 0.0
    assert d.cdf(Rate("0.02")) == pytest.approx(0.25)
    assert d.cdf(Rate("0.03")) == pytest.approx(0.5)
    assert d.cdf(Rate("0.05")) == 1.0
    assert d.cdf(Rate("0.09")) == 1.0


def test_a_negative_low_is_allowed() -> None:
    assert UniformRate(Rate("-0.02"), Rate("0.02")).cdf(Rate("0")) == pytest.approx(0.5)


def test_cdf_rejects_another_kind_and_nan() -> None:
    with pytest.raises(TypeError, match="expected Rate"):
        spread().cdf(Duration(Decimal(1)))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="cannot take the cdf"):
        spread().cdf(Rate("NaN"))


@pytest.mark.parametrize(
    ("low", "high"),
    [
        ("0.05", "0.05"),
        ("0.05", "0.01"),
        ("NaN", "0.05"),
        ("0.01", "Infinity"),
        ("0.05", "0.05000000000000000001"),  # differ, but not as floats (the packet holds floats)
        ("0", "1e400"),  # too large to hold as a number
    ],
)
def test_low_must_be_below_high_and_both_finite(low: str, high: str) -> None:
    with pytest.raises(ValueError):
        UniformRate(Rate(low), Rate(high))


def test_ends_must_be_rates() -> None:
    with pytest.raises(TypeError, match="a UniformRate low is a Rate"):
        UniformRate(0.01, Rate("0.05"))  # type: ignore[arg-type]


def test_from_params_refuses_wrong_names_and_kinds() -> None:
    with pytest.raises(ValueError, match="exactly 'low' and 'high'"):
        UniformRate.from_params({"low": Rate("0")})
    with pytest.raises(ValueError, match="must be Rates"):
        UniformRate.from_params({"low": 0.0, "high": Rate("0.05")})


def test_it_cannot_be_fitted() -> None:
    q = Quantiles(p10=Rate("0.01"), p50=Rate("0.02"), p90=Rate("0.03"))
    assert UniformRateFamily().fit_quantiles(q) is None
