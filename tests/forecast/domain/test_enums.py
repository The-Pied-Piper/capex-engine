from capex_engine.forecast.domain.enums import Period, Renewal, Step, View


def test_enums_have_the_members_in_the_architecture() -> None:
    assert [m.name for m in Renewal] == ["LIKE_NEW"]
    assert [m.name for m in Period] == ["MONTH", "QUARTER", "YEAR"]
    assert [m.name for m in View] == ["PER_PERIOD", "CUMULATIVE"]
    assert [m.name for m in Step] == ["DAY", "WEEK", "MONTH"]


def test_enums_build_from_their_text_value() -> None:
    assert Period("quarter") is Period.QUARTER
    assert View("per_period") is View.PER_PERIOD
    assert Step("day") is Step.DAY
    assert Renewal("like_new") is Renewal.LIKE_NEW
