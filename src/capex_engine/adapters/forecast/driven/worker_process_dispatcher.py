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
workers, and optionally the environment the workers start with (the caller's environment if
none is given): the composition root uses it to limit the thread pools of the maths libraries,
since this module does not read the environment itself. A worker is started as
`<python> -m <worker> <folder>`.
"""

from __future__ import annotations

import subprocess
import threading
import uuid
from collections import deque
from collections.abc import Mapping, Sequence
from typing import cast

from capex_engine.adapters.forecast import packet_mapping
from capex_engine.forecast.application.ports.driven.work_computing import WorkComputingError
from capex_engine.forecast.domain.work_units import WorkUnit
from capex_engine.packets import dto, wire


class WorkerProcessDispatcher:
    """Implements `WorkComputing` with one worker process for each work unit."""

    def __init__(
        self,
        python: str,
        worker: str,
        folder: str,
        workers: int,
        environment: Mapping[str, str] | None = None,
    ) -> None:
        if workers < 1:
            raise ValueError(f"workers must be at least 1, got {workers}")
        self._command = (python, "-m", worker, folder)
        self._workers = workers
        self._environment = None if environment is None else dict(environment)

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
        running: deque[_Worker] = deque()
        try:
            while waiting or running:
                while waiting and len(running) < self._workers:
                    index = waiting.popleft()
                    worker = _Worker(index, self._start())
                    running.append(worker)  # before its thread starts, so a failure kills it
                    worker.begin(encoded[index])
                head = running[0]
                answers[head.index] = _receive(head.process, *head.output())
                running.popleft()
                _finish(head.process)
        finally:
            for worker in running:
                worker.finish()
        return answers

    def _start(self) -> subprocess.Popen[bytes]:
        try:
            return subprocess.Popen(
                self._command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=self._environment,
            )
        except OSError as error:
            raise WorkComputingError(f"a worker process could not be started: {error}") from error


class _Worker:
    """A running worker process and the thread that gives it its packet and reads both its pipes
    (`communicate`), so that it never blocks on a full pipe. A plain thread, not a pool: a pool
    refuses new work once the main thread has finished, and a forecast may run in a thread."""

    def __init__(self, index: int, process: subprocess.Popen[bytes]) -> None:
        self.index = index
        self.process = process
        self._result: tuple[bytes, bytes] | None = None
        self._thread = threading.Thread(target=self._run)
        self._message = b""

    def begin(self, message: bytes) -> None:
        self._message = message
        try:
            self._thread.start()
        except RuntimeError as error:
            raise WorkComputingError(f"a worker could not be served: {error}") from error

    def finish(self) -> None:
        """Kill the process, wait for its thread (which then returns, the pipes being at their
        end), and only then close the pipes: a thread still inside `communicate` would otherwise
        use a pipe number that a later worker has been given."""
        if self.process.poll() is None:
            self.process.kill()
        if self._thread.ident is not None:
            self._thread.join()
        _finish(self.process)

    def output(self) -> tuple[bytes, bytes]:
        """The worker's standard output and standard error, once it has finished writing."""
        self._thread.join()
        return self._result if self._result is not None else (b"", b"")

    def _run(self) -> None:
        try:
            self._result = self.process.communicate(self._message)
        except (OSError, ValueError):
            pass  # the pipes were closed under it (the worker was killed): no output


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
