"""The driver port for computing stages: the compute hexagon's API.

One operation for each stage, each taking that stage's request and giving its result, and one
that discards what a run kept. A calculation that fails comes back as data in the result, not
as an exception.
"""

from __future__ import annotations

from typing import Protocol

from capex_engine.compute.domain.requests import (
    DiscardRequest,
    Stage0Request,
    Stage1Request,
    Stage2Request,
)
from capex_engine.compute.domain.results import (
    DiscardResult,
    Stage0Result,
    Stage1Result,
    Stage2Result,
)


class StageComputing(Protocol):
    """Runs the stages of a forecast, one request at a time."""

    def size_grids(self, request: Stage0Request) -> Stage0Result:
        """Stage 0: size the grids from every asset and the inflation."""
        ...

    def price_assets(self, request: Stage1Request) -> Stage1Result:
        """Stage 1: price a bundle of assets at one inflation point and keep the result.

        Only an acknowledgement with the result's key comes back.
        """
        ...

    def total_report_date(self, request: Stage2Request) -> Stage2Result:
        """Stage 2: total one report period and view from the stage 1 results it names."""
        ...

    def discard_run(self, request: DiscardRequest) -> DiscardResult:
        """Remove everything kept for the run."""
        ...
