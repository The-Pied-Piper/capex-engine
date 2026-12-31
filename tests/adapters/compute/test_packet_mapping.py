"""The compute side's packet mapping: packets to compute requests and results to packet results,
and a failed packet result for every value that the shared base or a request type rejects."""

from __future__ import annotations

import dataclasses
from decimal import Decimal
from typing import Any

import pytest

from capex_engine.adapters.compute import packet_mapping
from capex_engine.base.values import Currency, Money
from capex_engine.compute.domain.requests import Stage0Request
from capex_engine.compute.domain.results import (
    DiscardResult,
    Stage0Result,
    Stage1Result,
    Stage2Result,
)
from capex_engine.packets import dto
from tests.adapters.compute import packet_builders
from tests.packets.examples import conversation

PAIRS = conversation()
REQUESTS = [request for request, _ in PAIRS]


@pytest.mark.parametrize("request_", REQUESTS, ids=lambda r: type(r).__name__)
def test_a_packet_becomes_the_request_it_was_written_from(request_: Any) -> None:
    assert packet_mapping.to_request(packet_builders.packet(request_)) == request_


@pytest.mark.parametrize(("request_", "result"), PAIRS, ids=lambda pair: type(pair).__name__)
def test_a_result_becomes_a_packet_result_with_the_same_figures(request_: Any, result: Any) -> None:
    mapped = packet_mapping.to_packet_result(result)
    match result:
        case Stage0Result():
            assert isinstance(mapped, dto.Stage0PacketResult)
            assert result.grids is not None and mapped.grids is not None
            assert mapped.grids.money.size == result.grids.money.size
            assert mapped.grids.periods == result.grids.periods
            assert len(mapped.grids.points) == len(result.grids.points)
        case Stage1Result():
            assert mapped == dto.Stage1PacketResult(result.key, None)
        case Stage2Result():
            assert isinstance(mapped, dto.Stage2PacketResult)
            assert result.period is not None and mapped.period is not None
            assert mapped.period.expected == packet_builders.money(result.period.expected)
            assert len(mapped.period.table) == len(result.period.table)
        case DiscardResult():
            assert mapped == dto.DiscardPacketResult(None)


def test_a_failed_calculation_stays_an_error_in_its_own_result() -> None:
    assert packet_mapping.to_packet_result(Stage0Result(error="no grid")) == (
        dto.Stage0PacketResult(None, "no grid")
    )
    assert packet_mapping.to_packet_result(Stage1Result(error="no store")) == (
        dto.Stage1PacketResult(None, "no store")
    )
    assert packet_mapping.to_packet_result(Stage2Result(error="no period")) == (
        dto.Stage2PacketResult(None, "no period")
    )
    assert packet_mapping.to_packet_result(DiscardResult(error="stuck")) == (
        dto.DiscardPacketResult("stuck")
    )


# ---- Failed packet results ----


def _stage0() -> dto.Stage0Packet:
    packet = packet_builders.packet(REQUESTS[0])
    assert isinstance(packet, dto.Stage0Packet)
    return packet


STAGE0 = _stage0()


def _with_lifetime(lifetime: dto.DistributionDto) -> dto.Stage0Packet:
    first = dataclasses.replace(STAGE0.assets[0], lifetime=lifetime)
    return dataclasses.replace(STAGE0, assets=(first, *STAGE0.assets[1:]))


def _weibull(*params: dto.ParamDto, family: str = "weibull") -> dto.Stage0Packet:
    return _with_lifetime(dto.DistributionDto(family, params))


SHAPE = dto.ParamDto("shape", "number", 2.0)
SCALE = dto.ParamDto("scale", "duration", "2000")


def _settings(**changes: Any) -> dto.Stage0Packet:
    return dataclasses.replace(STAGE0, settings=dataclasses.replace(STAGE0.settings, **changes))


def _asset(**changes: Any) -> dto.Stage0Packet:
    first = dataclasses.replace(STAGE0.assets[0], **changes)
    return dataclasses.replace(STAGE0, assets=(first, *STAGE0.assets[1:]))


FAILING: dict[str, tuple[dto.Packet, str]] = {
    "an unknown family": (_weibull(SHAPE, SCALE, family="gamma"), "unknown family 'gamma'"),
    "an unknown parameter name": (
        _weibull(SHAPE, SCALE, dto.ParamDto("colour", "number", 1.0)),
        "weibull takes",
    ),
    "a missing parameter": (_weibull(SHAPE), "weibull takes"),
    "a parameter given twice": (_weibull(SHAPE, SHAPE, SCALE), "given twice"),
    "an unknown kind": (_weibull(SHAPE, dto.ParamDto("scale", "length", "2000")), "length"),
    "a wrong kind: a number for a duration": (
        _weibull(SHAPE, dto.ParamDto("scale", "number", 2000.0)),
        "weibull scale must be a Duration",
    ),
    "a wrong kind: a duration for a number": (
        _weibull(dto.ParamDto("shape", "duration", "2"), SCALE),
        "weibull shape must be a number",
    ),
    "a value that does not fit its kind": (
        _weibull(SHAPE, dto.ParamDto("scale", "duration", 2000.0)),
        "cannot be written",
    ),
    "days that are not a number": (
        _weibull(SHAPE, dto.ParamDto("scale", "duration", "soon")),
        "not a number",
    ),
    "days that are not finite": (
        _weibull(SHAPE, dto.ParamDto("scale", "duration", "Infinity")),
        "finite",
    ),
    "a value its own type rejects: a negative shape": (
        _weibull(dto.ParamDto("shape", "number", -1.0), SCALE),
        "shape must be positive",
    ),
    "a money amount in an unsupported currency": (
        _with_lifetime(
            dto.DistributionDto(
                "dirac", (dto.ParamDto("value", "money", dto.MoneyDto("100", "XXX")),)
            )
        ),
        "unsupported currency",
    ),
    "a settings value its own type rejects: a horizon of zero": (
        _settings(horizon_days="0"),
        "horizon must be longer",
    ),
    "a date that is not a date": (_settings(start="soon"), "Invalid isoformat"),
    "an unknown enum value": (_settings(time_step="fortnight"), "fortnight"),
    "an unsupported currency": (_settings(currency="XXX"), "unsupported currency"),
    "a tail tolerance out of range": (_settings(tail_tolerance=2.0), "tail_tolerance"),
    "an asset quantity of zero": (_asset(quantity=0), "quantity must be at least 1"),
}


