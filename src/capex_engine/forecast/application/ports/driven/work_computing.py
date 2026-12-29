"""The driven port for getting work units computed.

`begin()` gives a run id, `compute(run, units)` gives the results of a batch of units and waits
for them, and `end(run)` says the run is over. The port names the work units and their results,
and nothing else of the domain.

A calculation that fails comes back as a result with its `error` set. So does a packet that the
compute side found well formed but invalid, with its own reason: that can only come from a
version mismatch or a fault in a mapping, and the forecast service stops the forecast with an
error and still ends the run. The port's one error type, `WorkComputingError`, is for units that
could not be delivered or answered at all.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from capex_engine.forecast.domain.work_units import WorkUnit


class WorkComputingError(Exception):
    """Units could not be delivered, or no answer came back for them."""


class WorkComputing(Protocol):
    """Where the work units of a forecast are computed. Application never computes them."""

    def begin(self) -> str:
        """A new run id, which names one forecast run."""
        ...

    def compute[R](self, run: str, units: Sequence[WorkUnit[R]]) -> tuple[R, ...]:
        """The result of each unit of the batch, in the order of `units`, once all are done.

        Raises `WorkComputingError` if a unit could not be delivered or answered.
        """
        ...

    def end(self, run: str) -> None:
        """Say that the run is over, so that whatever it kept is removed.

        Raises `WorkComputingError` if that could not be done.
        """
        ...
