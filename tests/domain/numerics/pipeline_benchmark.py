"""Speed and memory of steps 1 to 5 for a portfolio of assets over 30 years, daily.

Not a test and not run by pytest (the name does not start with `test_`). Run it from the
repository root, one case per process, so the peak memory it prints belongs to that case alone:

    uv run python -m tests.domain.numerics.pipeline_benchmark portfolio --assets 100 \\
        --money-step 600
    uv run python -m tests.domain.numerics.pipeline_benchmark portfolio --assets 100 \\
        --money-step 3000 --uncertain-inflation --inflation-points 4
    uv run python -m tests.domain.numerics.pipeline_benchmark portfolio --assets 100 \\
        --money-step 3000
    uv run python -m tests.domain.numerics.pipeline_benchmark portfolio --assets 100 \\
        --money-step 10000 --uncertain-inflation
    uv run python -m tests.domain.numerics.pipeline_benchmark portfolio --assets 10
    uv run python -m tests.domain.numerics.pipeline_benchmark convolution --points 18

`portfolio` times each step and prints the money grid and the peak memory. `convolution` times
`combine_spend` alone on a money grid of 2^`points` points. The results, and the machine they
were taken on, are in docs/architecture.md ("Measured").

The portfolio is made of the asset number, so a run is the same every time: Weibull lifetimes
(shape 1.5 to 4, scale 8 to 24 years), current ages of 0 to 9 years, certain replacement costs of
$5,000 to $20,000, one unit per event, and annual reporting periods. The "uncertain
inflation" economy is a rate spread evenly over 0% to 6% a year; otherwise it is a certain 3%.
"""

from __future__ import annotations

import argparse
import math
import os
import platform
import resource
import time
from collections.abc import Mapping
from datetime import date
from decimal import Decimal

import numpy as np

from capex_engine.distributions.dirac.kernel import DiracKernel
from capex_engine.distributions.dirac.model import Dirac
from capex_engine.distributions.weibull.kernel import WeibullKernel
from capex_engine.distributions.weibull.model import Weibull
from capex_engine.domain.model import (
    Currency,
    Distribution,
    Duration,
    InflationModel,
    Money,
    Param,
    Rate,
)
from capex_engine.domain.numerics import (
    AssetSpend,
    Grid,
    KernelRegistry,
    Lifetimes,
    Pmf,
    ReplacementCounts,
    ScenarioSpend,
    SpendBound,
    Unit,
    asset_spend,
    combine_spend,
    discretise_lifetimes,
    factor_bounds,
    inflate_spend,
    inflation_factors,
    inflation_scenarios,
    money_grid,
    replacement_counts,
    spend_bound,
)

USD = Currency("USD")
TOLERANCE = 1e-9
START = date(2030, 1, 1)
YEARS = 30
STEPS = (
    "1 lifetimes",
    "2 replacement counts",
    "3 dollars per asset",
    "4 inflation scenarios",
    "5 combine",
)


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


