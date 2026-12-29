from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest

from capex_engine.adapters.forecast.driver.distribution_adapter import DistributionAdapter
from capex_engine.api import dto
from capex_engine.base.distribution import Distribution, Param
from capex_engine.base.lookup import build_distribution, family_names, family_values
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.composition.forecast_factory import build_distribution_catalog
from capex_engine.forecast.domain.figures import Quantiles
from tests.adapters.forecast.driver import support

USD = Currency("USD")
YEARS = Duration.from_years


def adapter() -> DistributionAdapter:
    return DistributionAdapter(build_distribution_catalog())


def weibull(**changes: Any) -> dto.DistributionDto:
    built: Distribution[Duration] = build_distribution("weibull", {"shape": 3.0, "scale": YEARS(8)})
    return replace(support.distribution(built), **changes)


def test_the_families_and_their_values_are_the_lookups() -> None:
    a = adapter()
    assert a.families() == family_names()
    for family in family_names():
        assert a.values_of(family) == tuple(
            dto.ValueSpecDto(s.name, tuple(k.value for k in s.kinds), s.required)
            for s in family_values(family)
        )
    assert a.values_of("weibull")[2] == dto.ValueSpecDto("delay", ("duration",), False)
    assert a.values_of("dirac")[0].kinds == ("duration", "money", "rate")


def test_an_unknown_family_is_invalid_request_naming_family() -> None:
    with pytest.raises(dto.InvalidRequestError, match="unknown family 'gamma'") as error:
        adapter().values_of("gamma")
    assert error.value.field == "family"
    with pytest.raises(dto.InvalidRequestError) as check:
        adapter().check(weibull(family="gamma"))
    assert check.value.field == "family"
    with pytest.raises(dto.InvalidRequestError) as fit:
        adapter().fit("gamma", figures(YEARS(4), YEARS(6), YEARS(9)))
    assert fit.value.field == "family"


def figures(p10: Param, p50: Param, p90: Param) -> dto.QuantilesDto:
    return dto.QuantilesDto(support.value(p10), support.value(p50), support.value(p90))


SAMPLES: list[tuple[str, dict[str, Param]]] = [
    ("weibull", {"shape": 3.0, "scale": YEARS(8)}),
    ("weibull", {"shape": 3.0, "scale": YEARS(8), "delay": YEARS(1)}),
    ("weibull", {"shape": 0.0, "scale": YEARS(8)}),
    ("weibull", {"shape": 3.0, "scale": YEARS(0)}),
    ("weibull", {"shape": 3.0, "scale": YEARS(8), "delay": YEARS(-1)}),
    ("weibull", {"shape": 3.0}),
    ("weibull", {"shape": 3.0, "scale": YEARS(8), "bogus": 1.0}),
    ("weibull", {"shape": YEARS(1), "scale": YEARS(8)}),
    ("weibull", {"shape": 10.0**308, "scale": YEARS(8)}),
    ("lognormal", {"median": YEARS(8), "sigma": 0.4}),
    ("lognormal", {"median": YEARS(8), "sigma": -1.0}),
    ("lognormal", {"median": YEARS(8)}),
    ("dirac", {"value": Rate("0.02")}),
    ("dirac", {"value": Money(Decimal("12.34"), USD)}),
    ("dirac", {"value": Duration(Decimal("NaN"))}),
    ("dirac", {"value": 3.0}),
    ("dirac", {}),
]


@pytest.mark.parametrize(("family", "values"), SAMPLES)
def test_it_accepts_and_rejects_the_same_values_as_the_lookup(
    family: str, values: dict[str, Param]
) -> None:
    given = dto.DistributionDto(
        family, tuple(dto.NamedValueDto(n, support.value(v)) for n, v in values.items())
    )
    try:
        built: Distribution[Duration] = build_distribution(family, values)
    except (ValueError, TypeError):
        built_ok = False
    else:
        built_ok = True
    if built_ok:
        adapter().check(given)
        written = adapter().write_out(given)
        assert written.family == family
        assert written == support.distribution(built)
        # what is written out is accepted again and gives the same distribution
        again = adapter().write_out(written)
        assert again == written
    else:
        with pytest.raises(dto.InvalidRequestError) as error:
            adapter().check(given)
        assert error.value.field.startswith("values")
        with pytest.raises(dto.InvalidRequestError):
            adapter().write_out(given)


def test_write_out_fills_in_the_optional_values_the_family_has() -> None:
    short = weibull()
    assert [v.name for v in short.values] == ["shape", "scale", "delay"]
    only_required = replace(short, values=short.values[:2])
    written = adapter().write_out(only_required)
    assert [v.name for v in written.values] == ["shape", "scale", "delay"]
    assert written.values[2].value == dto.ValueDto("duration", text="0")


