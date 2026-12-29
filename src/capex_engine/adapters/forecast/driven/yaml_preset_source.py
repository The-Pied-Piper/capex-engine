"""YamlPresetSource: reads preset packs from YAML files and builds domain types from them."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from importlib.resources.abc import Traversable
from typing import cast

import yaml

from capex_engine.base.distribution import Distribution, Param
from capex_engine.base.lookup import build_distribution, family_names
from capex_engine.base.values import CategoryId, Currency, Duration, Money
from capex_engine.forecast.application.ports.driven.preset_source import PresetSource
from capex_engine.forecast.domain.enums import Renewal
from capex_engine.forecast.domain.events import ASSUMPTIONS, PresetOrigin, Source
from capex_engine.forecast.domain.figures import FittedFrom, Quantiles
from capex_engine.forecast.domain.presets import PackInfo, Preset

PRESETS_FILE = "presets.yaml"
"""The file each pack folder holds."""

_NUMBER = r"[0-9]+(?:\.[0-9]+)?"
_DURATION = re.compile(rf"({_NUMBER})y")
_MONEY = re.compile(rf"({_NUMBER}) ([A-Z]{{3}})")


class PresetFileError(ValueError):
    """A preset file is invalid. The message names the file, the preset id and the field."""


class _UniqueKeyLoader(yaml.SafeLoader):
    """`safe_load` that rejects a repeated key instead of letting the last one win."""

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[object, object]:
        keys = [self.construct_object(key, deep=deep) for key, _ in node.value]
        for key in keys:
            if keys.count(key) > 1:
                raise yaml.YAMLError(f"key {key!r} appears twice")
        return super().construct_mapping(node, deep)


class _Where:
    """Where in a file we are, so every error can name the file, the preset id and the field."""

    def __init__(self, file: str, preset: str | None = None) -> None:
        self.file = file
        self.preset = preset

    def error(self, field: str, problem: str) -> PresetFileError:
        preset = f" preset {self.preset!r}" if self.preset is not None else ""
        return PresetFileError(f"{self.file}:{preset} field {field!r}: {problem}")


def _years(text: str, where: _Where, field: str) -> Duration:
    match = _DURATION.fullmatch(text)
    if match is None:
        raise where.error(field, f"{text!r} is not a duration such as '7.0y' (years, lower-case y)")
    return Duration.from_years(Decimal(match.group(1)))


def _money(text: str, where: _Where, field: str) -> Money:
    match = _MONEY.fullmatch(text)
    if match is None:
        raise where.error(
            field,
            f"{text!r} is not an amount such as '25000 USD' (number, space, upper-case code)",
        )
    try:
        return Money(Decimal(match.group(1)), Currency(match.group(2)))
    except (InvalidOperation, ValueError) as exc:
        raise where.error(field, str(exc)) from None


def _value(raw: object, where: _Where, field: str) -> float | Duration | Money:
    """A bare number is a float, `7.0y` a duration and `25000 USD` an amount of money."""
    if isinstance(raw, bool) or not isinstance(raw, int | float | str):
        raise where.error(field, f"expected a number or a unit string, got {raw!r}")
    if not isinstance(raw, str):
        return float(raw)
    return _years(raw, where, field) if raw.endswith("y") else _money(raw, where, field)


def _mapping(raw: object, where: _Where, field: str, allowed: set[str]) -> Mapping[str, object]:
    if not isinstance(raw, Mapping):
        raise where.error(field, f"expected a mapping, got {raw!r}")
    for key in raw:
        if key not in allowed:
            raise where.error(f"{field}.{key}" if field else str(key), "unknown field")
    return raw


def _required(raw: Mapping[str, object], key: str, where: _Where, prefix: str = "") -> object:
    if key not in raw:
        raise where.error(f"{prefix}{key}", "missing")
    return raw[key]


def _text(raw: object, where: _Where, field: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise where.error(field, f"expected a non-empty string, got {raw!r}")
    return raw


def _date(raw: object, where: _Where, field: str) -> date:
    if isinstance(raw, datetime) or not isinstance(raw, date):
        raise where.error(field, f"expected a date such as 2026-01-01, got {raw!r}")
    return raw


def _quantiles(raw: object, where: _Where, field: str, kind: type) -> FittedFrom:
    items = _mapping(raw, where, field, {"p10", "p50", "p90"})
    values: list[float | Duration | Money] = []
    for key in ("p10", "p50", "p90"):
        value = _value(_required(items, key, where, f"{field}."), where, f"{field}.{key}")
        if not isinstance(value, kind):
            raise where.error(f"{field}.{key}", f"expected a {kind.__name__}, got {items[key]!r}")
        values.append(value)
    p10, p50, p90 = values
    return cast(FittedFrom, Quantiles(p10, p50, p90))


def _distribution[T: (Duration, Money)](
    raw: object, where: _Where, field: str, kind: type[T]
) -> tuple[Distribution[T], FittedFrom | None, str | None]:
    """Build one assumption. `kind` is `Duration` or `Money`, the value type it must have."""
    item = _mapping(raw, where, field, {"family", "params", "fitted_from", "estimate"})
    name = _text(_required(item, "family", where, f"{field}."), where, f"{field}.family")
    params_raw = _required(item, "params", where, f"{field}.")
    if not isinstance(params_raw, Mapping):
        raise where.error(f"{field}.params", f"expected a mapping, got {params_raw!r}")
    params: dict[str, Param] = {
        str(key): _value(value, where, f"{field}.params.{key}") for key, value in params_raw.items()
    }
    if name not in family_names():
        known = ", ".join(family_names())
        raise where.error(f"{field}.family", f"unknown family {name!r}; registered: {known}")
    try:
        built: Distribution[T] = build_distribution(name, params)
    except ValueError as exc:
        raise where.error(f"{field}.params", str(exc)) from None
    fitted = None
    if "fitted_from" in item:
        fitted = _quantiles(item["fitted_from"], where, f"{field}.fitted_from", kind)
    note = _text(item["estimate"], where, f"{field}.estimate") if "estimate" in item else None
    return built, fitted, note


def _one_source(raw: object, where: _Where, field: str, listed: bool) -> Source:
    item = _mapping(raw, where, field, {"title", "url", "retrieved", "covers"})
    covers = ASSUMPTIONS
    if "covers" in item:
        names = item["covers"]
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            raise where.error(
                f"{field}.covers", f"expected a list such as [lifetime], got {names!r}"
            )
        covers = tuple(names)
    elif listed:
        raise where.error(f"{field}.covers", "missing (needed when source is a list)")
    try:
        return Source(
            _text(_required(item, "title", where, f"{field}."), where, f"{field}.title"),
            _text(_required(item, "url", where, f"{field}."), where, f"{field}.url"),
            _date(_required(item, "retrieved", where, f"{field}."), where, f"{field}.retrieved"),
            covers,
        )
    except ValueError as exc:
        if isinstance(exc, PresetFileError):
            raise
        raise where.error(field, str(exc)) from None


def _sources(raw: object, where: _Where) -> tuple[Source, ...]:
    """One mapping backs the lifetime and the cost; a list has one entry per source document."""
    if isinstance(raw, list):
        if not raw:
            raise where.error("source", "expected at least one source")
        return tuple(_one_source(item, where, f"source[{n}]", True) for n, item in enumerate(raw))
    return (_one_source(raw, where, "source", False),)


def _preset(raw: object, file: str) -> Preset:
    where = _Where(file)
    if not isinstance(raw, Mapping):
        raise where.error("presets", f"expected each preset to be a mapping, got {raw!r}")
    preset_id = _text(_required(raw, "id", where), where, "id")
    where = _Where(file, preset_id)
    item = _mapping(
        raw,
        where,
        "",
        {"id", "name", "category", "lifetime", "cost", "cost_as_of", "renewal", "source"},
    )
    name = _text(_required(item, "name", where), where, "name")
    category: CategoryId | None = None
    if "category" in item:
        category = _text(item["category"], where, "category")
    lifetime, lifetime_fit, lifetime_note = _distribution(
        _required(item, "lifetime", where), where, "lifetime", Duration
    )
    cost, cost_fit, cost_note = _distribution(_required(item, "cost", where), where, "cost", Money)
    cost_as_of = _date(_required(item, "cost_as_of", where), where, "cost_as_of")
    renewal_text = _text(_required(item, "renewal", where), where, "renewal")
    try:
        renewal = Renewal(renewal_text)
    except ValueError:
        known = ", ".join(r.value for r in Renewal)
        raise where.error("renewal", f"unknown renewal {renewal_text!r}; known: {known}") from None
    sources = _sources(_required(item, "source", where), where)
    fitted_from = {
        key: fit for key, fit in (("lifetime", lifetime_fit), ("cost", cost_fit)) if fit is not None
    }
    estimates = {
        key: note
        for key, note in (("lifetime", lifetime_note), ("cost", cost_note))
        if note is not None
    }
    try:
        return Preset(
            id=preset_id,
            name=name,
            lifetime=lifetime,
            cost=cost,
            cost_as_of=cost_as_of,
            renewal=renewal,
            origin=PresetOrigin(preset_id, fitted_from, sources, estimates),
            category=category,
        )
    except ValueError as exc:
        raise where.error("preset", str(exc)) from None


class YamlPresetSource(PresetSource):
    """Reads each pack folder in `roots` (its `presets.yaml`) and builds presets.

    Each distribution comes from the shared base lookup.

    A root is a folder as `importlib.resources.files` gives it, so a pack shipped as package
    data works from an installed wheel as well as from a checkout. Every file is read and checked
    when the source is created, so a bad file fails at start-up, not on first use. Raises
    `PresetFileError` naming the file, the preset id and the field.
    """

    def __init__(self, roots: Iterable[Traversable]) -> None:
        self._packs: dict[str, tuple[PackInfo, tuple[Preset, ...]]] = {}
        for root in roots:
            file = f"{root.name}/{PRESETS_FILE}"
            info, presets = self._read(root / PRESETS_FILE, file)
            if info.name in self._packs:
                raise _Where(file).error("pack", f"pack {info.name!r} is defined twice")
            self._packs[info.name] = (info, presets)

    @staticmethod
    def _read(path: Traversable, file: str) -> tuple[PackInfo, tuple[Preset, ...]]:
        where = _Where(file)
        if not path.is_file():
            raise where.error("file", "not found")
        try:
            document = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)  # noqa: S506
        except (yaml.YAMLError, ValueError) as exc:
            raise where.error("file", f"not valid YAML: {exc}") from None
        top = _mapping(document, where, "", {"pack", "version", "presets"})
        name = _text(_required(top, "pack", where), where, "pack")
        version = _required(top, "version", where)
        if not isinstance(version, str) or not version.strip():
            raise where.error("version", f'must be a string such as "2026.1", got {version!r}')
        raw_presets = _required(top, "presets", where)
        if not isinstance(raw_presets, list):
            raise where.error("presets", f"expected a list, got {raw_presets!r}")
        presets = tuple(_preset(raw, file) for raw in raw_presets)
        ids = [p.id for p in presets]
        for preset_id in ids:
            if ids.count(preset_id) > 1:
                raise _Where(file, preset_id).error("id", "defined twice")
        return PackInfo(name, version), presets

    def packs(self) -> tuple[PackInfo, ...]:
        return tuple(info for info, _ in self._packs.values())

    def presets(self, pack: str) -> tuple[Preset, ...]:
        try:
            return self._packs[pack][1]
        except KeyError:
            known = ", ".join(self._packs) or "none"
            raise LookupError(f"unknown pack {pack!r}; known: {known}") from None
