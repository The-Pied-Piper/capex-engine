import sys
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from capex_engine.adapters.outbound.yaml_preset_source import PresetFileError, YamlPresetSource
from capex_engine.distributions.dirac.model import DiracFamily
from capex_engine.distributions.weibull.model import Weibull, WeibullFamily
from capex_engine.domain.model import (
    Currency,
    Duration,
    FamilyRegistry,
    Money,
    PackInfo,
    Quantiles,
    Renewal,
)

GOOD = """\
pack: trucking
version: "2026.10"
presets:
  - id: trucking.engine-overhaul
    name: Diesel engine overhaul (Class 8)
    category: heavy-trucks
    lifetime:
      family: weibull
      params: { shape: 3.87, scale: 7.0y }
      fitted_from: { p10: 4y, p50: 6y, p90: 9y }
    cost:
      family: dirac
      params: { value: 25000 USD }
    cost_as_of: 2026-01-01
    renewal: like_new
    source: { title: "ATRI 2025", url: "https://example.com/atri", retrieved: 2026-11-20 }
"""


@pytest.fixture
def families() -> FamilyRegistry:
    return FamilyRegistry([WeibullFamily(), DiracFamily()])


def write(tmp_path: Path, text: str, folder: str = "trucking") -> Path:
    root = tmp_path / folder
    root.mkdir(parents=True, exist_ok=True)
    (root / "presets.yaml").write_text(text, encoding="utf-8")
    return root


def test_reads_a_pack(tmp_path: Path, families: FamilyRegistry) -> None:
    source = YamlPresetSource([write(tmp_path, GOOD)], families)
    assert source.packs() == (PackInfo("trucking", "2026.10"),)
    (preset,) = source.presets("trucking")
    assert preset.id == "trucking.engine-overhaul"
    assert preset.name == "Diesel engine overhaul (Class 8)"
    assert preset.category == "heavy-trucks"
    assert preset.cost_as_of == date(2026, 1, 1)
    assert preset.renewal is Renewal.LIKE_NEW
    assert preset.lifetime == Weibull(3.87, Duration.from_years(Decimal("7.0")))
    assert preset.cost.params() == {"value": Money(Decimal(25000), Currency("USD"))}
    assert preset.origin.preset_id == preset.id
    assert preset.origin.sources[0].title == "ATRI 2025"
    assert preset.origin.sources[0].retrieved == date(2026, 11, 20)
    assert preset.origin.fitted_from == {
        "lifetime": Quantiles(
            Duration.from_years(Decimal(4)),
            Duration.from_years(Decimal(6)),
            Duration.from_years(Decimal(9)),
        )
    }


def test_category_and_fitted_from_are_optional(tmp_path: Path, families: FamilyRegistry) -> None:
    text = GOOD.replace("    category: heavy-trucks\n", "").replace(
        "      fitted_from: { p10: 4y, p50: 6y, p90: 9y }\n", ""
    )
    (preset,) = YamlPresetSource([write(tmp_path, text)], families).presets("trucking")
    assert preset.category is None
    assert preset.origin.fitted_from == {}


def test_several_roots(tmp_path: Path, families: FamilyRegistry) -> None:
    other = GOOD.replace("trucking", "rental")
    source = YamlPresetSource([write(tmp_path, GOOD), write(tmp_path, other, "rental")], families)
    assert [p.name for p in source.packs()] == ["trucking", "rental"]
    assert source.presets("rental")[0].id == "rental.engine-overhaul"


def test_unknown_pack(tmp_path: Path, families: FamilyRegistry) -> None:
    with pytest.raises(LookupError, match="unknown pack 'nope'"):
        YamlPresetSource([write(tmp_path, GOOD)], families).presets("nope")


