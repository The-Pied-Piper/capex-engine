"""The preset adapter: the engine's inbound adapter for browsing presets.

It lists the packs and their presets as dataclasses, and turns a preset into an `EventEntry`
that can go straight into a `ForecastRequest`. It copies and decides nothing.
"""

from __future__ import annotations

from capex_engine.api.dto import (
    DistributionDto,
    EstimateDto,
    EventEntry,
    FittedFromDto,
    InvalidRequestError,
    NamedValueDto,
    OriginDto,
    PackDto,
    PresetDto,
    QuantilesDto,
    SourceDto,
    ValueDto,
)
from capex_engine.base.distribution import Distribution, Param, kind_of
from capex_engine.base.kinds import Kind
from capex_engine.base.values import Duration, Money, Rate
from capex_engine.forecast.application.ports.driver.presets import Presets
from capex_engine.forecast.domain.events import PresetOrigin, Source
from capex_engine.forecast.domain.figures import FittedFrom
from capex_engine.forecast.domain.presets import PackInfo, Preset


class PresetAdapter:
    """Browses the presets of the packs through the driver port for browsing presets."""

    def __init__(self, presets: Presets) -> None:
        self._presets = presets

    def packs(self) -> tuple[PackDto, ...]:
        """The packs on offer."""
        return tuple(_pack(info) for info in self._presets.packs())

    def presets(self, pack: str) -> tuple[PresetDto, ...]:
        """The presets of the pack with this name.

        Raises `InvalidRequestError` naming `pack` if there is no such pack.
        """
        try:
            found = self._presets.presets(pack)
        except LookupError as error:
            raise InvalidRequestError("pack", str(error)) from error
        return tuple(_preset(preset) for preset in found)

    def event_entry(self, preset_id: str) -> EventEntry:
        """An `EventEntry` with the preset's values. Its `id` is the preset id, and the current
        age and quantity are not given. It does not carry the preset's origin: a request does not.

        Raises `InvalidRequestError` naming `preset_id` if no pack, or more than one, has it.
        """
        try:
            draft = self._presets.event_from(preset_id)
        except (LookupError, ValueError) as error:
            raise InvalidRequestError("preset_id", str(error)) from error
        return EventEntry(
            id=draft.id,
            name=draft.name,
            lifetime=_distribution(draft.lifetime),
            cost=_distribution(draft.cost),
            cost_as_of=draft.cost_as_of,
            current_age=None if draft.current_age is None else _distribution(draft.current_age),
            quantity=draft.quantity,
            renewal=None if draft.renewal is None else draft.renewal.value,
            category=draft.category,
        )


def _pack(info: PackInfo) -> PackDto:
    return PackDto(info.name, info.version)


def _preset(preset: Preset) -> PresetDto:
    return PresetDto(
        id=preset.id,
        name=preset.name,
        lifetime=_distribution(preset.lifetime),
        cost=_distribution(preset.cost),
        cost_as_of=preset.cost_as_of,
        renewal=preset.renewal.value,
        origin=_origin(preset.origin),
        category=preset.category,
    )


def _distribution(distribution: Distribution[Duration] | Distribution[Money]) -> DistributionDto:
    return DistributionDto(
        distribution.family,
        tuple(NamedValueDto(name, _value(value)) for name, value in distribution.params().items()),
    )


def _value(value: Param) -> ValueDto:
    kind = kind_of(value)
    if isinstance(value, Duration):
        return ValueDto(kind.value, text=value.to_plain())
    if isinstance(value, Money):
        minor, currency = value.to_plain()
        return ValueDto(kind.value, text=minor, currency=currency)
    if isinstance(value, Rate):
        return ValueDto(Kind.RATE.value, number=value.to_plain())
    return ValueDto(Kind.NUMBER.value, number=float(value))


def _figures(figures: FittedFrom) -> QuantilesDto:
    return QuantilesDto(_value(figures.p10), _value(figures.p50), _value(figures.p90))


def _origin(origin: PresetOrigin) -> OriginDto:
    return OriginDto(
        preset_id=origin.preset_id,
        fitted_from=tuple(
            FittedFromDto(assumption, _figures(figures))
            for assumption, figures in origin.fitted_from.items()
        ),
        sources=tuple(_source(source) for source in origin.sources),
        estimates=tuple(EstimateDto(name, note) for name, note in origin.estimates.items()),
    )


def _source(source: Source) -> SourceDto:
    return SourceDto(source.title, source.url, source.retrieved, source.covers)
