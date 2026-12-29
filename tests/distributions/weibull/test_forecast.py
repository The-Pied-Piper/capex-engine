import math
from decimal import Decimal

import pytest

from capex_engine.base.distribution import Distribution
from capex_engine.base.families.weibull import Weibull
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.distributions.weibull.forecast import WeibullFamily
from capex_engine.forecast.domain.figures import Quantiles
from capex_engine.forecast.domain.fitting import DistributionFamily, FamilyRegistry

YEARS = Duration.from_years


def _quantiles(w: Weibull) -> Quantiles[Duration]:
    return Quantiles(w.quantile(0.1), w.quantile(0.5), w.quantile(0.9))


def test_cdf_known_values() -> None:
    w = Weibull(2.0, YEARS(10))
    assert w.cdf(Duration(Decimal(0))) == 0.0
    assert w.cdf(Duration(Decimal(-5))) == 0.0
    assert w.cdf(YEARS(10)) == pytest.approx(1 - math.exp(-1))  # 63.2% by the scale
    assert w.cdf(YEARS(5)) == pytest.approx(1 - math.exp(-0.25))
    assert w.cdf(YEARS(1000)) == pytest.approx(1.0)


def test_shape_one_is_exponential() -> None:
    w = Weibull(1.0, YEARS(4))
    assert w.cdf(YEARS(2)) == pytest.approx(1 - math.exp(-0.5))


def test_quantile_inverts_cdf() -> None:
    w = Weibull(3.2, YEARS(12))
    for p in (0.0, 0.01, 0.1, 0.5, 0.9, 0.999):
        assert w.cdf(w.quantile(p)) == pytest.approx(p, abs=1e-12)
    assert w.quantile(0.0) == Duration(Decimal(0))


@pytest.mark.parametrize("p", [1.0, 1.5, -0.1, math.nan, math.inf])
def test_quantile_rejects_p_outside_zero_to_below_one(p: float) -> None:
    with pytest.raises(ValueError, match="below 1"):
        Weibull(2.0, YEARS(10)).quantile(p)


def test_cdf_rejects_other_values() -> None:
    with pytest.raises(TypeError, match="expected Duration"):
        Weibull(2.0, YEARS(10)).cdf(Rate("0.02"))  # type: ignore[arg-type]


@pytest.mark.parametrize("shape", [0.0, -1.0, math.nan, math.inf])
def test_rejects_bad_shape(shape: float) -> None:
    with pytest.raises(ValueError, match="shape"):
        Weibull(shape, YEARS(10))


@pytest.mark.parametrize("days", [Decimal(0), Decimal(-3), Decimal("Infinity"), Decimal("NaN")])
def test_rejects_bad_scale(days: Decimal) -> None:
    with pytest.raises(ValueError, match="scale"):
        Weibull(2.0, Duration(days))


def test_rejects_wrong_types() -> None:
    with pytest.raises(TypeError, match="scale"):
        Weibull(2.0, Money(Decimal(1), Currency("USD")))  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="shape"):
        Weibull("2", YEARS(10))  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="shape"):
        Weibull(True, YEARS(10))


def test_params_round_trip() -> None:
    w = Weibull(2.5, YEARS(9))
    assert WeibullFamily().from_params(w.params()) == w


def test_from_params_rejects_bad_input() -> None:
    f = WeibullFamily()
    with pytest.raises(ValueError, match="'shape' and 'scale'"):
        f.from_params({"shape": 2.0})
    with pytest.raises(ValueError, match="'shape' and 'scale'"):
        f.from_params({"shape": 2.0, "scale": YEARS(1), "extra": 1.0})
    with pytest.raises(ValueError, match="shape must be a number"):
        f.from_params({"shape": YEARS(1), "scale": YEARS(1)})
    with pytest.raises(ValueError, match="scale must be a Duration"):
        f.from_params({"shape": 2.0, "scale": 3.0})


def test_family_name_and_protocols() -> None:
    assert Weibull(2.0, YEARS(1)).family == "weibull" == WeibullFamily().name
    assert isinstance(Weibull(2.0, YEARS(1)), Distribution)
    assert isinstance(WeibullFamily(), DistributionFamily)
    registry = FamilyRegistry([WeibullFamily()])
    assert "weibull" in registry


@pytest.mark.parametrize(("shape", "years"), [(0.7, 3), (1.0, 8), (2.0, 10), (3.5, 15), (8.0, 25)])
def test_fit_round_trip_recovers_parameters(shape: float, years: int) -> None:
    truth = Weibull(shape, YEARS(years))
    fit = WeibullFamily().fit_quantiles(_quantiles(truth))
    assert fit.distribution.shape == pytest.approx(shape, rel=1e-9)
    assert float(fit.distribution.scale.days) == pytest.approx(float(truth.scale.days), rel=1e-9)
    assert fit.misfit == pytest.approx(0.0, abs=1e-9)


def test_misfit_is_large_for_quantiles_a_weibull_cannot_match() -> None:
    # The median sits far from the middle of P10 and P90 on a log-log scale.
    q = Quantiles(YEARS(2), YEARS(3), YEARS(30))
    fit = WeibullFamily().fit_quantiles(q)
    assert fit.misfit > 0.1


def test_misfit_grows_with_distortion() -> None:
    exact = _quantiles(Weibull(2.0, YEARS(10)))
    nudged = Quantiles(exact.p10, Duration(exact.p50.days * Decimal("1.1")), exact.p90)
    assert 0 < WeibullFamily().fit_quantiles(nudged).misfit < 0.1