def run_portfolio(
    assets: int, money_step: Money | None, uncertain_inflation: bool, inflation_points: int
) -> dict[str, float]:
    """Run steps 1 to 5 for `assets` events over 30 years, daily, in annual periods; return the
    seconds each step took, and the money grid's size and the scenarios' number."""
    registry = kernels()
    time_grid = Grid(Unit.TIME, 1.0, round(YEARS * 365.25) + 1)
    ends = [min(round((j + 1) * 365.25), time_grid.size - 1) for j in range(YEARS)]
    seconds = dict.fromkeys(STEPS, 0.0)
    mark = time.perf_counter()

    def lap(step: str) -> None:
        nonlocal mark
        now = time.perf_counter()
        seconds[step] += now - mark
        mark = now

    lifetimes: list[Lifetimes] = []
    counts: list[ReplacementCounts] = []
    costs: list[Dirac[Money]] = []
    bounds: list[SpendBound] = []
    for i in range(assets):
        lifetime = Weibull(1.5 + 0.5 * (i % 6), Duration.from_years(8 + i * 7 % 17))
        age = Dirac(Duration.from_years(i % 10))
        cost = Dirac(Money(Decimal(5000 + i * 1237 % 15000), USD))
        lifetimes.append(discretise_lifetimes(lifetime, age, registry, time_grid, TOLERANCE))
        lap("1 lifetimes")
        counts.append(replacement_counts(lifetimes[-1], TOLERANCE))
        lap("2 replacement counts")
        costs.append(cost)
        bounds.append(spend_bound(cost, counts[-1], 1, registry, TOLERANCE))
        lap("3 dollars per asset")

    economy: Distribution[Rate] = (
        UniformRate(0.0, 0.06) if uncertain_inflation else Dirac(Rate(Decimal("0.03")))
    )
    scenarios = inflation_scenarios(
        InflationModel(economy=economy, categories={}),
        [None],
        registry,
        inflation_points,
        TOLERANCE,
    )
    lap("4 inflation scenarios")

    smallest, largest = factor_bounds((s.economy for s in scenarios), time_grid, START, START)
    grid = money_grid([b.inflated(smallest, largest) for b in bounds], money_step, USD)
    lap("3 dollars per asset")
    spends: list[AssetSpend] = []
    for i in range(assets):
        cost_pmf = registry.get("dirac").discretise(costs[i], grid)
        spends.append(asset_spend(lifetimes[i], counts[i], cost_pmf, ends, TOLERANCE))
    lap("3 dollars per asset")

    scenario_spends = []
    for scenario in scenarios:
        factors = inflation_factors(scenario.economy, time_grid, START, START)
        inflated = tuple(
            inflate_spend(spend, count, factors, ends, TOLERANCE)
            for spend, count in zip(spends, counts, strict=True)
        )
        scenario_spends.append(ScenarioSpend(scenario.weight, inflated))
    lap("4 inflation scenarios")

    combine_spend(scenario_spends, [1] * assets)
    lap("5 combine")
    return {**seconds, "money points": float(grid.size), "scenarios": float(len(scenarios))}


def run_convolution(points: int) -> float:
    """Seconds per convolution inside `combine_spend` on a money grid of 2^`points` points.

    Two events with one period each make 2 convolutions (one per view, per-period and cumulative).
    """
    size = 1 << points
    grid = Grid(Unit.MONEY, 1.0, size)
    x = np.arange(size, dtype=np.float64)
    bump = np.exp(-(((x - size / 4) / (size / 16)) ** 2))
    pmf = Pmf(grid, bump / bump.sum() * 0.5)
    spend = AssetSpend(per_period=(pmf,), cumulative=(pmf,))
    start = time.perf_counter()
    combine_spend([ScenarioSpend(1.0, (spend, spend))], [1, 1])
    return (time.perf_counter() - start) / 2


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
    commands = parser.add_subparsers(dest="command", required=True)
    portfolio = commands.add_parser("portfolio")
    portfolio.add_argument("--assets", type=int, default=100)
    portfolio.add_argument("--money-step", type=Decimal, default=None, help="in dollars")
    portfolio.add_argument("--uncertain-inflation", action="store_true")
    portfolio.add_argument("--inflation-points", type=int, default=16)
    convolution = commands.add_parser("convolution")
    convolution.add_argument("--points", type=int, required=True, help="log2 of the grid size")
    args = parser.parse_args()

    print(f"machine: {machine()}")
    if args.command == "convolution":
        per = run_convolution(args.points)
        print(f"one convolution on 2^{args.points} points: {per:.3f} s")
    else:
        step = None if args.money_step is None else Money(args.money_step, USD)
        result = run_portfolio(args.assets, step, args.uncertain_inflation, args.inflation_points)
        for name in STEPS:
            print(f"{name:24s} {result[name]:8.2f} s")
        print(f"{'total':24s} {math.fsum(result[n] for n in STEPS):8.2f} s")
        print(
            f"money grid {result['money points']:.0f} points, {result['scenarios']:.0f} scenarios"
        )
    print(f"peak memory {peak_megabytes():.0f} MB")


if __name__ == "__main__":
    main()
