"""The outbound port that supplies preset packs. Adapters implement it; application owns it."""

from __future__ import annotations

from typing import Protocol

from capex_engine.forecast.domain.presets import PackInfo, Preset


class PresetSource(Protocol):
    """Where preset packs come from. Application never reads files itself."""

    def packs(self) -> tuple[PackInfo, ...]:
        """The packs on offer."""
        ...

    def presets(self, pack: str) -> tuple[Preset, ...]:
        """The presets of the pack with this name. Raises `LookupError` if there is no such pack."""
        ...
