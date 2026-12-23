import math
from decimal import Decimal
from statistics import NormalDist

import pytest

from capex_engine.distributions.lognormal.model import Lognormal, LognormalFamily
from capex_engine.domain.model import (
    Distribution,
    DistributionFamily,
    Duration,
    FamilyRegistry,
    Quantiles,
    Rate,
)

Y = Duration.from_years


def test_params_round_trip() -> None:
    ln = Lognormal(Y(8), 0.4)
    assert LognormalFamily().from_params(ln.params()) == ln
    assert dict(ln.params()) == {"median": Y(8), "sigma": 0.4}


def test_integer_sigma_is_accepted_from_params() -> None:
    assert LognormalFamily().from_params({"median": Y(8), "sigma": 1}) == Lognormal(Y(8), 1.0)


def test_family_name_and_protocols() -> None:
    assert Lognormal(Y(8), 0.4).family == "lognormal" == LognormalFamily().name
    assert isinstance(Lognormal(Y(8), 0.4), Distribution)
    assert isinstance(LognormalFamily(), DistributionFamily)
    registry = FamilyRegistry([LognormalFamily()])
    assert "lognormal" in registry


def test_cdf_is_half_at_the_median_and_zero_for_no_time() -> None:
    ln = Lognormal(Y(8), 0.4)
    assert ln.cdf(Y(8)) == pytest.approx(0.5)
    assert ln.cdf(Duration(Decimal(0))) == 0.0
    assert ln.cdf(Duration(Decimal(-5))) == 0.0


def test_cdf_matches_a_known_value() -> None:
    # One sigma above the median in log space is the 84.13% point of a normal.
    ln = Lognormal(Y(8), 0.5)
    assert ln.cdf(Duration(Y(8).days * Decimal(math.exp(0.5)))) == pytest.approx(
        0.8413447, abs=1e-6
    )


def test_cdf_rises_with_x() -> None:
    ln = Lognormal(Y(8), 0.4)
    values = [ln.cdf(Y(n)) for n in (1, 4, 8, 16, 40)]
    assert values == sorted(values)
    assert 0.0 < values[0] < values[-1] < 1.0


def test_cdf_rejects_another_kind_of_value() -> None:
    with pytest.raises(TypeError, match="Duration"):
        Lognormal(Y(8), 0.4).cdf(Rate("0.02"))  # type: ignore[arg-type]


@pytest.mark.parametrize("sigma", [0.0, -1.0, math.inf, math.nan])
def test_bad_sigma_is_refused(sigma: float) -> None:
    with pytest.raises(ValueError, match="sigma"):
        Lognormal(Y(8), sigma)


@pytest.mark.parametrize(
    "days",
    [
        Decimal(0),
        Decimal(-1),
        Decimal("Infinity"),
        Decimal("NaN"),
        Decimal("1e-400"),
        Decimal("1e400"),
    ],
)
def test_bad_median_is_refused(days: Decimal) -> None:
    with pytest.raises(ValueError, match="median"):
        Lognormal(Duration(days), 0.4)


def test_wrong_types_are_refused() -> None:
    with pytest.raises(TypeError):
        Lognormal(Rate("0.1"), 0.4)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        Lognormal(Y(8), True)
    with pytest.raises(TypeError):
        Lognormal(Y(8), "0.4")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"median": Y(8)},
        {"median": Y(8), "sigma": 0.4, "extra": 1.0},
        {"scale": Y(8), "sigma": 1},
    ],
)
def test_from_params_needs_exactly_median_and_sigma(params: dict[str, float | Duration]) -> None:
    with pytest.raises(ValueError, match="median"):
        LognormalFamily().from_params(params)


def test_from_params_checks_the_types() -> None:
    with pytest.raises(ValueError, match="Duration"):
        LognormalFamily().from_params({"median": 8.0, "sigma": 0.4})
    with pytest.raises(ValueError, match="number"):
        LognormalFamily().from_params({"median": Y(8), "sigma": Y(1)})
    with pytest.raises(ValueError, match="number"):
        LognormalFamily().from_params({"median": Y(8), "sigma": True})
    with pytest.raises(ValueError, match="sigma"):
        LognormalFamily().from_params({"median": Y(8), "sigma": -1.0})


def _quantiles_of(ln: Lognormal) -> Quantiles[Duration]:
    z = NormalDist().inv_cdf(0.9)
    m = float(ln.median.days)
    return Quantiles(
        Duration(Decimal(m * math.exp(-z * ln.sigma))),
        ln.median,
        Duration(Decimal(m * math.exp(z * ln.sigma))),
    )


@pytest.mark.parametrize(("median", "sigma"), [(8, 0.4), (3, 0.15), (25, 0.9)])
def test_fit_recovers_known_parameters_from_exact_quantiles(median: int, sigma: float) -> None:
    truth = Lognormal(Y(median), sigma)
    fit = LognormalFamily().fit_quantiles(_quantiles_of(truth))
    assert fit is not None
    assert isinstance(fit.distribution, Lognormal)
    assert fit.distribution.median == truth.median
    assert fit.distribution.sigma == pytest.approx(sigma, rel=1e-9)
    assert fit.misfit == pytest.approx(0.0, abs=1e-9)