@pytest.mark.parametrize(
    ("p10", "p50", "p90"),
    [(5, 5, 9), (6, 5, 9), (3, 5, 5), (3, 5, 4), (0, 5, 9), (-1, 5, 9)],
)
def test_fit_rejects_degenerate_quantiles(p10: int, p50: int, p90: int) -> None:
    q = Quantiles(YEARS(p10), YEARS(p50), YEARS(p90))
    with pytest.raises(ValueError, match="P10 < P50 < P90"):
        WeibullFamily().fit_quantiles(q)


def test_fit_rejects_non_finite_quantiles() -> None:
    q = Quantiles(YEARS(1), YEARS(2), Duration(Decimal("Infinity")))
    with pytest.raises(ValueError, match="P10 < P50 < P90"):
        WeibullFamily().fit_quantiles(q)


def test_cdf_does_not_overflow_for_a_large_shape() -> None:
    w = Weibull(100.0, Duration(Decimal(1)))
    assert w.cdf(Duration(Decimal(10) ** 5)) == 1.0
    assert w.cdf(Duration(Decimal("0.5"))) == pytest.approx(-math.expm1(-(0.5**100)))


def test_cdf_rejects_non_finite_x() -> None:
    with pytest.raises(ValueError, match="finite"):
        Weibull(2.0, YEARS(1)).cdf(Duration(Decimal("NaN")))


def test_rejects_scale_below_float_range() -> None:
    with pytest.raises(ValueError, match="scale"):
        Weibull(2.0, Duration(Decimal("1e-400")))


def test_cdf_is_zero_for_x_below_float_range() -> None:
    assert Weibull(2.0, YEARS(1)).cdf(Duration(Decimal("1e-400"))) == 0.0


def test_quantile_too_large_for_a_float_raises_value_error() -> None:
    with pytest.raises(ValueError, match="too large"):
        Weibull(0.001, Duration(Decimal(100))).quantile(0.9)


@pytest.mark.parametrize(
    "days",
    [
        ("1", "1.00000000000000000001", "1.00000000000000000002"),  # equal as floats
        ("1e-400", "1", "2"),
        ("1", "2", "1e400"),
        ("1e300", "1.0000000000000002e300", "1.0000000000000004e300"),  # equal logs
    ],
)
def test_fit_rejects_quantiles_a_float_cannot_hold_apart(days: tuple[str, str, str]) -> None:
    q = Quantiles(*(Duration(Decimal(d)) for d in days))
    with pytest.raises(ValueError, match="P10 < P50 < P90"):
        WeibullFamily().fit_quantiles(q)


def _dishwasher() -> Weibull:
    return Weibull(1.8, YEARS(Decimal("15.9")), YEARS(1))  # EIA: scale 15.9, shape 1.8, delay 1


def test_delay_defaults_to_zero() -> None:
    w = Weibull(2.0, YEARS(10))
    assert w.delay == Duration(Decimal(0))
    assert w == Weibull(2.0, YEARS(10), Duration(Decimal(0)))


def test_cdf_is_zero_up_to_the_delay_then_the_plain_cdf_shifted() -> None:
    w = _dishwasher()
    plain = Weibull(1.8, YEARS(Decimal("15.9")))
    assert w.cdf(YEARS(1)) == 0.0
    assert w.cdf(Duration(Decimal(100))) == 0.0
    assert w.cdf(YEARS(6)) == pytest.approx(plain.cdf(YEARS(5)))


def test_eia_dishwasher_figures() -> None:
    w = _dishwasher()
    assert float(w.quantile(0.1).years) == pytest.approx(5.6, abs=0.05)
    assert float(w.quantile(0.5).years) == pytest.approx(14.0, abs=0.05)
    assert float(w.quantile(0.9).years) == pytest.approx(26.3, abs=0.05)
    assert w.cdf(YEARS(3)) == pytest.approx(0.024, abs=0.0005)


def test_quantile_inverts_cdf_with_a_delay() -> None:
    w = _dishwasher()
    assert w.quantile(0.0) == w.delay
    for p in (0.01, 0.3, 0.5, 0.99):
        assert w.cdf(w.quantile(p)) == pytest.approx(p)


def test_delay_params_round_trip_and_are_optional_in_from_params() -> None:
    f = WeibullFamily()
    w = _dishwasher()
    assert w.params()["delay"] == YEARS(1)
    assert f.from_params(w.params()) == w
    assert f.from_params({"shape": 2.0, "scale": YEARS(5)}) == Weibull(2.0, YEARS(5))


def test_rejects_bad_delay() -> None:
    with pytest.raises(ValueError, match="delay must not be negative"):
        Weibull(2.0, YEARS(10), Duration(Decimal(-1)))
    with pytest.raises(ValueError, match="delay must be finite"):
        Weibull(2.0, YEARS(10), Duration(Decimal("Infinity")))
    with pytest.raises(TypeError, match="delay"):
        Weibull(2.0, YEARS(10), 1.0)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="delay must be a Duration"):
        WeibullFamily().from_params({"shape": 2.0, "scale": YEARS(1), "delay": 1.0})
    with pytest.raises(ValueError, match="delay must not be negative"):
        WeibullFamily().from_params(
            {"shape": 2.0, "scale": YEARS(1), "delay": Duration(Decimal(-1))}
        )


def test_fit_quantiles_returns_delay_zero() -> None:
    fit = WeibullFamily().fit_quantiles(_quantiles(_dishwasher()))
    assert fit.distribution.delay == Duration(Decimal(0))
