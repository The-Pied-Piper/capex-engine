"""Speed and memory of `forecast()` for a portfolio of assets over 30 years, daily.

Not a test and not run by pytest (the name does not start with `test_`). Run it from the
repository root, one case per process, so the peak memory it prints belongs to that case alone:

    uv run python -m tests.compute.domain.pipeline_benchmark --assets 100 --money-step 3000
    uv run python -m tests.compute.domain.pipeline_benchmark --assets 100 --money-step 600
    uv run python -m tests.compute.domain.pipeline_benchmark --assets 100 --money-step 3000 \\
        --uncertain-inflation --inflation-points 4
    uv run python -m tests.compute.domain.pipeline_benchmark --assets 100 --uncertain-inflation
    uv run python -m tests.compute.domain.pipeline_benchmark --assets 10

    uv run python -m tests.compute.domain.pipeline_benchmark --assets 100 --money-step 3000 \\
        --uncertain-inflation --inflation-points 4 --workers 3 --bundle-size 25

Without `--workers` the units run one after the other in this process, through the in-process
dispatcher; with it, in real worker processes that many at a time (the peak memory it prints is
then this process's, not the workers'). Without `--money-step` the step is the automatic one.
`--views` builds one view only. It prints the money grid's size, the time `forecast()` took, the
expected spend and the 50%, 95% and 99% quantiles of the cumulative spend at the horizon (to
compare accuracy across money steps), and the peak memory. The results, and the machine they
were taken on, are in docs/architecture.md ("Measured").

The portfolio is made of the asset number, so a run is the same every time: Weibull lifetimes
(shape 1.5 to 4, scale 8 to 24 years), current ages of 0 to 9 years, certain replacement costs of
$5,000 to $20,000, one unit per event, and annual reporting periods. The "uncertain
inflation" economy is a rate spread evenly over 0% to 6% a year; otherwise it is a certain 3%.
"""

import argparse
import math
import os
import platform
import resource
import sys
import tempfile
import time
from collections.abc import Mapping
from datetime import date
from decimal import Decimal

import numpy as np

from capex_engine.adapters.forecast.driven.worker_process_dispatcher import (
    WorkerProcessDispatcher,
)
from capex_engine.base.distribution import Distribution, Param
from capex_engine.base.families.dirac import Dirac
from capex_engine.base.families.weibull import Weibull
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.composition.forecast_factory import DEFAULT_BUNDLE_SIZE
from capex_engine.compute.domain.discretiser import discretise_lifetimes
from capex_engine.compute.domain.dollars import money_grid, spend_bound
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.kernel import KernelRegistry
from capex_engine.compute.domain.pmf import Pmf
from capex_engine.compute.domain.quadrature import factor_bounds, inflation_scenarios
from capex_engine.compute.domain.renewal import replacement_counts
from capex_engine.distributions.dirac.numerics import DiracKernel
from capex_engine.distributions.weibull.numerics import WeibullKernel
from capex_engine.forecast.application.services.forecast_service import ForecastService
from capex_engine.forecast.domain.enums import Renewal, View
from capex_engine.forecast.domain.events import CapexEvent
from capex_engine.forecast.domain.forecast import ReserveForecast
from capex_engine.forecast.domain.inflation import InflationModel
from capex_engine.forecast.domain.portfolio import Portfolio
from capex_engine.forecast.domain.settings import ForecastSettings
from tests.forecast_support import defaults, forecast, to_draft

USD = Currency("USD")
TOLERANCE = 1e-9
START = date(2030, 1, 1)
YEARS = 30


class UniformRate:
    """A rate spread evenly over [low, high] a year: the stand-in for an uncertain inflation."""

    family = "uniform-rate"

    def __init__(self, low: float, high: float) -> None:
        self.low, self.high = low, high

    def cdf(self, x: Rate) -> float:
        return float(np.clip((float(x) - self.low) / (self.high - self.low), 0.0, 1.0))

    def params(self) -> Mapping[str, Param]:
        return {}


class UniformRateKernel:
    def discretise(self, dist: Distribution[Rate], grid: Grid) -> Pmf:
        assert isinstance(dist, UniformRate)
        cdf = np.clip((grid.points() - dist.low) / (dist.high - dist.low), 0.0, 1.0)
        return Pmf(grid, np.diff(cdf, prepend=0.0))


def kernels() -> KernelRegistry:
    registry = KernelRegistry()
    registry.register("dirac", DiracKernel())
    registry.register("weibull", WeibullKernel())
    registry.register("uniform-rate", UniformRateKernel())
    return registry


SHAPES = ("mixed", "units", "few-large")
"""`mixed`: the default, `assets` events of one unit each at $5,000 to $20,000. `units`: the same
events with 50 identical units each. `few-large`: costs of $200,000 to $800,000 (so a coarser
automatic step, in dollars, and a much smaller grid)."""