def test_fit_misfit_is_large_for_quantiles_a_lognormal_cannot_match() -> None:
    # P50 sits near P10: the middle is far from the geometric middle of P10 and P90.
    skewed = Quantiles(Y(4), Y(5), Y(20))
    fit = LognormalFamily().fit_quantiles(skewed)
    assert fit is not None
    d = fit.distribution
    assert isinstance(d, Lognormal)
    assert d.cdf(skewed.p50) == pytest.approx(0.5)
    # The fitted P10 and P90 are each off by exactly the misfit, relative to the given ones.
    assert fit.misfit == pytest.approx(_gap(d, skewed))
    assert fit.misfit > 0.3


def _gap(d: Lognormal, q: Quantiles[Duration]) -> float:
    z = NormalDist().inv_cdf(0.9)
    fitted10 = float(d.median.days) * math.exp(-z * d.sigma)
    fitted90 = float(d.median.days) * math.exp(z * d.sigma)
    gap10 = abs(fitted10 - float(q.p10.days)) / float(q.p10.days)
    gap90 = abs(fitted90 - float(q.p90.days)) / float(q.p90.days)
    assert gap10 == pytest.approx(gap90)
    return gap10


def test_fit_misfit_is_the_relative_gap_of_the_fitted_tails() -> None:
    # (10, 50, 1000) days: P50 is far below the geometric middle (100), so the fitted
    # P10 and P90 are each 50% away from the given ones, not 100%.
    q = Quantiles(Duration(Decimal(10)), Duration(Decimal(50)), Duration(Decimal(1000)))
    fit = LognormalFamily().fit_quantiles(q)
    assert fit is not None
    assert fit.misfit == pytest.approx(0.5)
    assert isinstance(fit.distribution, Lognormal)
    assert _gap(fit.distribution, q) == pytest.approx(0.5)
    # And above the geometric middle: (10, 500, 1000) checked the same way.
    q2 = Quantiles(Duration(Decimal(10)), Duration(Decimal(500)), Duration(Decimal(1000)))
    fit2 = LognormalFamily().fit_quantiles(q2)
    assert fit2 is not None
    assert isinstance(fit2.distribution, Lognormal)
    assert fit2.misfit == pytest.approx(_gap(fit2.distribution, q2))


def test_fit_misfit_is_symmetric_in_its_direction() -> None:
    low = LognormalFamily().fit_quantiles(Quantiles(Y(4), Y(5), Y(20)))
    high = LognormalFamily().fit_quantiles(Quantiles(Y(4), Y(19), Y(20)))
    assert low is not None and high is not None
    assert low.misfit > 0 and high.misfit > 0


@pytest.mark.parametrize(
    "quantiles",
    [
        Quantiles(Y(5), Y(5), Y(9)),  # P10 at P50
        Quantiles(Y(6), Y(5), Y(9)),  # P10 above P50
        Quantiles(Y(4), Y(9), Y(9)),  # P50 at P90
        Quantiles(Y(4), Y(9), Y(5)),  # P90 below P50
        Quantiles(Duration(Decimal(0)), Y(5), Y(9)),  # no time at all
        Quantiles(Duration(Decimal(-1)), Y(5), Y(9)),
    ],
)
def test_fit_refuses_quantiles_out_of_order(quantiles: Quantiles[Duration]) -> None:
    with pytest.raises(ValueError, match="P10 < P50 < P90"):
        LognormalFamily().fit_quantiles(quantiles)


@pytest.mark.parametrize(
    "bad", [Decimal("NaN"), Decimal("Infinity"), Decimal("1e-400"), Decimal("1e400")]
)
@pytest.mark.parametrize("slot", [0, 1, 2])
def test_fit_refuses_quantiles_that_are_not_usable_numbers(bad: Decimal, slot: int) -> None:
    days = [Decimal(10), Decimal(50), Decimal(1000)]
    days[slot] = bad
    q = Quantiles(*(Duration(d) for d in days))
    with pytest.raises(ValueError, match="P10 < P50 < P90"):
        LognormalFamily().fit_quantiles(q)


@pytest.mark.parametrize(
    ("days", "expected"),
    [
        (Decimal("1e-400"), 0.0),
        (Decimal("-Infinity"), 0.0),
        (Decimal("1e400"), 1.0),
        (Decimal("Infinity"), 1.0),
    ],
)
def test_cdf_at_the_extremes_of_float_range(days: Decimal, expected: float) -> None:
    assert Lognormal(Y(8), 0.4).cdf(Duration(days)) == expected


def test_cdf_refuses_not_a_number() -> None:
    with pytest.raises(ValueError, match="cdf"):
        Lognormal(Y(8), 0.4).cdf(Duration(Decimal("NaN")))
