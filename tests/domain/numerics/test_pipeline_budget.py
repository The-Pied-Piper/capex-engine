"""A coarse time budget for the whole pipeline: it fails on a large regression only."""

import time
from decimal import Decimal

from capex_engine.domain.model import Currency, Money
from tests.domain.numerics.pipeline_benchmark import run_portfolio

BUDGET_SECONDS = 240.0
"""About five times what the run takes on the machine in docs/architecture.md ("Measured": 44 s
with the cumulative view priced by date, which takes most of it), so a
slower or busier machine passes and only a large slowdown (a step that went from linear to
quadratic, say) fails. The tight numbers are in the benchmark, not here."""


def test_hundred_assets_over_thirty_years_stay_within_the_budget() -> None:
    """100 assets, 30 years daily, 30 annual periods, a certain 3% inflation, on a money grid
    of about 10,000 points (a money step of $3,000)."""
    start = time.perf_counter()
    result = run_portfolio(
        assets=100,
        money_step=Money(Decimal(3000), Currency("USD")),
        uncertain_inflation=False,
        inflation_points=1,
    )
    elapsed = time.perf_counter() - start
    assert result["scenarios"] == 1
    assert elapsed < BUDGET_SECONDS, f"took {elapsed:.0f} s, budget {BUDGET_SECONDS:.0f} s"
