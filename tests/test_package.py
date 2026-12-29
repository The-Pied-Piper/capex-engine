"""Smoke test: the package imports, and its package file is empty (nothing is re-exported)."""

from pathlib import Path

import capex_engine


def test_package_imports() -> None:
    assert capex_engine.__file__ is not None
    assert Path(capex_engine.__file__).read_text(encoding="utf-8") == ""
