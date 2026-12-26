"""PresetCatalog: list packs and presets, and turn a preset into an editable event draft."""

from __future__ import annotations

from capex_engine.application.inputs import EventDraft
from capex_engine.application.ports import PresetSource
from capex_engine.domain.model import PackInfo, Preset


class UnknownPresetError(LookupError):
    """No pack offers a preset with this id."""

    def __init__(self, preset_id: str) -> None:
        super().__init__(f"unknown preset id: {preset_id!r}")
        self.preset_id = preset_id


class PresetCatalog:
    """The presets a caller can browse, and the drafts they turn into."""

    def __init__(self, source: PresetSource) -> None:
        self._source = source

    def packs(self) -> tuple[PackInfo, ...]:
        return self._source.packs()

    def presets(self, pack: str) -> tuple[Preset, ...]:
        return self._source.presets(pack)

    def event_from(self, preset_id: str) -> EventDraft:
        """An `EventDraft` with the preset's values and `origin` set.

        `current_age` and `quantity` stay empty for `ForecastService` to fill from `Defaults`.
        The draft's `id` is the preset id; the caller can change any field. Raises
        `UnknownPresetError` if no pack has the id and `ValueError` if more than one does.
        """
        matches = [
            preset
            for info in self._source.packs()
            for preset in self._source.presets(info.name)
            if preset.id == preset_id
        ]
        if len(matches) > 1:
            raise ValueError(f"preset id {preset_id!r} is offered by more than one pack")
        for preset in matches:
            return EventDraft(
                id=preset.id,
                name=preset.name,
                lifetime=preset.lifetime,
                cost=preset.cost,
                cost_as_of=preset.cost_as_of,
                renewal=preset.renewal,
                category=preset.category,
                origin=preset.origin,
            )
        raise UnknownPresetError(preset_id)
