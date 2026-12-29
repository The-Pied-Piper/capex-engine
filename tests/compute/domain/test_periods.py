from datetime import date

import pytest

from capex_engine.compute.domain.periods import make_periods
from capex_engine.compute.domain.requests import ReportPeriod


def test_the_compute_side_still_refuses_a_horizon_past_the_last_date() -> None:
    """The forecast side checks this up front; a packet from elsewhere is checked here too."""
    with pytest.raises(ValueError, match="last date"):
        make_periods(date(9999, 6, 1), 4380, ReportPeriod.YEAR)
