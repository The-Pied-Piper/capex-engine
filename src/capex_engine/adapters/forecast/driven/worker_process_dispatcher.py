"""The worker-process dispatcher: the forecast side's driven adapter that gets work units computed
by worker processes on this machine. It implements the driven port `WorkComputing`.

`begin()` makes the run id, a fresh random id. For each batch, `compute` maps the units to packets
(one unit, one packet), starts a worker process for each (at most `workers` at once), sends each
one packet as JSON on its standard input, reads the answer from its standard output, checks its
version, and maps it back. Every worker exits after its one packet: no process keeps running
between batches. `end` sends the discard message to one more worker, so the run's files are
removed.

The composition root gives it the interpreter, the name of the worker entry point (as text: this
module never imports it), the folder the workers keep stage results in, and the number of
workers. A worker is started as `<python> -m <worker> <folder>`.
"""

from __future__ import annotations

import subprocess
import uuid
from collections import deque
from collections.abc import Sequence
from typing import cast

from capex_engine.adapters.forecast import packet_mapping
from capex_engine.application.ports.work_computing import WorkComputingError
from capex_engine.domain.model.work_units import WorkUnit
from capex_engine.packets import dto, wire

_SLICE = 0.02
"""Seconds spent on one worker's pipes before the next worker's are served."""


class WorkerProcessDispatcher:
    """Implements `WorkComputing` with one worker process for each work unit."""

    def __init__(self, python: str, worker: str, folder: str, workers: int) -> None:
        if workers < 1:
            raise ValueError(f"workers must be at least 1, got {workers}")
        self._command = (python, "-m", worker, folder)
        self._workers = workers

    def begin(self) -> str:
        """A fresh random run id."""
        return uuid.uuid4().hex

    def compute[R](self, run: str, units: Sequence[WorkUnit[R]]) -> tuple[R, ...]:
        """The result of each unit, in the order of `units`, once every worker has answered.

        Raises `WorkComputingError` if a worker dies, answers nothing, answers text that is not
        a packet result of the version this adapter reads, or refuses its packet.
        """
        messages = [wire.encode(packet_mapping.to_packet(run, unit)) for unit in units]
        answers = [_decode(text) for text in self._exchange(messages)]
        return cast("tuple[R, ...]", packet_mapping.to_results(units, answers))

    def end(self, run: str) -> None:
        """Have one worker remove everything the run kept.

        Raises `WorkComputingError` if no worker could do it.
        """
        message = wire.encode(packet_mapping.to_discard_packet(run))
        (text,) = self._exchange([message])
        packet_mapping.check_discarded(_decode(text))

    def _exchange(self, messages: list[str]) -> list[str]:
        """Each message to its own worker, up to `workers` at a time. The answers come back in
        the order of the messages. Every process started is finished or killed before this
        returns or raises."""
        encoded = [m.encode("utf-8") for m in messages]
        answers: list[str] = [""] * len(encoded)
        waiting = deque(range(len(encoded)))
        running: deque[tuple[int, subprocess.Popen[bytes]]] = deque()
        output: dict[int, tuple[bytes, bytes]] = {}
        fed: set[int] = set()
        try:
            while waiting or running:
                while waiting and len(running) < self._workers:
                    index = waiting.popleft()
                    running.append((index, self._start()))
                head = running[0][0]
                while head not in output:
                    # Every running worker's pipes are served in turn, so none blocks on a full
                    # pipe (input to a worker that writes a lot to its standard error first).
                    for index, process in running:
                        if index not in output:
                            message = None if index in fed else encoded[index]
                            fed.add(index)
                            _serve(process, message, index, output)
                index, process = running.popleft()
                try:
                    answers[index] = _receive(process, *output.pop(index))
                finally:
                    _finish(process)
        finally:
            for _, process in running:
                _finish(process)
        return answers

    def _start(self) -> subprocess.Popen[bytes]:
        try:
            return subprocess.Popen(
                self._command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
        except OSError as error:
            raise WorkComputingError(f"a worker process could not be started: {error}") from error


def _serve(
    process: subprocess.Popen[bytes],
    message: bytes | None,
    index: int,
    output: dict[int, tuple[bytes, bytes]],
) -> None:
    """Give the worker its packet (the first time) and take what it has written, for a short
    while. Once it has exited and its pipes are empty, its output is kept in `output`. A worker
    that is already gone shows in `_receive`, by its exit code."""
    try:
        output[index] = process.communicate(message, timeout=_SLICE)
    except subprocess.TimeoutExpired:
        pass  # still running: its pipes are served again on the next round
    except OSError:
        output[index] = (b"", b"")  # a broken pipe: the worker died before it read the packet


def _receive(process: subprocess.Popen[bytes], answer: bytes, complaint: bytes) -> str:
    """The worker's answer, from its finished process."""
    code = process.wait()
    if code != 0 or not answer:
        detail = complaint.decode("utf-8", errors="replace").strip()[-500:]
        raise WorkComputingError(f"a worker process exited with code {code}: {detail}")
    try:
        return answer.decode("utf-8")
    except UnicodeDecodeError as error:
        raise WorkComputingError(
            f"a worker answered with text that is not UTF-8: {error}"
        ) from error


def _finish(process: subprocess.Popen[bytes]) -> None:
    """Kill the process if it is still running, wait for it and close its pipes."""
    if process.poll() is None:
        process.kill()
    process.wait()
    for stream in (process.stdin, process.stdout, process.stderr):
        if stream is not None and not stream.closed:
            try:
                stream.close()
            except OSError:
                pass  # a pipe that is already broken


def _decode(text: str) -> dto.PacketResult | dto.Refusal:
    """The packet result in a worker's answer. Its version is checked before the body is
    decoded. A refusal has one form in every version, so one is read whatever its version."""
    try:
        version = wire.read_version(text)
        if version == wire.PACKET_VERSION:
            return wire.decode_result(text)
        answer = wire.decode_result(text)
    except wire.PacketRefused as refused:
        raise WorkComputingError(
            f"a worker's answer could not be read: {refused.reason}"
        ) from refused
    if isinstance(answer, dto.Refusal):
        return answer
    raise WorkComputingError(
        f"a worker answered in version {version}, and this adapter reads "
        f"version {wire.PACKET_VERSION}"
    )
