"""Composition root of a local worker process: `python -m capex_engine.composition.worker_main
<folder>`.

It builds the compute hexagon with `compute_factory`, gives it the folder store (the folder is
the argument), builds the packet worker in front of it, and answers the one packet on standard
input with one result on standard output. The process then exits: nothing keeps running.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path

from capex_engine.adapters.compute.driven.folder_stage_store import FolderStageStore
from capex_engine.adapters.compute.driver.packet_worker import PacketWorker
from capex_engine.composition import compute_factory


def build_worker(folder: Path) -> PacketWorker:
    """A packet worker over a compute service that keeps its stage results in `folder`."""
    return PacketWorker(compute_factory.build_compute_service(FolderStageStore(folder)))


def main(argv: Sequence[str]) -> int:
    """Read one packet from standard input and write its answer to standard output."""
    if len(argv) != 1:
        sys.stderr.write("usage: python -m capex_engine.composition.worker_main <folder>\n")
        return 2
    answer = build_worker(Path(argv[0])).handle(sys.stdin.buffer.read().decode("utf-8"))
    sys.stdout.write(answer)
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
