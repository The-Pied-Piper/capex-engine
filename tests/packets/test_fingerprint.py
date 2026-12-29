"""The shared base's fingerprint kept beside the packet version number."""

from __future__ import annotations

import hashlib
from decimal import Decimal

from capex_engine.base.distribution import Distribution, kinds_of
from capex_engine.base.families.dirac import Dirac
from capex_engine.base.families.lognormal import Lognormal
from capex_engine.base.families.uniform_rate import UniformRate
from capex_engine.base.families.weibull import Weibull
from capex_engine.base.lookup import family_names
from capex_engine.base.values import Currency, Duration, Money, Rate
from capex_engine.packets import wire

DAYS = Duration(Decimal(1))
SAMPLES: tuple[Distribution[Duration] | Distribution[Money] | Distribution[Rate], ...] = (
    Dirac(DAYS),
    Dirac(Money(Decimal(1), Currency("USD"))),
    Dirac(Rate("0.01")),
    Lognormal(DAYS, 0.5),
    UniformRate(Rate("0.01"), Rate("0.05")),
    Weibull(2.0, DAYS),
)
"""One sample of every family, and of every kind a Dirac can hold."""


def fingerprint() -> str:
    """A hash of every family name with its parameter names and their kinds."""
    lines = sorted(
        f"{d.family}:" + ",".join(f"{n}={k.value}" for n, k in sorted(kinds_of(d).items()))
        for d in SAMPLES
    )
    return hashlib.sha256("\n".join(sorted(lines)).encode()).hexdigest()


def test_the_samples_cover_every_family() -> None:
    assert sorted({d.family for d in SAMPLES}) == list(family_names())


def test_the_fingerprint_beside_the_version_is_the_shared_bases() -> None:
    """If this fails, a family name, a parameter name or a parameter kind changed: raise
    `PACKET_VERSION` and set `BASE_FINGERPRINT` to the new value."""
    assert wire.BASE_FINGERPRINT == fingerprint()
