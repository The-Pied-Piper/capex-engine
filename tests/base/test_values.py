from dataclasses import FrozenInstanceError
from decimal import Decimal

import pytest

from capex_engine.domain.model import DAYS_PER_YEAR, Currency, Duration, Money, Rate

USD = Currency("USD")


def usd(amount: str) -> Money:
    return Money(Decimal(amount), USD)


def test_money_adds_and_subtracts_in_one_currency() -> None:
    assert usd("1.25") + usd("2.50") == usd("3.75")
    assert usd("5") - usd("1.5") == usd("3.5")
    assert -usd("2") == usd("-2")


def test_money_scales_by_a_number() -> None:
    assert usd("2.5") * 3 == usd("7.5")
    assert Decimal("0.5") * usd("10") == usd("5")
    assert usd("10") / 4 == usd("2.5")


def test_money_rejects_mixing_currencies() -> None:
    eur = Money(Decimal(1), Currency("EUR"))
    with pytest.raises(ValueError, match="USD and EUR|USD.*EUR"):
        usd("1") + eur
    with pytest.raises(ValueError):
        usd("1") - eur
    with pytest.raises(ValueError):
        _ = usd("1") < eur
    assert usd("1") != eur  # equality is allowed and is simply False


def test_money_compares_in_one_currency() -> None:
    assert usd("1") < usd("2")
    assert usd("2") <= usd("2")
    assert usd("3") > usd("2")
    assert usd("2") >= usd("2")


def test_money_refuses_to_multiply_by_money_or_compare_with_a_number() -> None:
    with pytest.raises(TypeError):
        usd("2") * usd("3")  # type: ignore[operator]
    with pytest.raises(TypeError):
        _ = usd("2") < 3  # type: ignore[operator]


@pytest.mark.parametrize("code", ["USD", "CAD", "EUR", "GBP", "AUD", "CHF", "JPY", "CNY"])
def test_currency_accepts_each_supported_code(code: str) -> None:
    assert str(Currency(code)) == code


@pytest.mark.parametrize("code", ["usd", "US", "USDX", "U$D", "XYZ", "CNH", "XAU", "TRY", ""])
def test_currency_rejects_an_unsupported_code(code: str) -> None:
    with pytest.raises(ValueError, match="unsupported currency"):
        Currency(code)


def test_supported_currencies_are_read_only() -> None:
    assert set(Currency.SUPPORTED) == {"USD", "CAD", "EUR", "GBP", "AUD", "CHF", "JPY", "CNY"}
    with pytest.raises(TypeError):
        Currency.SUPPORTED["XYZ"] = 2  # type: ignore[index]


def test_currency_knows_its_decimal_places() -> None:
    assert Currency("USD").decimals == 2
    assert Currency("JPY").decimals == 0


def test_currencies_with_the_same_code_are_equal() -> None:
    assert Currency("USD") == Currency("USD")
    assert Currency("USD") != Currency("EUR")


def test_money_rounds_to_cents_only_when_asked() -> None:
    third = usd("10") / 3
    assert third.amount == Decimal(10) / 3  # full precision kept
    assert (third * 3).amount == Decimal(10) / 3 * 3
    assert third.rounded() == usd("3.33")
    assert usd("0.125").rounded() == usd("0.12")  # half to even
    assert usd("0.135").rounded() == usd("0.14")
    assert usd("-0.125").rounded() == usd("-0.12")


def test_money_rounds_to_the_currencys_own_decimals() -> None:
    yen = Money(Decimal("1234.567"), Currency("JPY"))
    assert yen.rounded() == Money(Decimal(1235), Currency("JPY"))
    assert Money(Decimal("0.5"), Currency("JPY")).rounded().amount == Decimal(0)  # half to even


def test_money_is_immutable() -> None:
    with pytest.raises(FrozenInstanceError):
        usd("1").amount = Decimal(2)  # type: ignore[misc]


def test_rate_is_a_decimal() -> None:
    rate = Rate("0.02")
    assert isinstance(rate, Decimal)
    assert rate == Decimal("0.02")
    assert Decimal(100) * rate == Decimal(2)


