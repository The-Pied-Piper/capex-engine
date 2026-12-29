"""The driver port for browsing presets: what a caller can do with the packs of presets."""

from __future__ import annotations

from typing import Protocol

from capex_engine.forecast.application.inputs import EventDraft
from capex_engine.forecast.domain.presets import PackInfo, Preset


class UnknownPresetError(LookupError):
    """No pack offers a preset with this id."""

    def __init__(self, preset_id: str) -> None:
        super().__init__(f"unknown preset id: {preset_id!r}")
        self.preset_id = preset_id


class Presets(Protocol):
    """The presets a caller can browse, and the drafts they turn into."""

    def packs(self) -> tuple[PackInfo, ...]:
        """The packs on offer."""
        ...

    def presets(self, pack: str) -> tuple[Preset, ...]:
        """The presets of the pack with this name. Raises `LookupError` if there is no such pack."""
        ...

    def event_from(self, preset_id: str) -> EventDraft:
        """An `EventDraft` with the preset's values and `origin` set.

        Raises `UnknownPresetError` if no pack has the id and `ValueError` if more than one does.
        """
        ...
