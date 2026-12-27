"""Compute requests and results hold plain values: no grid and no array."""

from __future__ import annotations

import dataclasses
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Any

import numpy as np
import pytest

from capex_engine.base.distribution import Distribution
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.compute.domain.requests import (
    AssetRequest,
    DiscardRequest,
    Stage0Request,
    Stage1Part,
    Stage1Request,
    Stage2Request,
    View,
)
from capex_engine.compute.domain.results import (
    AssetFactors,
    DiscardResult,
    GridDescription,
    InflationPoint,
    MoneyGrid,
    PeriodTable,
    Stage0Result,
    Stage1Result,
    Stage2Result,
)
from tests.compute.support import RUN, USD, asset, inflation, settings

_PLAIN = (str, int, float, bool, type(None), date, Decimal, Duration, Money, Rate, Currency, Enum)


def assert_plain(value: Any, where: str = "value") -> None:
    """Every field of `value`, however deep, is text, a number, a date, a shared-base value, an
    enum, a distribution (through the shared base's interface) or a tuple or frozenset of them."""
    if isinstance(value, Distribution):
        return
    if isinstance(value, tuple | frozenset):
        for i, item in enumerate(value):
            assert_plain(item, f"{where}[{i}]")
    elif dataclasses.is_dataclass(value) and not isinstance(value, type):
        assert type(value).__dataclass_params__.frozen, f"{where} is not frozen"  # type: ignore[attr-defined]
        for field in dataclasses.fields(value):
            assert_plain(getattr(value, field.name), f"{where}.{field.name}")
    else:
        assert isinstance(value, _PLAIN), f"{where} is a {type(value).__name__}"


POINT = InflationPoint(1.0, 0.03, (("roof", 0.01),))
MONEY = MoneyGrid(100.0, 5000)
FACTORS = AssetFactors(0.9, 1.4, 1.5)
GRIDS = GridDescription(MONEY, (POINT,), (FACTORS,), 3, 4)
TABLE = PeriodTable(
    date(2030, 1, 1),
    date(2030, 12, 31),
    ((0.0, Money(Decimal(0), USD)), (1.0, Money(Decimal(10), USD))),
    Money(Decimal(5), USD),
    (("a", Money(Decimal(5), USD)),),
)
ASSETS = (asset("a"),)

BUILT = [
    Stage0Request(RUN, settings(), ASSETS, inflation()),
    Stage1Request(RUN, settings(), ASSETS, (FACTORS,), MONEY, POINT),
    Stage2Request(
        RUN, settings(), MONEY, 3, 0, View.CUMULATIVE, (Stage1Part("k", 0, 1.0, ("a",)),)
    ),
    DiscardRequest(RUN),
    Stage0Result(grids=GRIDS),
    Stage0Result(error="no"),
    Stage1Result(key="k"),
    Stage2Result(period=TABLE),
    DiscardResult(),
]


@pytest.mark.parametrize("built", BUILT, ids=lambda b: type(b).__name__)
def test_every_field_is_plain(built: object) -> None:
    assert_plain(built)


def test_the_checker_refuses_an_array() -> None:
    with pytest.raises(AssertionError, match="ndarray"):
        assert_plain((np.zeros(2),), "x")


def test_an_asset_needs_a_quantity_of_at_least_one() -> None:
    with pytest.raises(ValueError, match="quantity"):
        dataclasses.replace(asset("a"), quantity=0)


def test_requests_are_immutable() -> None:
    request = DiscardRequest(RUN)
    with pytest.raises(dataclasses.FrozenInstanceError):
        request.run_id = "other"  # type: ignore[misc]
    assert isinstance(ASSETS[0], AssetRequest)
