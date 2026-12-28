from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from capex_engine.base.families.dirac import Dirac
from capex_engine.base.families.weibull import Weibull
from capex_engine.base.values import Currency, Duration, Money
from capex_engine.composition import forecast_registrations as registrations
from capex_engine.composition.forecast_factory import (
    build_families,
    build_forecaster,
    build_preset_catalog,
)
from capex_engine.composition.preset_packs import PresetPacks
from capex_engine.forecast.application.inputs import EventDraft, PortfolioDraft
from capex_engine.forecast.domain.figures import Quantiles
from capex_engine.forecast.domain.fitting import DistributionFamily
from capex_engine.forecast.domain.presets import PackInfo
from capex_engine.forecast.domain.settings import ForecastSettings
from tests.composition.test_preset_packs import make_pack

USD = Currency("USD")


def test_a_small_draft_forecasts_end_to_end() -> None:
    draft = PortfolioDraft(
        events=(
            EventDraft(
                id="roof",
                name="Roof",
                lifetime=Weibull(3.0, Duration.from_years(8)),
                cost=Dirac(Money(Decimal(10000), USD)),
                cost_as_of=date(2030, 1, 1),
            ),
        )
    )
    settings = ForecastSettings(
        start=date(2030, 1, 1), horizon=Duration.from_years(5), currency=USD
    )
    result = build_forecaster().forecast(draft, settings)
    assert result.per_period
    assert float(result.cumulative[-1].expected.amount) == pytest.approx(2364.01, abs=0.01)
    assert build_forecaster() is not build_forecaster()


def test_build_families_serves_parse_and_fit_without_plugin_imports() -> None:
    families = build_families()
    weibull: DistributionFamily[Duration] = families.get("weibull")
    parsed = weibull.from_params({"shape": 3.0, "scale": Duration.from_years(8)})
    assert parsed.params()["shape"] == 3.0
    fit = weibull.fit_quantiles(
        Quantiles(Duration.from_years(4), Duration.from_years(6), Duration.from_years(9))
    )
    assert fit is not None
    assert fit.misfit <= 0.05
    assert build_families() is not build_families()


def test_the_shipped_packs_load() -> None:
    assert len(build_preset_catalog().packs()) == len(registrations.PACKS.packages)


def test_a_temporary_pack_is_one_line_in_packs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pack = make_pack(tmp_path, monkeypatch, "temp_pack")
    monkeypatch.setattr(registrations, "PACKS", PresetPacks((pack,)))
    catalog = build_preset_catalog()
    assert catalog.packs() == (PackInfo("temp", "1"),)
    draft = catalog.event_from("temp.widget")
    assert draft.name == "Widget"
    assert isinstance(draft.lifetime, Weibull)
