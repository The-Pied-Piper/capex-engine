"""The import contracts of pyproject.toml equal those of the design file."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def _load(path: Path) -> dict[str, Any]:
    with path.open("rb") as handle:
        section: dict[str, Any] = tomllib.load(handle)["tool"]["importlinter"]
    return section


def test_pyproject_holds_the_contracts_of_the_design_file() -> None:
    design = _load(ROOT / "docs" / "parallel-design" / "import-contracts.toml")
    actual = _load(ROOT / "pyproject.toml")
    assert {k: v for k, v in actual.items() if k != "contracts"} == {
        k: v for k, v in design.items() if k != "contracts"
    }
    assert actual["contracts"] == design["contracts"]


def test_the_contracts_have_the_ids_the_design_names() -> None:
    actual = _load(ROOT / "pyproject.toml")
    ids = [c["id"] for c in actual["contracts"]]
    assert len(ids) == len(set(ids)) == 92
    assert {
        "api-plain",
        "api-shape",
        "api-only-at-request-adapter",
        "request-adapter-narrow",
        "api-only-at-request-adapter-driver-side",
        "request-adapter-own-port-only",
        "preset-adapter-own-port-only",
        "distribution-adapter-own-port-only",
        "driver-adapters-named",
    } <= set(ids)
