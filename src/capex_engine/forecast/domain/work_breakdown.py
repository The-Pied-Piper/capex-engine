"""The work breakdown: decides the work units of each stage from the portfolio, the settings, the
stage 0 result and, for stage 2, the stage 1 acknowledgements. Pure functions.

Stage 0 is one unit. Stage 1 is one unit for each inflation point and each bundle of assets (the
design fixes one point to a unit). Stage 2 is one unit for each view and report period, built from
the stage 1 acknowledgements: it names each stage 1 result by its key.

Which assets go together, which inflation point and which report date are all decided here, and
nowhere else: the adapters copy one unit to one packet.
"""

from __future__ import annotations

from collections.abc import Sequence

from capex_engine.base.values import Money
from capex_engine.forecast.domain.enums import Period, Step, View
from capex_engine.forecast.domain.events import CapexEvent
from capex_engine.forecast.domain.portfolio import Portfolio
from capex_engine.forecast.domain.settings import ForecastSettings
from capex_engine.forecast.domain.work_units import (
    Stage0Unit,
    Stage1Part,
    Stage1Result,
    Stage1Unit,
    Stage2Unit,
    WorkAsset,
    WorkCategoryOffset,
    WorkGridDescription,
    WorkInflation,
    WorkReportPeriod,
    WorkSettings,
    WorkTimeStep,
    WorkView,
)

_VIEW_ORDER = (View.PER_PERIOD, View.CUMULATIVE)


def work_settings(settings: ForecastSettings) -> WorkSettings:
    """The settings as a work unit carries them."""
    return WorkSettings(
        start=settings.start,
        horizon=settings.horizon,
        currency=settings.currency,
        report_period=WorkReportPeriod(Period(settings.report_period).value),
        views=frozenset(WorkView(v.value) for v in settings.views),
        time_step=WorkTimeStep(Step(settings.time_step).value),
        money_step=settings.money_step,
        tail_tolerance=settings.tail_tolerance,
        inflation_points=settings.inflation_points,
        tail_trim=settings.tail_trim,
        dated_money_points=settings.dated_money_points.__index__(),
        dated_bin_days=settings.dated_bin_days,
    )


def stage0_unit(portfolio: Portfolio, settings: ForecastSettings) -> Stage0Unit:
    """The one stage 0 unit: every asset and the inflation."""
    inflation = portfolio.inflation
    return Stage0Unit(
        settings=work_settings(settings),
        assets=tuple(_asset(e) for e in portfolio.events),
        inflation=WorkInflation(
            inflation.economy,
            tuple(WorkCategoryOffset(name, c.offset) for name, c in inflation.categories.items()),
        ),
    )


def stage1_units(
    portfolio: Portfolio,
    settings: ForecastSettings,
    grids: WorkGridDescription,
    bundle_size: int,
) -> tuple[Stage1Unit, ...]:
    """The stage 1 units: for each inflation point in turn, one unit for each bundle of
    `bundle_size` assets (the last bundle may be smaller), in the order of the portfolio.

    Raises `ValueError` for a bundle size below 1, for stage 0 factors that do not fit the
    assets, and for a cost in a currency other than the forecast's.
    """
    if bundle_size < 1:
        raise ValueError(f"the bundle size must be at least 1, got {bundle_size}")
    events = portfolio.events
    if len(grids.factors) != len(events):
        raise ValueError("stage 0 gave the factors of a different number of assets")
    check_currencies(portfolio, settings)
    unit_settings = work_settings(settings)
    units: list[Stage1Unit] = []
    for point in grids.points:
        for first, last in _bundles(len(events), bundle_size):
            units.append(
                Stage1Unit(
                    settings=unit_settings,
                    assets=tuple(_asset(e) for e in events[first:last]),
                    factors=grids.factors[first:last],
                    money=grids.money,
                    point=point,
                )
            )
    return tuple(units)


def stage2_units(
    settings: ForecastSettings,
    grids: WorkGridDescription,
    stage1: Sequence[Stage1Unit],
    acknowledgements: Sequence[Stage1Result],
) -> tuple[Stage2Unit, ...]:
    """The stage 2 units, built from the stage 1 units (in the order `stage1_units` gave them)
    and their acknowledgements: one for each view and report period, in that order. Each names
    every stage 1 result by its key.

    Raises `ValueError` for an acknowledgement without a key, for a different number of units
    and acknowledgements than the grids ask for, and for a stage 1 unit whose money step differs
    from stage 2's.
    """
    if len(stage1) != len(acknowledgements):
        raise ValueError("every stage 1 unit needs its acknowledgement")
    if len(stage1) % max(1, len(grids.points)) != 0:
        raise ValueError("the stage 1 units do not fit the inflation points")
    per_point = len(stage1) // max(1, len(grids.points))
    parts: list[Stage1Part] = []
    for index, (unit, ack) in enumerate(zip(stage1, acknowledgements, strict=True)):
        if ack.key is None:
            raise ValueError(ack.error or "a stage 1 result has no key")
        if unit.money != grids.money:
            raise ValueError(
                f"stage 1 used a money step of {unit.money.step} on {unit.money.size} points, "
                f"but stage 2 uses {grids.money.step} on {grids.money.size}"
            )
        point = index // per_point
        parts.append(
            Stage1Part(ack.key, point, grids.points[point].weight, tuple(a.id for a in unit.assets))
        )
    unit_settings = work_settings(settings)
    views = [WorkView(v.value) for v in _VIEW_ORDER if v in settings.views]
    return tuple(
        Stage2Unit(
            settings=unit_settings,
            money=grids.money,
            replacements=grids.replacements,
            period=period,
            view=view,
            parts=tuple(parts),
        )
        for view in views
        for period in range(grids.periods)
    )


def _bundles(count: int, size: int) -> list[tuple[int, int]]:
    """The `[first, last)` ranges that split `count` assets into bundles of `size`."""
    return [(first, min(first + size, count)) for first in range(0, count, size)]


def _asset(event: CapexEvent) -> WorkAsset:
    return WorkAsset(
        id=event.id,
        lifetime=event.lifetime,
        cost=event.cost,
        cost_as_of=event.cost_as_of,
        current_age=event.current_age,
        quantity=event.quantity,
        category=event.category,
    )


def check_currencies(portfolio: Portfolio, settings: ForecastSettings) -> None:
    """Raises `ValueError` naming the event for a cost in a currency other than the forecast's."""
    for event in portfolio.events:
        for name, value in event.cost.params().items():
            if isinstance(value, Money) and value.currency != settings.currency:
                raise ValueError(
                    f"event {event.id!r}: cost {name} is in {value.currency} "
                    f"but the forecast is in {settings.currency}"
                )
