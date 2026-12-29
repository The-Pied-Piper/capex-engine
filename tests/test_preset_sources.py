"""The CI check that every preset number has a source and every fitted figure is reproducible.

`check_packs` reads the packs it is given and returns one message per problem, each naming the
preset. The real test runs it over `registrations.PACKS`; the other tests feed it deliberately
broken packs to prove it fails.
"""

from __future__ import annotations

import math
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from capex_engine.adapters.forecast.driven.yaml_preset_source import (
    PresetFileError,
    YamlPresetSource,
)
from capex_engine.base.distribution import Distribution
from capex_engine.base.values import Duration, Money, Rate
from capex_engine.composition import forecast_registrations as registrations
from capex_engine.composition.forecast_factory import build_families
from capex_engine.composition.preset_packs import PresetPacks
from capex_engine.forecast.domain.figures import Quantiles
from capex_engine.forecast.domain.fitting import DistributionFamily, FamilyRegistry
from capex_engine.forecast.domain.presets import Preset
from tests.composition.test_preset_packs import PACK, make_pack

MAX_MISFIT = 0.05
"""The largest misfit a fitted preset may have (see architecture.md, Published figures)."""

REL_TOL = 0.01
"""How far the stored curve's P10, P50 and P90 may be from a fresh fit's (architecture.md)."""


def _percentile(
    dist: Distribution[Any], probability: float, like: Duration | Money | Rate
) -> float:
    """The value at `probability`, found by bisecting `cdf` (the protocol has no `quantile`).

    `like` says what kind of value to ask `cdf` about: a Duration (in days), Money or a Rate.
    """

    def ask(x: float) -> float:
        value = Decimal(repr(x))
        if isinstance(like, Money):
            return dist.cdf(Money(value, like.currency))
        return dist.cdf(Duration(value) if isinstance(like, Duration) else value)

    low, high = 0.0, 1.0
    while ask(high) < probability and high < 1e12:
        high *= 2
    for _ in range(200):
        mid = (low + high) / 2
        low, high = (mid, high) if ask(mid) < probability else (low, mid)
    return high


def _fit_problems(preset: Preset, families: FamilyRegistry) -> list[str]:
    problems: list[str] = []
    for name, quantiles in preset.origin.fitted_from.items():
        stored = preset.lifetime if name == "lifetime" else preset.cost
        where = f"{preset.id}: {name}"
        family: DistributionFamily[Duration | Money] = families.get(stored.family)
        try:
            fit = family.fit_quantiles(quantiles)  # type: ignore[arg-type]
        except (TypeError, ValueError) as exc:
            problems.append(f"{where}: fitting {stored.family!r} to fitted_from failed: {exc}")
            continue
        if fit is None:
            problems.append(f"{where}: family {stored.family!r} cannot be fitted")
            continue
        if fit.misfit > MAX_MISFIT:
            problems.append(f"{where}: misfit {fit.misfit:.3f} is above {MAX_MISFIT}")
        for probability in (0.1, 0.5, 0.9):
            got = _percentile(stored, probability, quantiles.p50)
            want = _percentile(fit.distribution, probability, quantiles.p50)
            if not math.isclose(got, want, rel_tol=REL_TOL):
                problems.append(
                    f"{where}: P{round(probability * 100)} is {got:g} but fitting fitted_from "
                    f"gives {want:g}"
                )
    return problems


def check_packs(packs: PresetPacks, families: FamilyRegistry) -> list[str]:
    """Every problem in `packs`, each naming the preset. Empty when all is well.

    A pack file that fails to load gives one message, since nothing can be read from it.
    """
    try:
        source = YamlPresetSource(packs.roots())
    except PresetFileError as exc:  # a missing source or blank estimate note fails to load
        return [str(exc)]
    problems: list[str] = []
    for info in source.packs():
        for preset in source.presets(info.name):
            origin = preset.origin
            for src in origin.sources:
                for field in ("title", "url"):
                    if not getattr(src, field).strip():
                        problems.append(f"{preset.id}: source.{field} is blank")
            for name in ("lifetime", "cost"):
                if not any(name in src.covers for src in origin.sources):
                    problems.append(f"{preset.id}: no source covers the {name}")
            for name, note in origin.estimates.items():
                if not note.strip():
                    problems.append(f"{preset.id}: estimate note for {name} is blank")
            problems.extend(_fit_problems(preset, families))
    return problems


def test_every_shipped_preset_has_a_source_and_reproducible_fits() -> None:
    assert check_packs(registrations.PACKS, build_families()) == []


def _check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, yaml_text: str) -> list[str]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    pack = make_pack(tmp_path, monkeypatch, "broken_pack")
    (Path(pack.__path__[0]) / "presets.yaml").write_text(yaml_text, encoding="utf-8")
    return check_packs(PresetPacks((pack,)), build_families())


def test_a_good_fixture_passes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert _check(tmp_path, monkeypatch, PACK) == []


def test_a_preset_without_a_source_fails_and_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = PACK.replace(
        '    source: { title: "Test", url: "https://example.com", retrieved: 2026-11-20 }\n', ""
    )
    problems = _check(tmp_path, monkeypatch, text)
    assert len(problems) == 1
    assert "temp.widget" in problems[0]
    assert "source" in problems[0]


