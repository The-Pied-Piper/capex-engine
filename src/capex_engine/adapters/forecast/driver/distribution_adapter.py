"""The distribution adapter: the engine's inbound adapter for describing distributions.

It lists the families and the values each needs, checks named values, writes a distribution out
and fits one to figures, all by asking the driver port for describing distributions. It builds
nothing itself: a distribution that its family rejects is the port's to refuse.
"""

from __future__ import annotations

from typing import Never

from capex_engine.api.dto import (
    DistributionDto,
    FitDto,
    InvalidRequestError,
    NamedValueDto,
    QuantilesDto,
    ValueDto,
    ValueSpecDto,
)
from capex_engine.base.distribution import Distribution, Param, kind_of
from capex_engine.base.kinds import Kind
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.forecast.application.ports.driver.distributions import Distributions
from capex_engine.forecast.domain.figures import Fit, Quantiles


class DistributionAdapter:
    """Describes the distribution families through the driver port for distributions."""

    def __init__(self, distributions: Distributions) -> None:
        self._distributions = distributions

    def families(self) -> tuple[str, ...]:
        """The name of every family, sorted."""
        return self._distributions.families()

    def values_of(self, family: str) -> tuple[ValueSpecDto, ...]:
        """The named values `family` takes, with their kinds and whether each is needed.

        Raises `InvalidRequestError` naming `family` if there is no such family.
        """
        _text("family", family)
        try:
            specs = self._distributions.values_of(family)
        except ValueError as error:
            raise InvalidRequestError("family", str(error)) from error
        return tuple(
            ValueSpecDto(spec.name, tuple(kind.value for kind in spec.kinds), spec.required)
            for spec in specs
        )

    def check(self, distribution: DistributionDto) -> None:
        """Does nothing if the family takes these values, otherwise raises `InvalidRequestError`
        naming `family` or `values`."""
        self._build(distribution)

    def write_out(self, distribution: DistributionDto) -> DistributionDto:
        """The distribution as its family writes it: every value it has, named, in plain form.

        Raises `InvalidRequestError` as `check` does.
        """
        return self._written(self._build(distribution))

    def fit(self, family: str, figures: QuantilesDto) -> FitDto | None:
        """The distribution of `family` fitted to the figures, or `None` if the family cannot be
        fitted (a single value).

        Raises `InvalidRequestError` naming `family` for no such family, or `figures` for figures
        that cannot be fitted.
        """
        _text("family", family)
        if family not in self._distributions.families():
            self.values_of(family)  # raises for the unknown family, with its message
        _is("figures", figures, QuantilesDto)
        p10, p50, p90 = (
            _param(f"figures.{name}", getattr(figures, name)) for name in ("p10", "p50", "p90")
        )
        try:
            if (
                isinstance(p10, Duration)
                and isinstance(p50, Duration)
                and isinstance(p90, Duration)
            ):
                return self._fitted(self._distributions.fit(family, Quantiles(p10, p50, p90)))
            if isinstance(p10, Money) and isinstance(p50, Money) and isinstance(p90, Money):
                return self._fitted(self._distributions.fit(family, Quantiles(p10, p50, p90)))
            if isinstance(p10, Rate) and isinstance(p50, Rate) and isinstance(p90, Rate):
                return self._fitted(self._distributions.fit(family, Quantiles(p10, p50, p90)))
        except ValueError as error:
            raise InvalidRequestError("figures", str(error)) from error
        raise InvalidRequestError(
            "figures", "p10, p50 and p90 must all be a duration, money or a rate"
        )

    def _fitted[T](self, fit: Fit[Distribution[T]] | None) -> FitDto | None:
        if fit is None:
            return None
        return FitDto(self._written(fit.distribution), fit.misfit)

    def _written(self, distribution: Distribution[Never]) -> DistributionDto:
        written = self._distributions.write_out(distribution)
        return DistributionDto(
            written.family,
            tuple(NamedValueDto(name, _value_dto(value)) for name, value in written.values.items()),
        )

    def _build(self, distribution: DistributionDto) -> Distribution[Never]:
        try:
            return self._build_checked(distribution)
        except (AttributeError, TypeError) as error:
            raise _malformed(error) from error

    def _build_checked(self, distribution: DistributionDto) -> Distribution[Never]:
        _is("distribution", distribution, DistributionDto)
        _text("family", distribution.family)
        values: dict[str, Param] = {}
        if not isinstance(distribution.values, tuple | list):
            raise InvalidRequestError("values", "must be a tuple")
        for i, item in enumerate(distribution.values):
            _is(f"values[{i}]", item, NamedValueDto)
            _text(f"values[{i}].name", item.name)
            if item.name in values:
                raise InvalidRequestError(f"values[{i}].name", f"{item.name!r} is given twice")
            values[item.name] = _param(f"values[{i}].value", item.value)
        if distribution.family not in self._distributions.families():
            self.values_of(distribution.family)  # raises for the unknown family
        try:
            return self._distributions.build(distribution.family, values)
        except (ValueError, TypeError, OverflowError) as error:
            raise InvalidRequestError("values", str(error)) from error


