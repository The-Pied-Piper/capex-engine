"""Which stored item of each stage 1 result a stage 2 request reads."""

from __future__ import annotations

import dataclasses

import pytest

from capex_engine.compute.domain import pipeline
from capex_engine.compute.domain.periods import timeline
from capex_engine.compute.domain.requests import (
    ReportPeriod,
    Stage1Part,
    Stage2Request,
    StageSettings,
    TimeStep,
    View,
)
from capex_engine.compute.domain.results import MoneyGrid
from tests.compute.support import settings


def ask(config: StageSettings, period: int, view: View) -> Stage2Request:
    return Stage2Request(
        "run", config, MoneyGrid(1.0, 10), 1, period, view, (Stage1Part("k", 0, 1.0, ("a",)),)
    )


def test_it_is_the_view_and_the_period_end_that_owns_the_period() -> None:
    config = settings()
    line = timeline(config)
    for view in View:
        for period in range(len(line.periods)):
            assert pipeline.stage2_item(ask(config, period, view)) == (view, line.owner[period])


def test_a_period_with_no_end_of_its_own_reads_nothing_in_the_per_period_view() -> None:
    coarse = dataclasses.replace(
        settings(horizon=5, report_period=ReportPeriod.MONTH), time_step=TimeStep.WEEK
    )
    bare = [j for j, owned in enumerate(timeline(coarse).owned) if not owned]
    assert bare
    assert pipeline.stage2_item(ask(coarse, bare[0], View.PER_PERIOD)) is None
    # the cumulative view always reads the item of the last end at or before the period
    assert pipeline.stage2_item(ask(coarse, bare[0], View.CUMULATIVE)) is not None


def test_a_period_that_does_not_exist_is_refused() -> None:
    config = settings()
    with pytest.raises(ValueError, match="does not exist"):
        pipeline.stage2_item(ask(config, len(timeline(config).periods), View.CUMULATIVE))
    with pytest.raises(ValueError, match="does not exist"):
        pipeline.stage2_item(ask(config, -1, View.CUMULATIVE))
