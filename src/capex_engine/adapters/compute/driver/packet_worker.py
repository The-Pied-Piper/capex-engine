"""The packet worker: the compute side's driver adapter for packets as JSON text.

It reads one packet as JSON text, checks the version before it decodes the body, and writes a
refusal if it cannot read the packet. Otherwise the packet mapping turns it into a compute
request, the worker calls the driver port for computing stages, and the mapped result is
written back. If the mapping returns a failed packet result, that is written back and the port
is not called. A discard message goes to the port the same way.

The worker holds no business rule. `run` reads one packet from a byte stream and writes the
answer to a text stream; which streams (the process's standard input and output) is the
composition root's choice (`composition.worker_main`).
"""

from __future__ import annotations

from typing import BinaryIO, TextIO

from capex_engine.adapters.compute import packet_mapping
from capex_engine.compute.application.ports.driver.stage_computing import StageComputing
from capex_engine.compute.domain.requests import (
    DiscardRequest,
    Stage0Request,
    Stage1Request,
    Stage2Request,
)
from capex_engine.packets import dto, wire


class PacketWorker:
    """Answers a packet, as JSON text, from a driver port for computing stages."""

    def __init__(self, stages: StageComputing) -> None:
        self._stages = stages

    def run(self, source: BinaryIO, sink: TextIO) -> None:
        """Read one packet from `source` and write the answer to `sink`. Bytes that are not
        UTF-8 text are refused like any other packet that cannot be read."""
        try:
            text = source.read().decode("utf-8")
        except UnicodeDecodeError as error:
            answer = wire.encode(
                dto.Refusal(f"the packet is not UTF-8 text: {error}", wire.PACKET_VERSION)
            )
        else:
            answer = self.handle(text)
        sink.write(answer)
        sink.flush()

    def handle(self, text: str) -> str:
        """The JSON text of the answer to the packet in `text`: its result, a failed packet
        result for a value that was rejected, or a refusal for text that cannot be read."""
        try:
            version = wire.read_version(text)
            if version != wire.PACKET_VERSION:
                raise wire.PacketRefused(
                    f"this worker reads version {wire.PACKET_VERSION}, not {version}"
                )
            packet = wire.decode_packet(text)
        except wire.PacketRefused as refused:
            return wire.encode(dto.Refusal(refused.reason, wire.PACKET_VERSION))
        request = packet_mapping.to_request(packet)
        if isinstance(request, dto.FailedPacketResult):
            return wire.encode(request)
        return wire.encode(packet_mapping.to_packet_result(self._call(request)))

    def _call(self, request: packet_mapping.ComputeRequest) -> packet_mapping.ComputeResult:
        match request:
            case Stage0Request():
                return self._stages.size_grids(request)
            case Stage1Request():
                return self._stages.price_assets(request)
            case Stage2Request():
                return self._stages.total_report_date(request)
            case DiscardRequest():
                return self._stages.discard_run(request)
