import importlib
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path
from types import ModuleType

import pytest

from capex_engine.adapters.outbound.preset_packs import PresetPacks

PACK = """\
pack: temp
version: "1"
presets:
  - id: temp.widget
    name: Widget
    category: widgets
    lifetime:
      family: weibull
      params: { shape: 3.0, scale: 8.0y }
    cost:
      family: dirac
      params: { value: 100 USD }
    cost_as_of: 2026-01-01
    renewal: like_new
    source: { title: "Test", url: "https://example.com", retrieved: 2026-11-20 }
"""


def make_pack(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> ModuleType:
    folder = tmp_path / name
    folder.mkdir()
    (folder / "__init__.py").write_text("", encoding="utf-8")
    (folder / "presets.yaml").write_text(PACK, encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    module = importlib.import_module(name)
    monkeypatch.delitem(sys.modules, name)
    return module


def test_roots_give_each_pack_folder_in_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    a = make_pack(tmp_path, monkeypatch, "pack_a")
    b = make_pack(tmp_path, monkeypatch, "pack_b")
    roots = PresetPacks((a, b)).roots()
    assert [root.name for root in roots] == ["pack_a", "pack_b"]
    assert all((root / "presets.yaml").is_file() for root in roots)


def test_packs_cannot_be_changed_after_creation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    packs = PresetPacks((make_pack(tmp_path, monkeypatch, "pack_a"),))
    with pytest.raises(FrozenInstanceError):
        packs.packages = ()  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        packs.roots = lambda: ()  # type: ignore[method-assign]
    assert isinstance(packs.packages, tuple)
