"""PresetPacks: the list of pack packages, and the folders `YamlPresetSource` reads."""

from __future__ import annotations

from importlib.resources import files
from importlib.resources.abc import Traversable
from types import ModuleType


class PresetPacks:
    """An immutable list of pack packages. Each holds a `presets.yaml` as package data."""

    def __init__(self, packages: tuple[ModuleType, ...]) -> None:
        self._packages = tuple(packages)

    def roots(self) -> tuple[Traversable, ...]:
        """The folder of each pack, as `importlib.resources` gives it, in listed order."""
        return tuple(files(package) for package in self._packages)
