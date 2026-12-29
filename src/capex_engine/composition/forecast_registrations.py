"""The one module that imports plugins: lists them and builds registries and defaults.

Every function builds a fresh value, so nothing is shared between callers. The one exception is
`PACKS`, which is immutable.
"""

from __future__ import annotations

from capex_engine.base.values import Duration, Rate
from capex_engine.composition.preset_packs import PresetPacks
from capex_engine.distributions.dirac.forecast import DiracFamily
from capex_engine.distributions.lognormal.forecast import LognormalFamily
from capex_engine.distributions.weibull.forecast import WeibullFamily
from capex_engine.forecast.application.inputs import Defaults
from capex_engine.forecast.domain.enums import Renewal
from capex_engine.forecast.domain.fitting import FamilyRegistry
from capex_engine.packs import general, rental

PACKS = PresetPacks((general, rental))
"""The preset packs on offer, immutable.

Adding a pack is one more name in this tuple (import it with
`from capex_engine.packs import general, rental`, then `PresetPacks((general, rental))`), its
folder (the `packs-independent` contract names `capex_engine.packs.*`, so it needs no edit).
A pack is listed once it ships its first `presets.yaml`; `trucking` is not listed yet.
"""


def families() -> FamilyRegistry:
    """A new registry of the forecast half (fitting) of every distribution family."""
    registry = FamilyRegistry()
    registry.register(DiracFamily())
    registry.register(LognormalFamily())
    registry.register(WeibullFamily())
    return registry


def defaults() -> Defaults:
    """What a draft gets for each assumption it leaves empty."""
    dirac = DiracFamily()
    return Defaults(
        economy_inflation=dirac.from_params({"value": Rate("0.02")}),
        category_offset=dirac.from_params({"value": Rate("0")}),
        current_age=dirac.from_params({"value": Duration.from_plain("0")}),
        quantity=1,
        renewal=Renewal.LIKE_NEW,
    )
