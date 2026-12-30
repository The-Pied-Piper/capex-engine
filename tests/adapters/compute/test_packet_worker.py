"""The packet worker: JSON text in, JSON text out, over a driver port for computing stages."""

from __future__ import annotations

import dataclasses
import io
import json
from pathlib import Path
from typing import Any

import pytest

from capex_engine.adapters.compute.driven.folder_stage_store import FolderStageStore
from capex_engine.adapters.compute.driver.packet_worker import PacketWorker
from capex_engine.composition import compute_factory
from capex_engine.compute.domain.requests import Stage1Request
from capex_engine.packets import dto, wire
from tests.adapters.compute import packet_builders
from tests.compute.memory_stage_store import MemoryStageStore
from tests.packets.examples import Request, conversation


class NoCalls:
    """A driver port that fails the test if it is called."""

    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"the port was called: {name}")


def _worker(folder: Path) -> PacketWorker:
    return PacketWorker(compute_factory.build_compute_service(FolderStageStore(folder)))


def _ask(worker: PacketWorker, request: Request) -> dto.PacketResult | dto.Refusal:
    return wire.decode_result(worker.handle(wire.encode(packet_builders.packet(request))))


def test_every_stage_gives_what_the_port_gives_in_process(tmp_path: Path) -> None:
    worker = _worker(tmp_path / "worker")
    for request, expected in conversation():
        answer = _ask(worker, request)
        assert not isinstance(answer, dto.Refusal | dto.FailedPacketResult)
        assert packet_builders.result_from_packet(answer) == expected


def test_a_stage_1_packet_keeps_its_result_as_items_in_the_folder(tmp_path: Path) -> None:
    worker = _worker(tmp_path)
    request = next(r for r, _ in conversation() if isinstance(r, Stage1Request))
    answer = _ask(worker, request)
    assert isinstance(answer, dto.Stage1PacketResult) and answer.key is not None
    items = [p.name for p in (tmp_path / request.run_id).iterdir()]
    assert items and all(name.startswith(answer.key + "-") for name in items)
    assert not (tmp_path / request.run_id / answer.key).exists()  # none is kept whole


def test_a_discard_message_removes_the_files_of_the_run(tmp_path: Path) -> None:
    worker = _worker(tmp_path)
    for request, _ in conversation()[:2]:
        _ask(worker, request)
    assert any((tmp_path / "run-1").iterdir())
    other = tmp_path / "other-run"
    other.mkdir()
    (other / "kept").write_bytes(b"x")
    answer = wire.decode_result(worker.handle(wire.encode(dto.DiscardPacket("run-1"))))
    assert answer == dto.DiscardPacketResult(None)
    assert not (tmp_path / "run-1").exists()
    assert (other / "kept").is_file()


def test_a_failed_packet_result_is_written_without_calling_the_port() -> None:
    worker = PacketWorker(NoCalls())
    stage0 = packet_builders.packet(conversation()[0][0])
    assert isinstance(stage0, dto.Stage0Packet)
    bad = dataclasses.replace(
        stage0, settings=dataclasses.replace(stage0.settings, horizon_days="0")
    )
    answer = wire.decode_result(worker.handle(wire.encode(bad)))
    assert isinstance(answer, dto.FailedPacketResult)
    assert "horizon" in answer.error


def _refusal(worker: PacketWorker, text: str) -> dto.Refusal:
    answer = wire.decode_result(worker.handle(text))
    assert isinstance(answer, dto.Refusal)
    return answer


@pytest.mark.parametrize("text", ["", "not json", "[]", '{"version": 1}', '{"x": 1}'])
def test_text_it_cannot_read_is_refused_without_calling_the_port(text: str) -> None:
    refusal = _refusal(PacketWorker(NoCalls()), text)
    assert refusal.version == wire.PACKET_VERSION and refusal.reason


def test_a_version_it_cannot_read_is_refused_before_the_body_is_decoded() -> None:
    worker = PacketWorker(NoCalls())
    # The body is nonsense for every version: only the version is looked at.
    text = json.dumps({"version": wire.PACKET_VERSION + 1, "type": "stage0", "body": "???"})
    refusal = _refusal(worker, text)
    assert refusal == dto.Refusal(
        f"this worker reads version {wire.PACKET_VERSION}, not {wire.PACKET_VERSION + 1}",
        wire.PACKET_VERSION,
    )


def test_a_body_it_cannot_decode_is_refused() -> None:
    worker = PacketWorker(NoCalls())
    packet = json.loads(wire.encode(dto.DiscardPacket("r")))
    packet["body"]["extra"] = 1
    assert "extra" in _refusal(worker, json.dumps(packet)).reason
    packet = json.loads(wire.encode(dto.DiscardPacket("r"))) | {"type": "stage9"}
    assert "stage9" in _refusal(worker, json.dumps(packet)).reason


def test_the_refusal_has_the_same_form_whatever_the_cause() -> None:
    worker = PacketWorker(NoCalls())
    for text in ("{", json.dumps({"version": 99, "type": "x", "body": {}})):
        assert set(json.loads(worker.handle(text))) == {"version", "type", "body"}
        assert json.loads(worker.handle(text))["type"] == "refusal"
        assert set(json.loads(worker.handle(text))["body"]) == {"reason"}


def test_bytes_that_are_not_utf8_are_refused_by_run() -> None:
    sink = io.StringIO()
    PacketWorker(NoCalls()).run(io.BytesIO(b"\xff\xfe{"), sink)
    answer = wire.decode_result(sink.getvalue())
    assert isinstance(answer, dto.Refusal) and "UTF-8" in answer.reason


def test_run_reads_a_packet_and_writes_its_answer() -> None:
    sink = io.StringIO()
    source = io.BytesIO(wire.encode(dto.DiscardPacket("nothing-here")).encode())
    PacketWorker(compute_factory.build_compute_service(MemoryStageStore())).run(source, sink)
    assert wire.decode_result(sink.getvalue()) == dto.DiscardPacketResult(None)
