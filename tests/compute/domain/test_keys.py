"""The key of a stage 1 result: a hash of the request's content, the same in every process."""

from __future__ import annotations

import dataclasses
import subprocess
import sys
import textwrap
from typing import Any

import pytest

from capex_engine.compute.domain.keys import item_key, stage1_key
from capex_engine.compute.domain.requests import Stage1Request
from capex_engine.compute.domain.results import AssetFactors, InflationPoint, MoneyGrid
from tests.compute.support import RUN, asset, settings

POINT = InflationPoint(0.5, 0.03, (("roof", 0.01),))


def request(**changes: Any) -> Stage1Request:
    base = Stage1Request(
        RUN,
        settings(),
        (asset("a"), asset("b", quantity=3, category="roof")),
        (AssetFactors(0.9, 1.4, 1.5),) * 2,
        MoneyGrid(100.0, 5000),
        POINT,
    )
    return dataclasses.replace(base, **changes)


def test_the_same_content_gives_the_same_key() -> None:
    assert stage1_key(request()) == stage1_key(request())
    assert len(stage1_key(request())) == 64


def test_the_run_id_is_not_part_of_the_key() -> None:
    assert stage1_key(request(run_id="other")) == stage1_key(request())


@pytest.mark.parametrize(
    "changes",
    [
        {"point": InflationPoint(0.5, 0.04, (("roof", 0.01),))},
        {"point": InflationPoint(0.5, 0.03, (("roof", 0.02),))},
        {"money": MoneyGrid(100.0, 5001)},
        {"money": MoneyGrid(100.5, 5000)},
        {"assets": (asset("a"),), "factors": (AssetFactors(0.9, 1.4, 1.5),)},
        {"assets": (asset("a"), asset("b", quantity=4, category="roof"))},
        {"assets": (asset("a"), asset("b", shape=3.5, quantity=3, category="roof"))},
        {"assets": (asset("a"), asset("b", cost=1001, quantity=3, category="roof"))},
        {"assets": (asset("b", quantity=3, category="roof"), asset("a"))},
        {"settings": settings(horizon=11)},
        {"factors": (AssetFactors(0.9, 1.4, 1.6),) * 2},
    ],
)
def test_any_change_of_content_changes_the_key(changes: dict[str, Any]) -> None:
    assert stage1_key(request(**changes)) != stage1_key(request())


def test_two_processes_agree_on_the_key() -> None:
    """Python randomises the hash of a string for each process, so a key made with `hash()`
    would differ. This one is made with `hashlib` from a fixed text."""
    script = textwrap.dedent(
        """
        from tests.compute.domain.test_keys import request
        from capex_engine.compute.domain.keys import item_key, stage1_key
        print(stage1_key(request()))
        """
    )
    keys = {
        subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            check=True,
            env={"PYTHONHASHSEED": seed, "PATH": ""},
        ).stdout.strip()
        for seed in ("1", "2")
    }
    assert keys == {stage1_key(request())}


def test_a_numpy_whole_number_gives_the_key_of_the_same_int() -> None:
    import numpy as np

    plain = request(assets=(asset("a", quantity=3),))
    numpy_made = request(assets=(asset("a", quantity=np.int64(3)),))  # type: ignore[arg-type]
    assert stage1_key(plain) == stage1_key(numpy_made)


def test_an_item_key_is_a_plain_name_that_tells_items_apart() -> None:
    from capex_engine.compute.domain.requests import View

    key = stage1_key(request())
    names = {item_key(key, view, end) for view in View for end in range(40)}
    assert len(names) == 2 * 40
    for name in names:
        assert name.startswith(key + "-")
        assert all(c.isascii() and (c.isalnum() or c in "-_") for c in name)
    assert item_key(key, View.CUMULATIVE, 1) != item_key(key, View.CUMULATIVE, 11)
