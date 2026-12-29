"""A worker process for `pipeline_benchmark` with `--workers`: `python -m
tests.compute.domain.benchmark_worker <folder>`.

The benchmark's uncertain inflation is a uniform rate, which only a test knows: it is not in the
shared base's fixed lookup, so a real worker cannot read it from a packet. This worker adds it to
the lookup in its own process (the one place a test reaches into the lookup), and gives its
kernel to the compute service. Otherwise it is the real worker: the packet worker over the folder
store.
"""

from __future__ import annotations

import sys
from types import MappingProxyType

from capex_engine.adapters.compute.driven.folder_stage_store import FolderStageStore
from capex_engine.adapters.compute.driver.packet_worker import PacketWorker
from capex_engine.base import lookup
from capex_engine.compute.application.services.compute_service import ComputeService
from tests.compute.domain.pipeline_benchmark import UniformRate, kernels


def main(folder: str) -> int:
    families = dict(lookup._FAMILIES)
    families["uniform-rate"] = lookup._Entry(lambda params: UniformRate(0.0, 0.06), ())
    lookup._FAMILIES = MappingProxyType(families)
    PacketWorker(ComputeService(kernels(), FolderStageStore(folder))).run(
        sys.stdin.buffer, sys.stdout
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