@pytest.mark.parametrize(
    "source",
    [
        '{ title: "", url: "https://example.com", retrieved: 2026-11-20 }',
        '{ title: "Test", url: "https://example.com" }',
        '{ title: "Test", retrieved: 2026-11-20 }',
    ],
)
def test_a_source_with_a_missing_field_fails_and_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source: str
) -> None:
    text = PACK.replace(
        '{ title: "Test", url: "https://example.com", retrieved: 2026-11-20 }', source
    )
    problems = _check(tmp_path, monkeypatch, text)
    assert len(problems) == 1
    assert "temp.widget" in problems[0]


def test_a_blank_estimate_note_fails_and_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = PACK.replace(
        "      params: { shape: 3.0, scale: 8.0y }\n",
        '      params: { shape: 3.0, scale: 8.0y }\n      estimate: "  "\n',
    )
    problems = _check(tmp_path, monkeypatch, text)
    assert len(problems) == 1
    assert "temp.widget" in problems[0]
    assert "estimate" in problems[0]


def _fitted(params: str, p10: str = "4y", p50: str = "6y", p90: str = "9y") -> str:
    return PACK.replace(
        "      params: { shape: 3.0, scale: 8.0y }\n",
        f"      params: {params}\n      fitted_from: {{ p10: {p10}, p50: {p50}, p90: {p90} }}\n",
    )


def _right_params() -> str:
    weibull: DistributionFamily[Duration] = build_families().get("weibull")
    fit = weibull.fit_quantiles(
        Quantiles(Duration.from_years(4), Duration.from_years(6), Duration.from_years(9))
    )
    assert fit is not None
    params = fit.distribution.params()
    scale = params["scale"]
    assert isinstance(scale, Duration)
    return f"{{ shape: {params['shape']}, scale: {scale.days / Decimal('365.25')}y }}"


def test_params_that_match_their_fitted_from_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _check(tmp_path, monkeypatch, _fitted(_right_params())) == []


def test_params_that_do_not_match_fitted_from_fail_and_are_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    problems = _check(tmp_path, monkeypatch, _fitted("{ shape: 3.0, scale: 8.0y }"))
    assert problems
    assert all("temp.widget: lifetime" in p for p in problems)
    assert any(" is " in p and "fitting fitted_from gives" in p for p in problems)


def test_a_misfit_above_the_limit_fails_and_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # P10, P50 and P90 that no Weibull can match: P10 and P50 close, P90 far away.
    text = _fitted("{ shape: 3.0, scale: 8.0y }", p10="5y", p50="5.1y", p90="30y")
    problems = _check(tmp_path, monkeypatch, text)
    assert any("temp.widget: lifetime: misfit" in p for p in problems)


def _check_fit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, years: tuple[str, str, str], params: str
) -> list[str]:
    text = _fitted(params, p10=years[0], p50=years[1], p90=years[2])
    return _check(tmp_path, monkeypatch, text)


def test_the_curves_are_compared_at_their_percentiles_not_their_params(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Fitting 8/9/10y gives shape 13.99. Shape 14.2 is 1.5% off but the curve barely moves.
    ok = _check_fit(tmp_path, monkeypatch, ("8y", "9y", "10y"), "{ shape: 14.2, scale: 9.35y }")
    assert ok == []


def test_percentiles_just_inside_and_just_outside_one_percent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    years = ("4y", "6y", "9y")
    # The exact fit is shape 3.86576 and scale 6.99706y; scale moves every percentile equally.
    inside = _check_fit(tmp_path, monkeypatch, years, "{ shape: 3.86576, scale: 7.03y }")
    assert inside == []
    outside = _check_fit(tmp_path / "x", monkeypatch, years, "{ shape: 3.86576, scale: 7.08y }")
    assert any("P50" in p and "temp.widget: lifetime" in p for p in outside)
    # Params within 1% of the fit but P10 1.5% off: the percentile rule fails it.
    assert _check_fit(tmp_path / "y", monkeypatch, years, "{ shape: 3.83, scale: 6.93y }")


def test_misfit_just_under_and_just_over_the_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Each uses its own fitted params, so the misfit is the only problem.
    under = _check_fit(
        tmp_path, monkeypatch, ("4y", "6y", "9.25y"), "{ shape: 3.74846, scale: 7.0953y }"
    )
    assert under == []
    over = _check_fit(
        tmp_path / "x", monkeypatch, ("4y", "6y", "9.3y"), "{ shape: 3.72621, scale: 7.1148y }"
    )
    assert len(over) == 1
    assert "misfit" in over[0]


@pytest.mark.parametrize(
    ("params", "named"),
    [
        ("{ shape: 3.778, scale: 6.997y }", "P10"),
        ("{ shape: 3.7925, scale: 7.05y }", "P90"),
    ],
)
def test_each_of_p10_and_p90_is_checked_on_its_own(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, params: str, named: str
) -> None:
    problems = _check_fit(tmp_path, monkeypatch, ("4y", "6y", "9y"), params)
    assert len(problems) == 1
    assert named in problems[0]
    assert "temp.widget: lifetime" in problems[0]