def test_reads_a_pack_from_a_wheel_like_zip(
    tmp_path: Path, families: FamilyRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Package data in an installed wheel or zip is not a real folder; only `Traversable` works."""
    from importlib.resources import files

    archive = tmp_path / "wheel.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("zipped_pack/__init__.py", "")
        z.writestr("zipped_pack/presets.yaml", GOOD)
    monkeypatch.syspath_prepend(str(archive))
    root = files("zipped_pack")
    assert not isinstance(root, Path)
    sys.modules.pop("zipped_pack", None)
    assert YamlPresetSource([root], families).presets("trucking")[0].id == (
        "trucking.engine-overhaul"
    )


@pytest.mark.parametrize("version", ["2026.10", '"2026.10"'])
def test_version_stays_a_string(tmp_path: Path, families: FamilyRegistry, version: str) -> None:
    text = GOOD.replace('version: "2026.10"', f"version: {version}")
    if version == '"2026.10"':
        assert YamlPresetSource([write(tmp_path, text)], families).packs()[0].version == "2026.10"
    else:
        with pytest.raises(PresetFileError, match=r"trucking/presets.yaml: field 'version'"):
            YamlPresetSource([write(tmp_path, text)], families)


def rejects(tmp_path: Path, families: FamilyRegistry, old: str, new: str, *expected: str) -> None:
    assert old in GOOD
    with pytest.raises(PresetFileError) as info:
        YamlPresetSource([write(tmp_path, GOOD.replace(old, new))], families)
    for part in expected:
        assert part in str(info.value)


def test_missing_source(tmp_path: Path, families: FamilyRegistry) -> None:
    source = (
        '    source: { title: "ATRI 2025", url: "https://example.com/atri",'
        " retrieved: 2026-11-20 }\n"
    )
    rejects(
        tmp_path,
        families,
        source,
        "",
        "trucking/presets.yaml",
        "'trucking.engine-overhaul'",
        "field 'source'",
        "missing",
    )


def test_source_fields_are_required(tmp_path: Path, families: FamilyRegistry) -> None:
    rejects(
        tmp_path, families, ', url: "https://example.com/atri"', "", "field 'source.url'", "missing"
    )
    rejects(tmp_path, families, "retrieved: 2026-11-20", "retrieved: soon", "source.retrieved")


def test_unknown_family(tmp_path: Path, families: FamilyRegistry) -> None:
    rejects(
        tmp_path,
        families,
        "family: weibull",
        "family: gamma",
        "trucking/presets.yaml",
        "'trucking.engine-overhaul'",
        "field 'lifetime.family'",
        "'gamma'",
        "dirac, weibull",
    )


@pytest.mark.parametrize("bad", ["7.0", "7 years", "-7y", "7.0.1y", "y"])
def test_malformed_duration(tmp_path: Path, families: FamilyRegistry, bad: str) -> None:
    rejects(
        tmp_path,
        families,
        "scale: 7.0y",
        f'scale: "{bad}"',
        "trucking/presets.yaml",
        "'trucking.engine-overhaul'",
        "field 'lifetime.params.scale'",
    )


@pytest.mark.parametrize("bad", ["25000", "25000 usd", "25000 XXX", "USD 25000", "25,000 USD"])
def test_malformed_money(tmp_path: Path, families: FamilyRegistry, bad: str) -> None:
    rejects(
        tmp_path,
        families,
        "value: 25000 USD",
        f'value: "{bad}"',
        "'trucking.engine-overhaul'",
        "field 'cost.params.value'",
    )


def test_malformed_fitted_from(tmp_path: Path, families: FamilyRegistry) -> None:
    rejects(tmp_path, families, "p50: 6y", "p50: 6 months", "field 'lifetime.fitted_from.p50'")
    rejects(tmp_path, families, "p90: 9y", "p90: 90 USD", "field 'lifetime.fitted_from.p90'")
    rejects(tmp_path, families, ", p50: 6y", "", "field 'lifetime.fitted_from.p50'", "missing")


def test_family_rejecting_its_params(tmp_path: Path, families: FamilyRegistry) -> None:
    rejects(
        tmp_path,
        families,
        "{ shape: 3.87, scale: 7.0y }",
        "{ shape: 3.87 }",
        "field 'lifetime.params'",
        "weibull takes",
    )


def test_cost_in_the_wrong_unit(tmp_path: Path, families: FamilyRegistry) -> None:
    rejects(
        tmp_path,
        families,
        "value: 25000 USD",
        "value: 7.0y",
        "field 'preset'",
        "cost must be in money",
    )


def test_lifetime_in_the_wrong_unit(tmp_path: Path, families: FamilyRegistry) -> None:
    rejects(
        tmp_path,
        families,
        "family: weibull\n      params: { shape: 3.87, scale: 7.0y }",
        "family: dirac\n      params: { value: 25000 USD }",
        "field 'preset'",
        "lifetime must be in time",
    )


def test_unknown_renewal_and_field(tmp_path: Path, families: FamilyRegistry) -> None:
    rejects(tmp_path, families, "renewal: like_new", "renewal: patched", "field 'renewal'")
    rejects(
        tmp_path,
        families,
        "    category:",
        "    colour: red\n    category:",
        "field 'colour'",
        "'trucking.engine-overhaul'",
    )
    rejects(tmp_path, families, "cost_as_of: 2026-01-01", "cost_as_of: 2026", "field 'cost_as_of'")


def test_missing_file_and_bad_yaml(tmp_path: Path, families: FamilyRegistry) -> None:
    (tmp_path / "empty").mkdir()
    with pytest.raises(PresetFileError, match=r"empty/presets.yaml: field 'file': not found"):
        YamlPresetSource([tmp_path / "empty"], families)
    with pytest.raises(PresetFileError, match="not valid YAML"):
        YamlPresetSource([write(tmp_path, "pack: [")], families)


def test_duplicate_ids_and_packs(tmp_path: Path, families: FamilyRegistry) -> None:
    doubled = GOOD + GOOD.split("presets:\n")[1]
    with pytest.raises(PresetFileError, match="defined twice"):
        YamlPresetSource([write(tmp_path, doubled)], families)
    with pytest.raises(PresetFileError, match="defined twice"):
        YamlPresetSource([write(tmp_path, GOOD), write(tmp_path, GOOD, "again")], families)


def test_repeated_yaml_key(tmp_path: Path, families: FamilyRegistry) -> None:
    text = GOOD.replace("renewal: like_new", "renewal: like_new\n    renewal: like_new")
    with pytest.raises(PresetFileError, match="appears twice"):
        YamlPresetSource([write(tmp_path, text)], families)


def test_impossible_date_and_undecodable_file(tmp_path: Path, families: FamilyRegistry) -> None:
    rejects(
        tmp_path,
        families,
        "cost_as_of: 2026-01-01",
        "cost_as_of: 2026-13-45",
        "trucking/presets.yaml",
    )
    root = tmp_path / "bin"
    root.mkdir()
    (root / "presets.yaml").write_bytes(b"\xff\xfe\x00")
    with pytest.raises(PresetFileError, match=r"bin/presets.yaml"):
        YamlPresetSource([root], families)


def test_estimates_load_for_lifetime_and_cost(tmp_path: Path, families: FamilyRegistry) -> None:
    text = GOOD.replace(
        "      fitted_from: { p10: 4y, p50: 6y, p90: 9y }\n",
        "      fitted_from: { p10: 4y, p50: 6y, p90: 9y }\n"
        '      estimate: "Range read as P10 and P90."\n',
    ).replace(
        "      params: { value: 25000 USD }\n",
        '      params: { value: 25000 USD }\n      estimate: "Quote from one dealer."\n',
    )
    (preset,) = YamlPresetSource([write(tmp_path, text)], families).presets("trucking")
    assert preset.origin.estimates == {
        "lifetime": "Range read as P10 and P90.",
        "cost": "Quote from one dealer.",
    }


def test_a_preset_without_estimates_has_none(tmp_path: Path, families: FamilyRegistry) -> None:
    (preset,) = YamlPresetSource([write(tmp_path, GOOD)], families).presets("trucking")
    assert preset.origin.estimates == {}


def test_a_blank_or_malformed_estimate_names_the_preset(
    tmp_path: Path, families: FamilyRegistry
) -> None:
    old = "      params: { value: 25000 USD }\n"
    for bad in ('""', '"   "', "5"):
        rejects(
            tmp_path,
            families,
            old,
            f"{old}      estimate: {bad}\n",
            "field 'cost.estimate'",
            "'trucking.engine-overhaul'",
        )


SPLIT = """\
    source:
      - { title: "DOE", url: "https://example.com/doe", retrieved: 2026-11-20, covers: [lifetime] }
      - { title: "EIA", url: "https://example.com/eia", retrieved: 2026-11-21, covers: [cost] }
"""
ONE_LINE = (
    '    source: { title: "ATRI 2025", url: "https://example.com/atri", retrieved: 2026-11-20 }\n'
)


def test_a_source_list_gives_each_publisher_its_assumption(
    tmp_path: Path, families: FamilyRegistry
) -> None:
    text = GOOD.replace(ONE_LINE, SPLIT)
    (preset,) = YamlPresetSource([write(tmp_path, text)], families).presets("trucking")
    assert [(s.title, s.covers) for s in preset.origin.sources] == [
        ("DOE", ("lifetime",)),
        ("EIA", ("cost",)),
    ]


def test_a_single_source_covers_both(tmp_path: Path, families: FamilyRegistry) -> None:
    (preset,) = YamlPresetSource([write(tmp_path, GOOD)], families).presets("trucking")
    assert preset.origin.sources[0].covers == ("lifetime", "cost")


@pytest.mark.parametrize(
    "replacement, message",
    [
        (
            SPLIT.replace('      - { title: "EIA"', '      # - { title: "EIA"').replace(
                "covers: [cost] }", "covers: [cost] }"
            ),
            "cost",
        ),
        (SPLIT.replace(", covers: [lifetime]", ""), "covers"),
        (SPLIT.replace("[cost]", "[price]"), "covers"),
        (SPLIT.replace("[cost]", "cost"), "covers"),
        ("    source: []\n", "at least one"),
    ],
)
def test_a_bad_source_list_is_rejected(
    tmp_path: Path, families: FamilyRegistry, replacement: str, message: str
) -> None:
    text = GOOD.replace(ONE_LINE, replacement)
    with pytest.raises(PresetFileError, match=message):
        YamlPresetSource([write(tmp_path, text)], families)
