"""Smoke test: the package imports and every layer package exists."""

import importlib

import pytest

LAYERS = [
    "capex_engine.factory",
    "capex_engine.registrations",
    "capex_engine.adapters.outbound",
    "capex_engine.application.services",
    "capex_engine.application.ports",
    "capex_engine.domain.model",
    "capex_engine.domain.numerics",
    "capex_engine.distributions.dirac.kernel",
    "capex_engine.packs.general",
    "capex_engine.packs.trucking",
]


@pytest.mark.parametrize("name", LAYERS)
def test_module_imports(name: str) -> None:
    assert importlib.import_module(name)
