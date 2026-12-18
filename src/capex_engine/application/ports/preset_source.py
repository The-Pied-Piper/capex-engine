"""The outbound port that supplies preset packs. Adapters implement it; application owns it."""

from __future__ import annotations

from typing import Protocol

from capex_engine.domain.model import PackInfo, Preset


class PresetSource(Protocol):
    """Where preset packs come from, such as YAML files. Application never reads files itself."""

    def packs(self) -> tuple[PackInfo, ...]:
        """The packs on offer."""
        ...

    def presets(self, pack: str) -> tuple[Preset, ...]:
        """The presets of the pack with this name."""
        ...