def test_duration_holds_days() -> None:
    assert Duration(Decimal(30)).days == Decimal(30)


def test_duration_converts_to_and_from_years() -> None:
    seven = Duration.from_years(Decimal("7.0"))
    assert seven.days == Decimal("7.0") * DAYS_PER_YEAR
    assert seven.years == Decimal("7.0")
    assert Duration.from_years(2).days == Decimal("730.5")
    assert Duration(Decimal("365.25")).years == Decimal(1)


def test_duration_is_immutable_and_comparable_by_value() -> None:
    assert Duration(Decimal(5)) == Duration(Decimal(5))
    with pytest.raises(FrozenInstanceError):
        Duration(Decimal(5)).days = Decimal(6)  # type: ignore[misc]


# ---- Plain forms ----


@pytest.mark.parametrize("amount", ["12.50", "12.5", "1234", "0.001", "-7.25", "1E+3"])
def test_money_comes_back_from_its_plain_form_with_every_digit(amount: str) -> None:
    money = Money(Decimal(amount), Currency("USD"))
    again = Money.from_plain(*money.to_plain())
    assert (again.amount, str(again.amount), again.currency) == (
        money.amount,
        str(money.amount),
        money.currency,
    )


def test_money_is_written_in_the_smallest_unit_with_its_currency_code() -> None:
    assert Money(Decimal("12.50"), Currency("USD")).to_plain() == ("1250", "USD")
    assert Money(Decimal("1200"), Currency("JPY")).to_plain() == ("1200", "JPY")
    assert Money.from_plain("1250", "USD") == Money(Decimal("12.50"), Currency("USD"))
    assert Money.from_plain("1250", "JPY") == Money(Decimal("1250"), Currency("JPY"))


@pytest.mark.parametrize(
    ("minor", "currency"), [("lots", "USD"), ("NaN", "USD"), ("Infinity", "USD"), ("100", "XXX")]
)
def test_money_rejects_a_plain_form_that_is_not_money(minor: str, currency: str) -> None:
    with pytest.raises(ValueError):
        Money.from_plain(minor, currency)


def test_a_duration_comes_back_from_its_plain_form() -> None:
    duration = Duration.from_years(7)
    assert duration.to_plain() == "2556.75"
    assert Duration.from_plain(duration.to_plain()) == duration
    assert str(Duration.from_plain("30.50").days) == "30.50"


@pytest.mark.parametrize("days", ["soon", "NaN", "Infinity", "-Infinity", ""])
def test_a_duration_rejects_a_plain_form_that_is_not_a_finite_number(days: str) -> None:
    with pytest.raises(ValueError):
        Duration.from_plain(days)


def test_a_rate_is_a_plain_number() -> None:
    assert Rate("0.02").to_plain() == 0.02
    assert Rate.from_plain(0.02) == Rate("0.02")
    assert isinstance(Rate.from_plain(0.02), Rate)
    assert Rate.from_plain(1) == Rate("1")


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_a_rate_rejects_a_plain_number_that_is_not_finite(value: float) -> None:
    with pytest.raises(ValueError):
        Rate.from_plain(value)


@pytest.mark.parametrize("value", [True, "0.02", None])
def test_a_rate_rejects_a_plain_form_that_is_not_a_number(value: object) -> None:
    with pytest.raises(TypeError):
        Rate.from_plain(value)  # type: ignore[arg-type]


def test_money_keeps_more_digits_than_the_decimal_context_holds() -> None:
    amount = "1" + "0" * 40 + ".123456789012345678901234567890"
    again = Money.from_plain(*usd(amount).to_plain())
    assert str(again.amount) == amount


@pytest.mark.parametrize("minor", ["1e999999999999999999", "-1e999999999999999999", "1e400"])
def test_money_rejects_an_amount_out_of_range(minor: str) -> None:
    with pytest.raises(ValueError):
        Money.from_plain(minor, "USD")


def test_a_duration_rejects_days_no_float_can_hold() -> None:
    with pytest.raises(ValueError):
        Duration.from_plain("1e400")
