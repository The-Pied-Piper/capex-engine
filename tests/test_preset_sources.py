"""The CI check that every preset number has a source and every fitted figure is reproducible.

`check_packs` reads the packs it is given and returns one message per problem, each naming the
preset. The real test runs it over `registrations.PACKS`; the other tests feed it deliberately
broken packs to prove it fails.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from capex_engine import registrations
from capex_engine.adapters.outbound.preset_packs import PresetPacks
from capex_engine.adapters.outbound.yaml_preset_source import PresetFileError, YamlPresetSource
from capex_engine.domain.model import (
    DistributionFamily,
    Duration,
    FamilyRegistry,
    Money,
    Param,
    Preset,
    Quantiles,
)
from capex_engine.factory import build_families
from tests.adapters.outbound.test_preset_packs import PACK, make_pack

MAX_MISFIT = 0.05
"""The largest misfit a fitted preset may have (see architecture.md, Published figures)."""

REL_TOL = 0.01
"""How far a stored param may be from a fresh fit. A pack rounds what the fitter prints."""


def _number(value: Param) -> float:
    if isinstance(value, Money):
        return float(value.amount)
    if isinstance(value, float | int):
        return float(value)
    if isinstance(value, Duration):
        return float(value.days)
    return float(value)  # a Rate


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
        fitted, given = fit.distribution.params(), stored.params()
        if set(fitted) != set(given):
            problems.append(f"{where}: params {sorted(given)} differ from fit {sorted(fitted)}")
            continue
        for key, value in given.items():
            want = _number(fitted[key])
            if not math.isclose(_number(value), want, rel_tol=REL_TOL, abs_tol=1e-9):
                problems.append(
                    f"{where}: param {key} is {_number(value):g} but fitting fitted_from gives "
                    f"{want:g}"
                )
    return problems


def check_packs(packs: PresetPacks, families: FamilyRegistry) -> list[str]:
    """One message per problem in `packs`, each naming the preset. Empty when all is well."""
    try:
        source = YamlPresetSource(packs.roots(), families)
    except PresetFileError as exc:  # a missing source or blank estimate note fails to load
        return [str(exc)]
    problems: list[str] = []
    for info in source.packs():
        for preset in source.presets(info.name):
            origin = preset.origin
            src = origin.source
            for field in ("title", "url"):
                if not getattr(src, field).strip():
                    problems.append(f"{preset.id}: source.{field} is blank")
            for name, note in origin.estimates.items():
                if not note.strip():
                    problems.append(f"{preset.id}: estimate note for {name} is blank")
            problems.extend(_fit_problems(preset, families))
    return problems


def test_every_shipped_preset_has_a_source_and_reproducible_fits() -> None:
    assert check_packs(registrations.PACKS, build_families()) == []


def _check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, yaml_text: str) -> list[str]:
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
    return f"{{ shape: {params['shape']}, scale: {_number(params['scale']) / 365.25}y }}"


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
    assert any("param" in p for p in problems)


def test_a_misfit_above_the_limit_fails_and_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # P10, P50 and P90 that no Weibull can match: P10 and P50 close, P90 far away.
    text = _fitted("{ shape: 3.0, scale: 8.0y }", p10="5y", p50="5.1y", p90="30y")
    problems = _check(tmp_path, monkeypatch, text)
    assert any("temp.widget: lifetime: misfit" in p for p in problems)
