from __future__ import annotations

import ast
import dataclasses
from pathlib import Path

import pytest

from capex_engine.api import dto

SOURCE = Path(dto.__file__)
PLAIN_MODULES = {"__future__", "dataclasses", "datetime", "typing", "collections"}


def test_the_dataclass_module_imports_only_plain_standard_library_modules() -> None:
    imported = set()
    for node in ast.walk(ast.parse(SOURCE.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert imported <= PLAIN_MODULES, imported


def test_the_module_holds_only_frozen_dataclasses_and_the_two_errors() -> None:
    classes = [
        v for v in vars(dto).values() if isinstance(v, type) and v.__module__ == dto.__name__
    ]
    errors = [c for c in classes if issubclass(c, Exception)]
    assert {c.__name__ for c in errors} == {"InvalidRequestError", "ForecastFailedError"}
    for cls in classes:
        if cls not in errors:
            assert dataclasses.is_dataclass(cls), cls.__name__
            assert cls.__dataclass_params__.frozen, cls.__name__  # type: ignore[attr-defined]


def test_a_dataclass_cannot_be_changed() -> None:
    value = dto.ValueDto("number", number=1.0)
    with pytest.raises(dataclasses.FrozenInstanceError):
        value.number = 2.0  # type: ignore[misc]


def test_invalid_request_names_its_field() -> None:
    error = dto.InvalidRequestError("settings.start", "must be a date")
    assert (error.field, error.reason) == ("settings.start", "must be a date")
    assert str(error) == "settings.start: must be a date"
