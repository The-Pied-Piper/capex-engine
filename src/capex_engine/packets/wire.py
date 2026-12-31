"""The byte form of the packets: JSON text, and the version number.

A message is one JSON object, `{"version": 3, "type": "stage1", "body": {...}}`. The version is
a top-level field in every version, so a receiver reads it (`read_version`) before it decodes
the body (`decode_packet`). Whatever can be checked from the text alone is refused here, as a
`PacketRefused`: text that is not JSON, a missing or extra field, a value of the wrong JSON
type, an unknown packet type. What needs the shared base or a compute request type is not
checked here.

This package imports nothing of the engine.
"""

from __future__ import annotations

import dataclasses
import json
import typing
from typing import Any, cast

from capex_engine.packets import dto

PACKET_VERSION = 3
"""The version of the packets and of the shared base behind them. Raise it when a packet or a
result changes shape, or when the shared base changes a family name, a parameter name, a
parameter kind or a validity rule."""

BASE_FINGERPRINT = "fe70b0c4e2bea4f1b0fb6a5b7a59f2e4c4fff123999b3683a60cdf8c19d52c00"
"""A fingerprint of the shared base's family names, parameter names and parameter kinds, kept
beside the version number. A test compares it with the shared base, since this package may not
import it. A change to a validity rule is not in it, and is caught in review."""

_PACKETS: dict[str, type] = {
    "stage0": dto.Stage0Packet,
    "stage1": dto.Stage1Packet,
    "stage2": dto.Stage2Packet,
    "discard": dto.DiscardPacket,
}
_RESULTS: dict[str, type] = {
    "stage0_result": dto.Stage0PacketResult,
    "stage1_result": dto.Stage1PacketResult,
    "stage2_result": dto.Stage2PacketResult,
    "discard_result": dto.DiscardPacketResult,
    "failed": dto.FailedPacketResult,
}
_REFUSAL = "refusal"
_UNION = type(int | None)
"""The type of `A | B`, which `typing.get_origin` gives for a union written that way."""


class PacketRefused(Exception):
    """The text is not a packet that this version can read. `reason` says why."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def encode(message: dto.Packet | dto.PacketResult | dto.Refusal) -> str:
    """The JSON text of a packet, a packet result or a refusal."""
    if isinstance(message, dto.Refusal):
        envelope = {
            "version": message.version,
            "type": _REFUSAL,
            "body": {"reason": message.reason},
        }
    else:
        kinds = {cls: name for name, cls in (_PACKETS | _RESULTS).items()}
        envelope = {
            "version": PACKET_VERSION,
            "type": kinds[type(message)],
            "body": _plain(message),
        }
    return json.dumps(envelope, allow_nan=False, separators=(",", ":"))


def read_version(text: str) -> int:
    """The version number of a message, from the text alone.

    Raises `PacketRefused` if the text is not a JSON object with a whole-number `version`.
    """
    version = _envelope(text, exact=False).get("version")
    if isinstance(version, bool) or not isinstance(version, int):
        raise PacketRefused("the message has no whole-number 'version' at the top")
    return version


def decode_packet(text: str) -> dto.Packet:
    """The packet in `text`. The caller has checked the version (`read_version`).

    Raises `PacketRefused` for anything that cannot be read from the text alone.
    """
    envelope = _envelope(text)
    kind = envelope.get("type")
    cls = _PACKETS.get(kind) if isinstance(kind, str) else None
    if cls is None:
        raise PacketRefused(f"unknown packet type {kind!r}; known: {', '.join(_PACKETS)}")
    return cast("dto.Packet", _decode_body(envelope, cls))


def decode_result(text: str) -> dto.PacketResult | dto.Refusal:
    """The packet result or refusal in `text`. Raises `PacketRefused` as `decode_packet` does."""
    envelope = _envelope(text)
    kind = envelope.get("type")
    if kind == _REFUSAL:
        body = envelope.get("body")
        if (
            not isinstance(body, dict)
            or set(body) != {"reason"}
            or not isinstance(body["reason"], str)
        ):
            raise PacketRefused("a refusal is {'reason': text}")
        return dto.Refusal(body["reason"], read_version(text))
    cls = _RESULTS.get(kind) if isinstance(kind, str) else None
    if cls is None:
        raise PacketRefused(f"unknown result type {kind!r}; known: {', '.join(_RESULTS)}")
    return cast("dto.PacketResult", _decode_body(envelope, cls))


# ---- Reading JSON ----


def _reject_constant(name: str) -> Any:
    raise PacketRefused(f"{name} is not a JSON number")


def _no_duplicate_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    for name, value in pairs:
        if name in fields:
            raise PacketRefused(f"the field {name!r} is given twice")
        fields[name] = value
    return fields


def _envelope(text: str, exact: bool = True) -> dict[str, Any]:
    try:
        value = json.loads(
            text, parse_constant=_reject_constant, object_pairs_hook=_no_duplicate_fields
        )
    except PacketRefused:
        raise
    except (ValueError, RecursionError) as error:
        raise PacketRefused(f"the text is not JSON: {error}") from None
    if not isinstance(value, dict):
        raise PacketRefused("the message is not a JSON object")
    if exact and set(value) != {"version", "type", "body"}:
        raise PacketRefused("a message has exactly 'version', 'type' and 'body'")
    return value


def _decode_body(envelope: dict[str, Any], cls: type) -> Any:
    return _decode(envelope["body"], cls, envelope["type"])


def _decode(value: Any, hint: Any, path: str) -> Any:
    """`value` as a `hint`, or `PacketRefused` naming `path`."""
    origin = typing.get_origin(hint)
    if origin is typing.Union or origin is _UNION:
        reasons: list[str] = []
        for arm in typing.get_args(hint):
            try:
                return _decode(value, arm, path)
            except PacketRefused as refused:
                reasons.append(refused.reason)
        raise PacketRefused(f"{path}: matches none of the allowed forms ({'; '.join(reasons)})")
    if hint is type(None):
        if value is not None:
            raise PacketRefused(f"{path}: expected null")
        return None
    if hint is str:
        if not isinstance(value, str):
            raise PacketRefused(f"{path}: expected text")
        return value
    if hint is int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise PacketRefused(f"{path}: expected a whole number")
        return value
    if hint is float:
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise PacketRefused(f"{path}: expected a number")
        try:
            number = float(value)
        except OverflowError:
            raise PacketRefused(f"{path}: the number is too large") from None
        if abs(number) == float("inf"):  # 1e999 reads as infinity
            raise PacketRefused(f"{path}: the number is too large")
        return number
    if origin is tuple:
        if not isinstance(value, list):
            raise PacketRefused(f"{path}: expected a list")
        (item,) = typing.get_args(hint)[:1]
        return tuple(_decode(v, item, f"{path}[{i}]") for i, v in enumerate(value))
    if dataclasses.is_dataclass(hint) and isinstance(hint, type):
        if not isinstance(value, dict):
            raise PacketRefused(f"{path}: expected an object")
        hints = typing.get_type_hints(hint)
        names = {f.name for f in dataclasses.fields(hint)}
        if set(value) != names:
            missing = sorted(names - set(value))
            extra = sorted(set(value) - names)
            raise PacketRefused(f"{path}: missing fields {missing}, extra fields {extra}")
        return hint(**{n: _decode(value[n], hints[n], f"{path}.{n}") for n in names})
    raise TypeError(f"the packets use no {hint!r}")  # a fault in dto.py, not in a message


# ---- Writing JSON ----


def _plain(value: Any) -> Any:
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: _plain(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, tuple):
        return [_plain(v) for v in value]
    return value
