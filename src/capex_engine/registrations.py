"""The one module that imports plugins: lists them and builds registries and defaults.

Every function builds a fresh value, so nothing is shared between callers. The one exception is
`PACKS`, which is immutable.
"""

from __future__ import annotations

from decimal import Decimal

from capex_engine.adapters.outbound.preset_packs import PresetPacks
from capex_engine.application.inputs import Defaults
from capex_engine.base.lookup import build_distribution
from capex_engine.distributions.dirac.forecast import DiracFamily
from capex_engine.distributions.dirac.numerics import DiracKernel
from capex_engine.distributions.lognormal.forecast import LognormalFamily
from capex_engine.distributions.lognormal.numerics import LognormalKernel
from capex_engine.distributions.weibull.forecast import WeibullFamily
from capex_engine.distributions.weibull.numerics import WeibullKernel
from capex_engine.domain.model import Duration, FamilyRegistry, Rate, Renewal
from capex_engine.domain.numerics import KernelRegistry
from capex_engine.packs import general, rental

_DIRAC = DiracFamily().name

PACKS = PresetPacks((general, rental))
"""The preset packs on offer, immutable.

Adding a pack is one more name in this tuple (import it with
`from capex_engine.packs import general, rental`, then `PresetPacks((general, rental))`), its
folder, and its name in the `packs-independent` contract of `pyproject.toml`. A pack is listed
once it ships its first `presets.yaml`; `trucking` is not listed yet.
"""


def families() -> FamilyRegistry:
    """A new registry of the forecast half (fitting) of every distribution family."""
    registry = FamilyRegistry()
    registry.register(DiracFamily())
    registry.register(LognormalFamily())
    registry.register(WeibullFamily())
    return registry


def kernels() -> KernelRegistry:
    """A new registry of the kernel of every distribution family."""
    registry = KernelRegistry()
    registry.register(DiracFamily().name, DiracKernel())
    registry.register(LognormalFamily().name, LognormalKernel())
    registry.register(WeibullFamily().name, WeibullKernel())
    return registry


def defaults() -> Defaults:
    """What a draft gets for each assumption it leaves empty."""
    return Defaults(
        economy_inflation=build_distribution(_DIRAC, {"value": Rate(Decimal("0.02"))}),
        category_offset=build_distribution(_DIRAC, {"value": Rate(Decimal(0))}),
        current_age=build_distribution(_DIRAC, {"value": Duration(Decimal(0))}),
        quantity=1,
        renewal=Renewal.LIKE_NEW,
    )
