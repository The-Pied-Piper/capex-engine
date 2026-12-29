from collections.abc import Mapping
from dataclasses import FrozenInstanceError
from datetime import date
from decimal import Decimal

import pytest

from capex_engine.base.values import Currency, Money
from capex_engine.forecast.domain.forecast import PeriodDistribution, ReserveForecast

USD = Currency("USD")


def usd(amount: str | int) -> Money:
    return Money(Decimal(amount), USD)


def close(money: Money, amount: int) -> bool:
    return abs(money.amount - amount) < Decimal("1e-9")


def make(table: list[tuple[float, int]] | None = None) -> PeriodDistribution:
    points = table or [(0.0, 0), (0.5, 100), (0.9, 300), (1.0, 1000)]
    return PeriodDistribution(
        start=date(2027, 1, 1),
        end=date(2027, 12, 31),
        table=tuple((p, usd(a)) for p, a in points),
        expected=usd(200),
        drivers={"truck": usd(150), "trailer": usd(50)},
    )


def test_quantile_interpolates_between_points() -> None:
    d = make()
    assert d.quantile(0.0) == usd(0)
    assert close(d.quantile(0.25), 50)
    assert d.quantile(0.5) == usd(100)
    assert close(d.quantile(0.7), 200)
    assert d.quantile(1.0) == usd(1000)


def test_cdf_interpolates_and_clamps() -> None:
    d = make()
    assert d.cdf(usd(-5)) == 0.0
    assert d.cdf(usd(50)) == pytest.approx(0.25)
    assert d.cdf(usd(200)) == pytest.approx(0.7)
    assert d.cdf(usd(5000)) == 1.0


@pytest.mark.parametrize("p", [-0.1, 1.0000001, float("nan")])
def test_quantile_rejects_p_outside_0_to_1(p: float) -> None:
    with pytest.raises(ValueError, match="between 0 and 1"):
        make().quantile(p)


def test_quantile_and_cdf_are_monotone_and_inverse() -> None:
    d = make()
    ps = [i / 200 for i in range(201)]
    qs = [d.quantile(p) for p in ps]
    assert qs == sorted(qs)
    assert [d.cdf(q) for q in qs] == sorted(d.cdf(q) for q in qs)
    for p, q in zip(ps, qs, strict=True):
        assert d.cdf(q) == pytest.approx(p, abs=1e-9)


def test_a_certain_spend_has_a_jump() -> None:
    d = make([(0.0, 500), (1.0, 500)])
    assert d.quantile(0.3) == usd(500)
    assert d.cdf(usd(499)) == 0.0
    assert d.cdf(usd(500)) == 1.0


def test_a_flat_probability_stretch_is_a_gap() -> None:
    d = make([(0.0, 0), (0.5, 10), (0.5, 90), (1.0, 100)])
    assert d.quantile(0.5) == usd(10)
    assert close(d.quantile(0.6), 92)
    assert d.cdf(usd(50)) == pytest.approx(0.5)


def test_cdf_rejects_another_currency() -> None:
    with pytest.raises(ValueError, match="currencies"):
        make().cdf(Money(Decimal(1), Currency("EUR")))


@pytest.mark.parametrize(
    "table",
    [
        [(0.0, 0)],
        [(0.1, 0), (1.0, 10)],
        [(0.0, 0), (0.9, 10)],
        [(0.0, 0), (0.6, 10), (0.5, 20), (1.0, 30)],
        [(0.0, 0), (0.5, 20), (1.0, 10)],
    ],
)
def test_malformed_tables_are_rejected(table: list[tuple[float, int]]) -> None:
    with pytest.raises(ValueError):
        make(table)


def test_table_must_share_one_currency() -> None:
    eur = Money(Decimal(1), Currency("EUR"))
    with pytest.raises(ValueError, match="currency"):
        PeriodDistribution(
            date(2027, 1, 1), date(2027, 12, 31), ((0.0, usd(0)), (1.0, eur)), usd(0), {}
        )


def test_drivers_and_expected_are_money_and_read_only() -> None:
    d = make()
    assert isinstance(d.expected, Money)
    assert all(isinstance(m, Money) for m in d.drivers.values())
    with pytest.raises(TypeError):
        d.drivers["x"] = usd(1)  # type: ignore[index]
    with pytest.raises(FrozenInstanceError):
        d.expected = usd(1)  # type: ignore[misc]


def test_no_field_can_hold_a_numpy_object() -> None:
    forecast = ReserveForecast(per_period=(make(),), cumulative=(make(),))
    plain = (float, Decimal, date, str, Currency, Money, PeriodDistribution)

    def check(value: object) -> None:
        if isinstance(value, tuple):
            for item in value:
                check(item)
        elif isinstance(value, Mapping):
            for k, v in value.items():
                check(k)
                check(v)
        elif isinstance(value, ReserveForecast):
            check(value.per_period)
            check(value.cumulative)
        elif isinstance(value, PeriodDistribution):
            check((value.start, value.end, value.table, value.expected, value.drivers))
        elif isinstance(value, Money):
            check((value.amount, value.currency))
        else:
            assert type(value) in plain, f"unexpected {type(value)}"

    check(forecast)