def build_portfolio(assets: int, uncertain_inflation: bool, shape: str = "mixed") -> Portfolio:
    """The benchmark portfolio: `assets` events made from their number, one unit each."""
    scale = 40 if shape == "few-large" else 1
    units = 50 if shape == "units" else 1
    events = tuple(
        CapexEvent(
            id=f"asset-{i}",
            name=f"asset-{i}",
            lifetime=Weibull(1.5 + 0.5 * (i % 6), Duration.from_years(8 + i * 7 % 17)),
            cost=Dirac(Money(Decimal((5000 + i * 1237 % 15000) * scale), USD)),
            cost_as_of=START,
            current_age=Dirac(Duration.from_years(i % 10)),
            quantity=units,
            category=None,
            renewal=Renewal.LIKE_NEW,
            origin=None,
        )
        for i in range(assets)
    )
    economy: Distribution[Rate] = (
        UniformRate(0.0, 0.06) if uncertain_inflation else Dirac(Rate(Decimal("0.03")))
    )
    return Portfolio(events, InflationModel(economy=economy, categories={}))


def run_portfolio(
    assets: int,
    money_step: Money | None,
    uncertain_inflation: bool,
    inflation_points: int,
    views: frozenset[View] = frozenset(View),
    shape: str = "mixed",
    workers: int | None = None,
    bundle_size: int | None = None,
) -> dict[str, float]:
    """Run `forecast()` for `assets` events over 30 years, daily, in annual periods; return
    the seconds it took, the money grid's size, the scenarios' number and, for the last
    cumulative period, the expected spend and the 50%, 95% and 99% quantiles (in dollars)."""
    registry = kernels()
    portfolio = build_portfolio(assets, uncertain_inflation, shape)
    settings = ForecastSettings(
        start=START,
        horizon=Duration.from_years(YEARS),
        currency=USD,
        money_step=money_step,
        tail_tolerance=TOLERANCE,
        inflation_points=inflation_points,
        views=views,
    )
    # the money grid's size, found the way `forecast()` finds it (about a second for 100 events)
    time_grid = Grid(Unit.TIME, 1.0, math.ceil(settings.horizon.days) + 1)
    scenarios = inflation_scenarios(
        portfolio.inflation.economy, {}, [None], registry, inflation_points, TOLERANCE
    )
    smallest, largest = factor_bounds((s.economy for s in scenarios), time_grid, START, START)
    bounds = []
    for event in portfolio.events:
        lifetimes = discretise_lifetimes(
            event.lifetime, event.current_age, registry, time_grid, TOLERANCE
        )
        counts = replacement_counts(lifetimes, TOLERANCE)
        bounds.append(
            spend_bound(event.cost, counts, event.quantity, registry, TOLERANCE).inflated(
                smallest, largest
            )
        )
    grid = money_grid(bounds, money_step, USD)

    mark = time.perf_counter()
    if workers is None:
        result = forecast(portfolio, settings, registry)
    else:
        result = forecast_with_workers(portfolio, settings, workers, bundle_size)
    found = {
        "seconds": time.perf_counter() - mark,
        "money points": float(grid.size),
        "scenarios": float(len(scenarios)),
    }
    if result.cumulative:
        last = result.cumulative[-1]
        found["expected"] = float(last.expected.amount)
        for level in (0.5, 0.95, 0.99):
            found[f"P{level * 100:.0f}"] = float(last.quantile(level).amount)
    return found


def forecast_with_workers(
    portfolio: Portfolio, settings: ForecastSettings, workers: int, bundle_size: int | None
) -> ReserveForecast:
    """The forecast through the real worker-process dispatcher and real worker processes
    (`tests.compute.domain.benchmark_worker`), `workers` at a time."""
    with tempfile.TemporaryDirectory() as folder:
        dispatcher = WorkerProcessDispatcher(
            sys.executable, "tests.compute.domain.benchmark_worker", folder, workers
        )
        service = ForecastService(dispatcher, defaults(), bundle_size or DEFAULT_BUNDLE_SIZE)
        return service.forecast(to_draft(portfolio), settings)


def machine() -> str:
    return (
        f"{os.cpu_count()} CPUs, {platform.machine()}, {platform.system()}, "
        f"Python {platform.python_version()}, NumPy {np.__version__}"
    )


def peak_megabytes() -> float:
    """The most memory this process has held (Linux reports kilobytes)."""
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--assets", type=int, default=100)
    parser.add_argument("--money-step", type=Decimal, default=None, help="in dollars")
    parser.add_argument("--uncertain-inflation", action="store_true")
    parser.add_argument("--inflation-points", type=int, default=16)
    parser.add_argument("--shape", choices=SHAPES, default="mixed")
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="run through worker processes, this many at a time (default: in this process)",
    )
    parser.add_argument("--bundle-size", type=int, default=None, help="assets in a stage 1 unit")
    parser.add_argument("--views", choices=["both", "per-period", "cumulative"], default="both")
    args = parser.parse_args()
    views = {
        "both": frozenset(View),
        "per-period": frozenset({View.PER_PERIOD}),
        "cumulative": frozenset({View.CUMULATIVE}),
    }[args.views]

    print(f"machine: {machine()}")
    step = None if args.money_step is None else Money(args.money_step, USD)
    result = run_portfolio(
        args.assets,
        step,
        args.uncertain_inflation,
        args.inflation_points,
        views,
        args.shape,
        args.workers,
        args.bundle_size,
    )
    print(f"money grid {result['money points']:.0f} points, {result['scenarios']:.0f} scenarios")
    print(f"forecast() took {result['seconds']:.1f} s")
    for name in ("expected", "P50", "P95", "P99"):
        if name in result:
            print(f"  cumulative at the horizon, {name}: ${result[name]:,.0f}")
    print(f"peak memory {peak_megabytes():.0f} MB")


if __name__ == "__main__":
    main()
