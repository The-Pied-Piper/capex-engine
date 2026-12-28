"""The worker process, started for real: a packet on stdin, its result on stdout."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from capex_engine.adapters.compute.driven.folder_stage_store import FolderStageStore
from capex_engine.composition import compute_factory
from capex_engine.compute.domain.requests import DiscardRequest, Stage0Request, Stage1Request
from capex_engine.compute.domain.results import Stage0Result, Stage1Result, Stage2Result
from capex_engine.packets import dto, wire
from tests.adapters.compute import packet_builders
from tests.packets.examples import conversation

MODULE = "capex_engine.composition.worker_main"


def _run(folder: Path, text: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", MODULE, str(folder)],
        input=text,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )


def test_each_stage_in_a_real_process_gives_what_the_driver_port_gives(tmp_path: Path) -> None:
    direct = compute_factory.build_compute_service(FolderStageStore(tmp_path / "direct"))
    for request, _ in conversation():
        if isinstance(request, DiscardRequest):
            continue  # the next test
        process = _run(tmp_path / "worker", wire.encode(packet_builders.packet(request)))
        assert process.returncode == 0, process.stderr
        result: Stage0Result | Stage1Result | Stage2Result
        if isinstance(request, Stage0Request):
            result = direct.size_grids(request)
        elif isinstance(request, Stage1Request):
            result = direct.price_assets(request)
        else:
            result = direct.total_report_date(request)
        answer = wire.decode_result(process.stdout)
        assert not isinstance(answer, dto.Refusal | dto.FailedPacketResult)
        assert packet_builders.result_from_packet(answer) == result


def test_a_discard_message_in_a_real_process_removes_the_files_of_the_run(tmp_path: Path) -> None:
    requests = [r for r, _ in conversation()]
    for request in requests[:2]:
        assert _run(tmp_path, wire.encode(packet_builders.packet(request))).returncode == 0
    assert any((tmp_path / "run-1").iterdir())
    process = _run(tmp_path, wire.encode(dto.DiscardPacket("run-1")))
    assert wire.decode_result(process.stdout) == dto.DiscardPacketResult(None)
    assert not (tmp_path / "run-1").exists()


def test_text_it_cannot_read_gives_a_refusal_and_a_clean_exit(tmp_path: Path) -> None:
    process = _run(tmp_path, "not json")
    assert process.returncode == 0
    assert isinstance(wire.decode_result(process.stdout), dto.Refusal)


def test_a_missing_folder_argument_is_a_usage_error() -> None:
    process = subprocess.run(
        [sys.executable, "-m", MODULE], input="", capture_output=True, text=True, check=False
    )
    assert process.returncode == 2
    assert "usage" in process.stderr


def test_bytes_that_are_not_utf8_give_a_refusal_and_a_clean_exit(tmp_path: Path) -> None:
    process = subprocess.run(
        [sys.executable, "-m", MODULE, str(tmp_path)],
        input=b"\xff\xfe",
        capture_output=True,
        check=False,
        timeout=120,
    )
    assert process.returncode == 0, process.stderr
    assert isinstance(wire.decode_result(process.stdout.decode()), dto.Refusal)
