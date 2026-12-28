"""The import contracts in pyproject.toml are those of docs/parallel-design/import-contracts.toml.

Only what names the packages of ticket #108 (`capex_engine.api` and
`capex_engine.adapters.forecast.driver`) is left out until that ticket adds them: whole
contracts that are only about them, and the entries of the other contracts that name them.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
LEFT_FOR_THE_NEXT_TICKET = {
    "api-plain",
    "api-shape",
    "api-only-at-request-adapter",
    "request-adapter-narrow",
    "api-only-at-request-adapter-driver-side",
    "request-adapter-own-port-only",
    "preset-adapter-own-port-only",
    "distribution-adapter-own-port-only",
    "driver-adapters-named",
}
NEXT_TICKET = re.compile(r"capex_engine\.api|adapters\.forecast\.driver\b")


def _load(path: Path) -> dict[str, Any]:
    with path.open("rb") as handle:
        section: dict[str, Any] = tomllib.load(handle)["tool"]["importlinter"]
    return section


def _without_next_ticket(contract: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in contract.items():
        if isinstance(value, list) and key not in ("layers",):
            value = [v for v in value if not NEXT_TICKET.search(v)]
        out[key] = value
    if out["id"] == "top-level-closed":
        out["layers"] = [layer.replace(" | api", "") for layer in out["layers"]]
    if out["id"] == "forecast-adapters-shape":
        out["layers"] = [layer.replace("driver | ", "") for layer in out["layers"]]
    return out


def test_pyproject_holds_the_contracts_of_the_design_file() -> None:
    design = _load(ROOT / "docs" / "parallel-design" / "import-contracts.toml")
    actual = _load(ROOT / "pyproject.toml")
    expected = [
        _without_next_ticket(c)
        for c in design["contracts"]
        if c["id"] not in LEFT_FOR_THE_NEXT_TICKET
    ]
    assert {k: v for k, v in actual.items() if k != "contracts"} == {
        k: v for k, v in design.items() if k != "contracts"
    }
    assert actual["contracts"] == expected


def test_the_left_out_contracts_are_all_in_the_design_file() -> None:
    design = _load(ROOT / "docs" / "parallel-design" / "import-contracts.toml")
    assert LEFT_FOR_THE_NEXT_TICKET <= {c["id"] for c in design["contracts"]}
