"""The forecast side's packet mapping: one work unit is one packet, one packet result is one
work unit result. The expected packets and results are written out by hand."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from capex_engine.adapters.forecast import packet_mapping
from capex_engine.base.families.dirac import Dirac
from capex_engine.base.families.weibull import Weibull
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.forecast.application.ports.driven.work_computing import WorkComputingError
from capex_engine.forecast.domain import work_units as wu
from capex_engine.packets import dto, wire

USD = Currency("USD")
START = date(2030, 1, 1)

LIFETIME = Weibull(3.0, Duration.from_years(6))
LIFETIME_DTO = dto.DistributionDto(
    "weibull",
    (
        dto.ParamDto("shape", "number", 3.0),
        dto.ParamDto("scale", "duration", "2191.50"),
        dto.ParamDto("delay", "duration", "0"),
    ),
)
COST = Dirac(Money(Decimal("1234.56"), USD))
COST_DTO = dto.DistributionDto(
    "dirac", (dto.ParamDto("value", "money", dto.MoneyDto("123456", "USD")),)
)
AGE = Dirac(Duration(Decimal(0)))
AGE_DTO = dto.DistributionDto("dirac", (dto.ParamDto("value", "duration", "0"),))
RATE = Dirac(Rate("0.02"))
RATE_DTO = dto.DistributionDto("dirac", (dto.ParamDto("value", "rate", 0.02),))

SETTINGS = wu.WorkSettings(
    start=date(2030, 1, 1),
    horizon=Duration.from_years(4),
    currency=USD,
    report_period=wu.WorkReportPeriod.QUARTER,
    views=frozenset({wu.WorkView.PER_PERIOD, wu.WorkView.CUMULATIVE}),
    time_step=wu.WorkTimeStep.WEEK,
    money_step=Money(Decimal("25.00"), USD),
    tail_tolerance=1e-7,
    inflation_points=5,
    tail_trim=3e-9,
    dated_money_points=4096,
    dated_bin_days=30.0,
)
SETTINGS_DTO = dto.SettingsDto(
    start="2030-01-01",
    horizon_days="1461.00",
    currency="USD",
    report_period="quarter",
    views=("cumulative", "per_period"),
    time_step="week",
    money_step=dto.MoneyDto("2500", "USD"),
    tail_tolerance=1e-7,
    inflation_points=5,
    tail_trim=3e-9,
    dated_money_points=4096,
    dated_bin_days=30.0,
)
ASSET = wu.WorkAsset("roof", LIFETIME, COST, date(2029, 6, 1), AGE, 3, "roofing")
ASSET_DTO = dto.AssetDto("roof", LIFETIME_DTO, COST_DTO, "2029-06-01", AGE_DTO, 3, "roofing")


def test_a_stage_0_unit_is_one_packet_field_for_field() -> None:
    unit = wu.Stage0Unit(
        SETTINGS, (ASSET,), wu.WorkInflation(RATE, (wu.WorkCategoryOffset("roofing", RATE),))
    )
    assert packet_mapping.to_packet("run7", unit) == dto.Stage0Packet(
        "run7",
        SETTINGS_DTO,
        (ASSET_DTO,),
        dto.InflationDto(RATE_DTO, (dto.CategoryOffsetDto("roofing", RATE_DTO),)),
    )


class WholeNumber:
    """A whole number that is not an `int` (a NumPy integer, say): JSON cannot write it."""

    def __init__(self, value: int) -> None:
        self._value = value

    def __index__(self) -> int:
        return self._value


def test_whole_numbers_that_are_not_ints_still_make_a_packet_that_can_be_written() -> None:
    asset = replace(ASSET, quantity=WholeNumber(3))  # type: ignore[arg-type]
    settings = replace(SETTINGS, inflation_points=WholeNumber(5))  # type: ignore[arg-type]
    unit = wu.Stage0Unit(settings, (asset,), wu.WorkInflation(RATE, ()))
    text = wire.encode(packet_mapping.to_packet("run7", unit))
    packet = wire.decode_packet(text)
    assert isinstance(packet, dto.Stage0Packet)
    assert packet.assets[0].quantity == 3
    assert packet.settings.inflation_points == 5


def test_a_stage_1_unit_is_one_packet_field_for_field() -> None:
    unit = wu.Stage1Unit(
        SETTINGS,
        (ASSET,),
        (wu.WorkAssetFactors(0.9, 1.4, 1.5),),
        wu.WorkMoneyGrid(2500.0, 4096),
        wu.WorkInflationPoint(0.25, 0.03, (("roofing", 0.01),)),
    )
    assert packet_mapping.to_packet("run7", unit) == dto.Stage1Packet(
        "run7",
        SETTINGS_DTO,
        (ASSET_DTO,),
        (dto.AssetFactorsDto(0.9, 1.4, 1.5),),
        dto.MoneyGridDto(2500.0, 4096),
        dto.InflationPointDto(0.25, 0.03, (dto.OffsetDto("roofing", 0.01),)),
    )


def test_a_stage_2_unit_is_one_packet_field_for_field() -> None:
    unit = wu.Stage2Unit(
        SETTINGS,
        wu.WorkMoneyGrid(2500.0, 4096),
        11,
        6,
        wu.WorkView.CUMULATIVE,
        (wu.Stage1Part("k1", 0, 0.5, ("roof", "hvac")), wu.Stage1Part("k2", 1, 0.5, ("roof",))),
    )
    assert packet_mapping.to_packet("run7", unit) == dto.Stage2Packet(
        "run7",
        SETTINGS_DTO,
        dto.MoneyGridDto(2500.0, 4096),
        11,
        6,
        "cumulative",
        (
            dto.Stage1PartDto("k1", 0, 0.5, ("roof", "hvac")),
            dto.Stage1PartDto("k2", 1, 0.5, ("roof",)),
        ),
    )


def test_a_settings_value_without_a_money_step_or_trim_travels_as_none() -> None:
    settings = wu.WorkSettings(
        START,
        Duration.from_years(1),
        USD,
        wu.WorkReportPeriod.YEAR,
        frozenset({wu.WorkView.PER_PERIOD}),
        wu.WorkTimeStep.DAY,
        None,
        1e-9,
        16,
        262_144,
        91.3125,
    )
    packet = packet_mapping.to_packet(
        "r", wu.Stage2Unit(settings, wu.WorkMoneyGrid(1.0, 2), 1, 0, wu.WorkView.PER_PERIOD, ())
    )
    assert isinstance(packet, dto.Stage2Packet)
    assert packet.settings.money_step is None
    assert packet.settings.tail_trim is None
    assert packet.settings.views == ("per_period",)


def test_the_discard_message_names_the_run() -> None:
    assert packet_mapping.to_discard_packet("run7") == dto.DiscardPacket("run7")


def test_something_that_is_not_a_work_unit_is_refused() -> None:
    with pytest.raises(TypeError, match="not a work unit"):
        packet_mapping.to_packet("r", wu.WorkUnit())


STAGE0 = wu.Stage0Unit(SETTINGS, (ASSET,), wu.WorkInflation(RATE))
STAGE1 = wu.Stage1Unit(
    SETTINGS,
    (ASSET,),
    (wu.WorkAssetFactors(1, 1, 1),),
    wu.WorkMoneyGrid(1.0, 1),
    wu.WorkInflationPoint(1, 0, ()),
)
STAGE2 = wu.Stage2Unit(SETTINGS, wu.WorkMoneyGrid(1.0, 1), 1, 0, wu.WorkView.PER_PERIOD, ())


def test_a_stage_0_answer_is_mapped_field_for_field() -> None:
    answer = dto.Stage0PacketResult(
        dto.GridDescriptionDto(
            money=dto.MoneyGridDto(5.0, 400),
            points=(dto.InflationPointDto(1.0, 0.02, (dto.OffsetDto("roofing", 0.001),)),),
            factors=(dto.AssetFactorsDto(0.8, 1.2, 1.3),),
            replacements=9,
            periods=4,
        ),
        None,
    )
    assert packet_mapping.to_result(STAGE0, answer) == wu.Stage0Result(
        wu.WorkGridDescription(
            money=wu.WorkMoneyGrid(5.0, 400),
            points=(wu.WorkInflationPoint(1.0, 0.02, (("roofing", 0.001),)),),
            factors=(wu.WorkAssetFactors(0.8, 1.2, 1.3),),
            replacements=9,
            periods=4,
        ),
        None,
    )


def test_a_stage_1_answer_is_mapped() -> None:
    assert packet_mapping.to_result(STAGE1, dto.Stage1PacketResult("abc", None)) == (
        wu.Stage1Result("abc", None)
    )
    assert packet_mapping.to_result(STAGE1, dto.Stage1PacketResult(None, "oops")) == (
        wu.Stage1Result(None, "oops")
    )


def test_a_stage_2_answer_is_mapped_field_for_field() -> None:
    answer = dto.Stage2PacketResult(
        dto.PeriodTableDto(
            "2030-01-01",
            "2030-12-31",
            (
                dto.QuantileDto(0.0, dto.MoneyDto("0", "USD")),
                dto.QuantileDto(1.0, dto.MoneyDto("250050", "USD")),
            ),
            dto.MoneyDto("100000", "USD"),
            (dto.DriverDto("roof", dto.MoneyDto("100000", "USD")),),
        ),
        None,
    )
    assert packet_mapping.to_result(STAGE2, answer) == wu.Stage2Result(
        wu.WorkPeriodTable(
            date(2030, 1, 1),
            date(2030, 12, 31),
            ((0.0, Money(Decimal("0"), USD)), (1.0, Money(Decimal("2500.50"), USD))),
            Money(Decimal("1000.00"), USD),
            (("roof", Money(Decimal("1000.00"), USD)),),
        ),
        None,
    )


@pytest.mark.parametrize(
    ("unit", "expected"),
    [
        (STAGE0, wu.Stage0Result(error="shape must be positive")),
        (STAGE1, wu.Stage1Result(error="shape must be positive")),
        (STAGE2, wu.Stage2Result(error="shape must be positive")),
    ],
)
def test_a_packet_found_invalid_comes_back_as_a_failed_result_of_the_units_kind(
    unit: wu.WorkUnit[object], expected: wu.WorkResult
) -> None:
    assert (
        packet_mapping.to_result(unit, dto.FailedPacketResult("shape must be positive")) == expected
    )


def test_a_refusal_is_the_ports_error_with_its_reason_and_version() -> None:
    with pytest.raises(WorkComputingError, match=r"refused.*version 2.*no such field"):
        packet_mapping.to_result(STAGE1, dto.Refusal("no such field", 2))


def test_an_answer_of_another_kind_is_the_ports_error() -> None:
    with pytest.raises(WorkComputingError, match="Stage1Unit.*Stage0PacketResult"):
        packet_mapping.to_result(STAGE1, dto.Stage0PacketResult(None, None))


def test_answers_are_mapped_in_the_order_of_the_units_and_must_match_in_number() -> None:
    results = packet_mapping.to_results(
        [STAGE1, STAGE1], [dto.Stage1PacketResult("a", None), dto.Stage1PacketResult("b", None)]
    )
    assert results == (wu.Stage1Result("a"), wu.Stage1Result("b"))
    with pytest.raises(WorkComputingError, match="2 units were sent and 1 came back"):
        packet_mapping.to_results([STAGE1, STAGE1], [dto.Stage1PacketResult("a", None)])


def test_a_discard_answer_is_checked() -> None:
    packet_mapping.check_discarded(dto.DiscardPacketResult(None))
    with pytest.raises(WorkComputingError, match="could not be discarded: disk"):
        packet_mapping.check_discarded(dto.DiscardPacketResult("disk"))
    with pytest.raises(WorkComputingError, match="refused"):
        packet_mapping.check_discarded(dto.Refusal("x", 1))
    with pytest.raises(WorkComputingError, match="rejected: bad run"):
        packet_mapping.check_discarded(dto.FailedPacketResult("bad run"))
    with pytest.raises(WorkComputingError, match="Stage1PacketResult"):
        packet_mapping.check_discarded(dto.Stage1PacketResult("k", None))
