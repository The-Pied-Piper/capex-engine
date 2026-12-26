from datetime import date
from decimal import Decimal

import pytest

from capex_engine.application.inputs import EventDraft, PortfolioDraft
from capex_engine.distributions.dirac.model import Dirac
from capex_engine.distributions.weibull.model import Weibull
from capex_engine.domain.model import Currency, Duration, ForecastSettings, Money
from capex_engine.factory import build_forecaster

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
