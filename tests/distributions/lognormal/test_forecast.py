import math
from decimal import Decimal
from statistics import NormalDist

import pytest

from capex_engine.base.distribution import Distribution
from capex_engine.base.families.lognormal import Lognormal
from capex_engine.base.values import Duration, Rate
from capex_engine.distributions.lognormal.forecast import LognormalFamily
from capex_engine.forecast.domain.figures import Quantiles
from capex_engine.forecast.domain.fitting import DistributionFamily, FamilyRegistry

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


def _least_squares_misfit(q: Quantiles[Duration]) -> tuple[float, float]:
    """The geometric mean and misfit by a plain least-squares line, worked independently."""
    z = NormalDist().inv_cdf(0.9)
    scores = [-z, 0.0, z]
    logs = [math.log(float(d.days)) for d in (q.p10, q.p50, q.p90)]
    mean_s, mean_x = sum(scores) / 3, sum(logs) / 3
    slope = sum((s - mean_s) * (x - mean_x) for s, x in zip(scores, logs, strict=True)) / sum(
        (s - mean_s) ** 2 for s in scores
    )
    fitted = [mean_x + slope * (s - mean_s) for s in scores]
    rms = math.sqrt(sum((f - x) ** 2 for f, x in zip(fitted, logs, strict=True)) / 3)
    return math.exp(mean_x), rms


@pytest.mark.parametrize(("median", "sigma"), [(8, 0.4), (3, 0.15), (25, 0.9)])
def test_fit_recovers_known_parameters_from_exact_quantiles(median: int, sigma: float) -> None:
    truth = Lognormal(Y(median), sigma)
    fit = LognormalFamily().fit_quantiles(_quantiles_of(truth))
    assert isinstance(fit.distribution, Lognormal)
    assert float(fit.distribution.median.days) == pytest.approx(float(truth.median.days))
    assert fit.distribution.sigma == pytest.approx(sigma, rel=1e-9)
    assert fit.misfit == pytest.approx(0.0, abs=1e-9)


def test_fit_misfit_is_large_for_quantiles_a_lognormal_cannot_match() -> None:
    # P50 sits near P10: the middle is far from the geometric middle of P10 and P90.
    fit = LognormalFamily().fit_quantiles(Quantiles(Y(4), Y(5), Y(20)))
    assert fit.misfit > 0.1


@pytest.mark.parametrize(
    "days",
    [(10, 50, 1000), (10, 500, 1000), (100, 200, 500), (1, 2, 3), (365, 3650, 7300)],
)
def test_fit_matches_a_least_squares_line_and_its_misfit(days: tuple[int, int, int]) -> None:
    q = Quantiles(*(Duration(Decimal(d)) for d in days))
    fit = LognormalFamily().fit_quantiles(q)
    median, misfit = _least_squares_misfit(q)
    assert isinstance(fit.distribution, Lognormal)
    assert float(fit.distribution.median.days) == pytest.approx(median)
    assert fit.misfit == pytest.approx(misfit)


def test_fit_misfit_value_for_a_known_case() -> None:
    # (10, 50, 1000): logs 2.3026, 3.9120, 6.9078, mean 4.3741. Worked by hand: the fitted P50
    # sits 0.4621 above the given one and the fitted tails 0.2310 below theirs, so the RMS
    # is sqrt((2 * 0.2310**2 + 0.4621**2) / 3) = 0.3268.
    q = Quantiles(Duration(Decimal(10)), Duration(Decimal(50)), Duration(Decimal(1000)))
    assert LognormalFamily().fit_quantiles(q).misfit == pytest.approx(0.3268, abs=1e-3)


def test_fit_is_symmetric_in_the_log_of_the_lifetimes() -> None:
    # Mirroring the lifetimes about their middle in log space gives the same misfit.
    low = LognormalFamily().fit_quantiles(Quantiles(Y(4), Y(5), Y(20)))
    high = LognormalFamily().fit_quantiles(Quantiles(Y(4), Y(16), Y(20)))
    assert low.misfit == pytest.approx(high.misfit)


def test_fit_refuses_quantiles_too_close_for_a_float() -> None:
    q = Quantiles(
        Duration(Decimal(1)),
        Duration(Decimal("1.0000000000000000000001")),
        Duration(Decimal("1.0000000000000000000002")),
    )
    with pytest.raises(ValueError, match="too close"):
        LognormalFamily().fit_quantiles(q)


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