@pytest.mark.parametrize(("packet", "expected"), FAILING.values(), ids=list(FAILING))
def test_a_value_that_is_rejected_gives_a_failed_packet_result(
    packet: dto.Packet, expected: str
) -> None:
    result = packet_mapping.to_request(packet)
    assert isinstance(result, dto.FailedPacketResult)
    assert expected in result.error


def test_a_bad_stage_2_view_fails_too() -> None:
    packet = packet_builders.packet(REQUESTS[2])
    assert isinstance(packet, dto.Stage2Packet)
    result = packet_mapping.to_request(dataclasses.replace(packet, view="sideways"))
    assert isinstance(result, dto.FailedPacketResult)
    assert "sideways" in result.error


def _economy(distribution: dto.DistributionDto) -> dto.Stage0Packet:
    return dataclasses.replace(
        STAGE0, inflation=dataclasses.replace(STAGE0.inflation, economy=distribution)
    )


def _dirac(kind: str, value: float | str | dto.MoneyDto) -> dto.DistributionDto:
    return dto.DistributionDto("dirac", (dto.ParamDto("value", kind, value),))


WRONG_KIND: dict[str, dto.Stage0Packet] = {
    "an economy rate that is a duration": _economy(_dirac("duration", "3")),
    "an economy rate that is money": _economy(_dirac("money", dto.MoneyDto("100", "USD"))),
    "an economy rate that is a Weibull": _economy(dto.DistributionDto("weibull", (SHAPE, SCALE))),
    "a category offset that is a duration": dataclasses.replace(
        STAGE0,
        inflation=dataclasses.replace(
            STAGE0.inflation,
            categories=(dto.CategoryOffsetDto("roof", _dirac("duration", "3")),),
        ),
    ),
    "a lifetime that is a rate": _with_lifetime(_dirac("rate", 0.01)),
    "a lifetime that is money": _with_lifetime(_dirac("money", dto.MoneyDto("100", "USD"))),
    "a cost that is a Weibull": _asset(cost=dto.DistributionDto("weibull", (SHAPE, SCALE))),
    "a cost that is a rate": _asset(cost=_dirac("rate", 0.01)),
    "a current age that is money": _asset(current_age=_dirac("money", dto.MoneyDto("1", "USD"))),
}


@pytest.mark.parametrize("packet", WRONG_KIND.values(), ids=list(WRONG_KIND))
def test_a_distribution_of_the_wrong_kind_gives_a_failed_packet_result(
    packet: dto.Stage0Packet,
) -> None:
    result = packet_mapping.to_request(packet)
    assert isinstance(result, dto.FailedPacketResult)
    assert "is not a distribution of" in result.error


@pytest.mark.parametrize("minor", ["-1e999999999999999999", "1e999999999999999999", "1e400"])
def test_money_too_large_to_hold_gives_a_failed_packet_result(minor: str) -> None:
    packet = _settings(money_step=dto.MoneyDto(minor, "USD"))
    result = packet_mapping.to_request(packet)
    assert isinstance(result, dto.FailedPacketResult)


@pytest.mark.parametrize("pair", PAIRS, ids=lambda pair: type(pair[0]).__name__)
def test_a_packet_result_written_back_is_the_compute_result(pair: tuple[Any, Any]) -> None:
    _, result = pair
    assert packet_builders.result_from_packet(packet_mapping.to_packet_result(result)) == result


def test_the_dated_pricing_settings_are_carried() -> None:
    base = REQUESTS[0]
    assert isinstance(base, Stage0Request)
    changed = dataclasses.replace(
        base,
        settings=dataclasses.replace(base.settings, dated_money_points=1000, dated_bin_days=7.5),
    )
    assert packet_mapping.to_request(packet_builders.packet(changed)) == changed


def test_money_step_and_tail_trim_are_carried() -> None:
    base = REQUESTS[0]
    assert isinstance(base, Stage0Request)
    changed = dataclasses.replace(
        base,
        settings=dataclasses.replace(
            base.settings, money_step=Money(Decimal("2.50"), Currency("USD")), tail_trim=1e-12
        ),
    )
    assert packet_mapping.to_request(packet_builders.packet(changed)) == changed