def _malformed(error: Exception) -> InvalidRequestError:
    """A field that is not of the type its dataclass declares, such as `None` for the values."""
    return InvalidRequestError(
        "request", f"the argument is not made of the request dataclasses: {error}"
    )


def _param(path: str, value: ValueDto) -> Param:
    """The value that `value` writes. Raises `InvalidRequestError` naming the field at fault."""
    _is(path, value, ValueDto)
    _text(f"{path}.kind", value.kind)
    kinds = {kind.value for kind in Kind}
    if value.kind not in kinds:
        raise InvalidRequestError(f"{path}.kind", f"unknown kind {value.kind!r}")
    used = _USED[value.kind]
    for name in ("number", "text", "currency"):
        if name not in used and getattr(value, name) is not None:
            raise InvalidRequestError(f"{path}.{name}", f"is not used by a {value.kind}")
    try:
        if value.kind == Kind.DURATION.value:
            return Duration.from_plain(_need(path, "text", value.text))
        if value.kind == Kind.MONEY.value:
            code = _need(path, "currency", value.currency)
            try:
                Currency(code)
            except (ValueError, TypeError) as error:
                raise InvalidRequestError(f"{path}.currency", str(error)) from error
            return Money.from_plain(_need(path, "text", value.text), code)
        number = _need(path, "number", value.number)
        if isinstance(number, bool) or not isinstance(number, int | float):
            raise InvalidRequestError(f"{path}.number", "must be a number")
        return Rate.from_plain(number) if value.kind == Kind.RATE.value else float(number)
    except (ValueError, TypeError, OverflowError) as error:
        raise InvalidRequestError(f"{path}.{_field_of(value.kind)}", str(error)) from error


_USED = {
    Kind.NUMBER.value: ("number",),
    Kind.RATE.value: ("number",),
    Kind.DURATION.value: ("text",),
    Kind.MONEY.value: ("text", "currency"),
}


def _field_of(kind: str) -> str:
    return "text" if kind in (Kind.DURATION.value, Kind.MONEY.value) else "number"


def _is[T](path: str, value: object, kind: type[T]) -> T:
    if not isinstance(value, kind):
        raise InvalidRequestError(path, f"must be a {kind.__name__}, got {type(value).__name__}")
    return value


def _text(path: str, value: object) -> None:
    if not isinstance(value, str):
        raise InvalidRequestError(path, f"must be text, got {type(value).__name__}")


def _need[T](path: str, name: str, given: T | None) -> T:
    if given is None:
        raise InvalidRequestError(f"{path}.{name}", "is needed for this kind")
    return given


def _value_dto(value: Param) -> ValueDto:
    kind = kind_of(value)
    if isinstance(value, Duration):
        return ValueDto(kind.value, text=value.to_plain())
    if isinstance(value, Money):
        minor, currency = value.to_plain()
        return ValueDto(kind.value, text=minor, currency=currency)
    if isinstance(value, Rate):
        return ValueDto(Kind.RATE.value, number=value.to_plain())
    return ValueDto(Kind.NUMBER.value, number=float(value))