def test_a_currency_that_is_not_supported_names_the_currency_field() -> None:
    bad = dto.DistributionDto(
        "dirac",
        (dto.NamedValueDto("value", dto.ValueDto("money", text="500", currency="XXX")),),
    )
    with pytest.raises(dto.InvalidRequestError) as error:
        adapter().check(bad)
    assert error.value.field == "values[0].value.currency"


def test_a_field_that_a_kind_does_not_use_is_refused() -> None:
    bad = weibull()
    values = (replace(bad.values[0], value=dto.ValueDto("number", 3.0, text="3")), *bad.values[1:])
    with pytest.raises(dto.InvalidRequestError) as error:
        adapter().check(replace(bad, values=values))
    assert error.value.field == "values[0].value.text"


def test_an_invalid_value_names_its_field() -> None:
    cases: list[tuple[Callable[[dto.DistributionDto], dto.DistributionDto], str]] = [
        (
            lambda d: replace(
                d, values=(replace(d.values[0], value=dto.ValueDto("year", 1.0)), *d.values[1:])
            ),
            "values[0].value.kind",
        ),
        (
            lambda d: replace(
                d, values=(d.values[0], replace(d.values[1], value=dto.ValueDto("duration")))
            ),
            "values[1].value.text",
        ),
        (
            lambda d: replace(
                d,
                values=(
                    d.values[0],
                    replace(d.values[1], value=dto.ValueDto("duration", text="soon")),
                ),
            ),
            "values[1].value.text",
        ),
        (
            lambda d: replace(
                d, values=(replace(d.values[0], value=dto.ValueDto("number", True)), *d.values[1:])
            ),
            "values[0].value.number",
        ),
        (lambda d: replace(d, values=(*d.values, d.values[0])), "values[3].name"),
    ]
    for change, field in cases:
        with pytest.raises(dto.InvalidRequestError) as error:
            adapter().check(change(weibull()))
        assert error.value.field == field, field


def test_fit_is_the_ports_fit_written_out() -> None:
    catalog = build_distribution_catalog()
    q = Quantiles(YEARS(4), YEARS(6), YEARS(9))
    fitted = adapter().fit("weibull", figures(q.p10, q.p50, q.p90))
    assert fitted is not None
    expected = catalog.fit("weibull", q)
    assert expected is not None
    assert fitted == dto.FitDto(support.distribution(expected.distribution), expected.misfit)
    assert fitted.misfit <= 0.05
    assert fitted.distribution.family == "weibull"


def test_a_family_that_cannot_be_fitted_gives_none() -> None:
    assert adapter().fit("dirac", figures(YEARS(4), YEARS(6), YEARS(9))) is None
    assert adapter().fit("dirac", figures(Rate("0.01"), Rate("0.02"), Rate("0.03"))) is None


def test_figures_that_cannot_be_fitted_are_invalid_request_naming_figures() -> None:
    for bad in (
        figures(YEARS(6), YEARS(4), YEARS(9)),  # out of order
        figures(YEARS(4), Money(Decimal(5), USD), YEARS(9)),  # mixed kinds
        figures(Money(Decimal(5), USD), Money(Decimal(5), USD), Money(Decimal(5), USD)),
        figures(3.0, 4.0, 5.0),  # plain numbers
    ):
        with pytest.raises(dto.InvalidRequestError) as error:
            adapter().fit("weibull", bad)
        assert error.value.field == "figures"
    with pytest.raises(dto.InvalidRequestError) as part:
        adapter().fit(
            "weibull",
            dto.QuantilesDto(
                support.value(YEARS(4)), dto.ValueDto("duration", text="x"), support.value(YEARS(9))
            ),
        )
    assert part.value.field == "figures.p50.text"


def test_a_field_of_the_wrong_type_is_named_not_a_python_error() -> None:
    bad: list[tuple[Any, str]] = [
        (replace(weibull(), values=None), "values"),  # type: ignore[arg-type]
        (replace(weibull(), values=(dto.NamedValueDto("shape", None),)), "values[0].value"),  # type: ignore[arg-type]
        (replace(weibull(), family=None), "family"),  # type: ignore[arg-type]
        (None, "distribution"),
    ]
    for given, field in bad:
        with pytest.raises(dto.InvalidRequestError) as raised:
            adapter().check(given)
        assert raised.value.field == field
    with pytest.raises(dto.InvalidRequestError) as raised:
        adapter().fit("weibull", dto.QuantilesDto(None, None, None))  # type: ignore[arg-type]
    assert raised.value.field == "figures.p10"
    with pytest.raises(dto.InvalidRequestError) as raised:
        adapter().fit("weibull", None)  # type: ignore[arg-type]
    assert raised.value.field == "figures"
    for call in (adapter().values_of, lambda f: adapter().fit(f, support_figures())):
        with pytest.raises(dto.InvalidRequestError) as raised:
            call([])  # type: ignore[arg-type]
        assert raised.value.field == "family"


def support_figures() -> dto.QuantilesDto:
    return figures(YEARS(4), YEARS(6), YEARS(9))
