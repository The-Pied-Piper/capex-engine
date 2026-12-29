"""The worked example of docs/architecture.md, "Calling the engine from a service"."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from capex_engine.api.dto import (
    DistributionDto,
    EventEntry,
    ForecastRequest,
    NamedValueDto,
    SettingsEntry,
    ValueDto,
)
from capex_engine.composition.forecast_factory import build_forecast_hexagon
from tests.forecast_support import in_process

DOC = Path(__file__).resolve().parent.parent / "docs" / "architecture.md"


def example_source() -> str:
    text = DOC.read_text(encoding="utf-8")
    section = text.split("## Calling the engine from a service", 1)[1]
    block = re.search(r"```python\n(.*?)```", section, re.S)
    assert block
    return block.group(1)


def test_the_example_in_the_docs_runs_and_reads_a_response() -> None:
    """Runs the code block of the section, with the in-process dispatcher in place of workers."""
    source = example_source().replace(
        "build_forecast_hexagon()", "build_forecast_hexagon(work=in_process())"
    )
    namespace: dict[str, Any] = {"in_process": in_process}
    exec(compile(source, "architecture.md", "exec"), namespace)  # noqa: S102
    last = namespace["response"].cumulative[-1]
    assert last.currency == "USD"
    assert Decimal(last.expected) > 0
    assert last.table[0].probability == 0.0 and last.table[-1].probability == 1.0
    assert Decimal(namespace["p95"].amount) > Decimal(last.expected)


def test_the_example_request_means_what_the_docs_say() -> None:
    """2922 days is 8 years, and 1000000 cents is 10,000.00 USD."""
    hexagon = build_forecast_hexagon(work=in_process())
    request = ForecastRequest(
        events=(
            EventEntry(
                id="roof",
                name="Roof",
                lifetime=DistributionDto(
                    "weibull",
                    (
                        NamedValueDto("shape", ValueDto("number", number=3.0)),
                        NamedValueDto("scale", ValueDto("duration", text="2922")),
                    ),
                ),
                cost=DistributionDto(
                    "dirac",
                    (NamedValueDto("value", ValueDto("money", text="1000000", currency="USD")),),
                ),
                cost_as_of=date(2030, 1, 1),
            ),
        ),
        settings=SettingsEntry(start=date(2030, 1, 1), horizon_days="1826", currency="USD"),
    )
    last = hexagon.request_adapter.forecast(request).cumulative[-1]
    # about a quarter of a roof's 10,000.00 USD over 5 of its 8 years, inflated 2% a year
    assert Decimal("100000") < Decimal(last.expected) < Decimal("500000")
