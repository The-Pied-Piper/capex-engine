"""The packets in JSON: round trips, and what is refused."""

from __future__ import annotations

import json
from typing import Any

import pytest

from capex_engine.adapters.compute import packet_mapping
from capex_engine.packets import dto, wire
from tests.adapters.compute import packet_builders
from tests.packets.examples import conversation

PAIRS = conversation()
PACKETS = [packet_builders.packet(request) for request, _ in PAIRS]
RESULTS = [packet_mapping.to_packet_result(result) for _, result in PAIRS]


@pytest.mark.parametrize("packet", PACKETS, ids=lambda p: type(p).__name__)
def test_a_packet_survives_json_unchanged(packet: dto.Packet) -> None:
    assert wire.decode_packet(wire.encode(packet)) == packet


@pytest.mark.parametrize("result", RESULTS, ids=lambda r: type(r).__name__)
def test_a_result_survives_json_unchanged(result: dto.PacketResult) -> None:
    assert wire.decode_result(wire.encode(result)) == result


@pytest.mark.parametrize(
    "result",
    [
        dto.Stage0PacketResult(None, "no grid"),
        dto.Stage1PacketResult(None, "no store"),
        dto.Stage2PacketResult(None, "no period"),
        dto.DiscardPacketResult("cannot remove"),
        dto.FailedPacketResult("unknown family 'x'"),
    ],
    ids=lambda r: type(r).__name__,
)
def test_a_failed_result_survives_json_unchanged(result: dto.PacketResult) -> None:
    assert wire.decode_result(wire.encode(result)) == result


def test_a_refusal_survives_json_unchanged() -> None:
    refusal = dto.Refusal("version 7 is unknown", 1)
    assert wire.decode_result(wire.encode(refusal)) == refusal


def test_the_version_is_a_top_level_field_of_every_message() -> None:
    for message in [*PACKETS, *RESULTS, dto.Refusal("why", wire.PACKET_VERSION)]:
        assert json.loads(wire.encode(message))["version"] == wire.PACKET_VERSION
        assert wire.read_version(wire.encode(message)) == wire.PACKET_VERSION


def test_a_duration_keeps_every_digit() -> None:
    text = wire.encode(PACKETS[0])
    assert '"horizon_days":"2191.50"' in text


def _first() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(wire.encode(PACKETS[3]))
    return loaded


def _refused(text: str) -> str:
    with pytest.raises(wire.PacketRefused) as caught:
        wire.decode_packet(text)
    return caught.value.reason


@pytest.mark.parametrize("text", ["", "not json", "{", "[1, 2]", '"text"', "null", "NaN"])
def test_text_that_is_not_a_json_object_is_refused(text: str) -> None:
    _refused(text)
    with pytest.raises(wire.PacketRefused):
        wire.read_version(text)


def test_an_unreadable_version_is_refused() -> None:
    for version in ("1", None, 1.5, True, [1]):
        message = _first() | {"version": version}
        with pytest.raises(wire.PacketRefused):
            wire.read_version(json.dumps(message))
    message = _first()
    del message["version"]
    with pytest.raises(wire.PacketRefused):
        wire.read_version(json.dumps(message))


def test_a_missing_or_extra_top_level_field_is_refused() -> None:
    message = _first()
    del message["body"]
    assert "exactly" in _refused(json.dumps(message))
    assert "exactly" in _refused(json.dumps(_first() | {"extra": 1}))


def test_an_unknown_packet_type_is_refused() -> None:
    assert "unknown packet type" in _refused(json.dumps(_first() | {"type": "stage9"}))
    assert "unknown packet type" in _refused(json.dumps(_first() | {"type": 3}))
    result_text = wire.encode(RESULTS[0])  # a result is not a packet
    assert "unknown packet type" in _refused(result_text)


def test_an_unknown_result_type_is_refused() -> None:
    with pytest.raises(wire.PacketRefused, match="unknown result type"):
        wire.decode_result(wire.encode(PACKETS[0]))


def test_a_missing_field_is_refused() -> None:
    message = _first()
    del message["body"]["run_id"]
    assert "run_id" in _refused(json.dumps(message))


def test_an_extra_field_is_refused() -> None:
    message = _first()
    message["body"]["surprise"] = 1
    assert "surprise" in _refused(json.dumps(message))


def test_a_missing_field_deep_inside_is_refused() -> None:
    message = json.loads(wire.encode(PACKETS[0]))
    del message["body"]["assets"][0]["lifetime"]["params"][0]["kind"]
    assert "kind" in _refused(json.dumps(message))


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("run_id",), 5),
        (("run_id",), None),
        (("period",), "1"),
        (("period",), 1.5),
        (("period",), True),
        (("parts",), "x"),
        (("parts",), {"a": 1}),
        (("settings",), []),
        (("settings", "tail_tolerance"), "1e-9"),
        (("settings", "inflation_points"), 1.0),
        (("settings", "views"), "cumulative"),
        (("parts", 0, "asset_ids"), [1]),
    ],
)
def test_a_json_value_of_the_wrong_type_is_refused(path: tuple[str | int, ...], value: Any) -> None:
    message = json.loads(wire.encode(PACKETS[2]))
    target = message["body"]
    for step in path[:-1]:
        target = target[step]
    target[path[-1]] = value
    _refused(json.dumps(message))


def test_a_number_that_is_not_finite_is_refused() -> None:
    text = wire.encode(PACKETS[2]).replace('"tail_tolerance":1e-09', '"tail_tolerance":Infinity')
    assert "Infinity" in text
    assert "not a JSON number" in _refused(text)


def test_a_whole_number_is_taken_for_a_float_but_never_a_boolean() -> None:
    message = json.loads(wire.encode(PACKETS[2]))
    message["body"]["parts"][0]["weight"] = 1
    assert wire.decode_packet(json.dumps(message)).parts[0].weight == 1.0  # type: ignore[union-attr]
    message["body"]["parts"][0]["weight"] = True
    _refused(json.dumps(message))


def test_a_discard_message_is_one_run_id() -> None:
    text = wire.encode(dto.DiscardPacket("run-9"))
    assert json.loads(text) == {
        "version": wire.PACKET_VERSION,
        "type": "discard",
        "body": {"run_id": "run-9"},
    }


def test_a_number_too_large_for_a_float_is_refused() -> None:
    text = wire.encode(PACKETS[2]).replace(
        '"tail_tolerance":1e-09', '"tail_tolerance":' + "9" * 400
    )
    assert "too large" in _refused(text)
    text = wire.encode(PACKETS[2]).replace('"tail_tolerance":1e-09', '"tail_tolerance":1e999')
    assert "too large" in _refused(text)


def test_a_newer_version_is_read_even_if_its_shape_changed() -> None:
    text = json.dumps({"version": 7, "type": "stage0", "body": {}, "new_field": 1})
    assert wire.read_version(text) == 7


def test_a_field_given_twice_is_refused_wherever_it_is() -> None:
    top = '{"version":1,"type":"discard","type":"discard","body":{"run_id":"r"}}'
    deep = '{"version":1,"type":"discard","body":{"run_id":"a","run_id":"b"}}'
    for text in (top, deep):
        with pytest.raises(wire.PacketRefused, match="given twice"):
            wire.decode_packet(text)
    with pytest.raises(wire.PacketRefused, match="given twice"):
        wire.read_version('{"version":1,"version":2}')
