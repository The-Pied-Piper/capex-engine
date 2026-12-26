"""The one module that imports plugins: lists them and builds registries and defaults.

Every function builds a fresh value, so nothing is shared between callers. The one exception is
`PACKS`, which is immutable.
"""

from __future__ import annotations

from decimal import Decimal

from capex_engine.adapters.outbound.preset_packs import PresetPacks
from capex_engine.application.inputs import Defaults
from capex_engine.distributions.dirac.kernel import DiracKernel
from capex_engine.distributions.dirac.model import FAMILY as DIRAC
from capex_engine.distributions.dirac.model import Dirac, DiracFamily
from capex_engine.distributions.lognormal.kernel import LognormalKernel
from capex_engine.distributions.lognormal.model import FAMILY as LOGNORMAL
from capex_engine.distributions.lognormal.model import LognormalFamily
from capex_engine.distributions.weibull.kernel import WeibullKernel
from capex_engine.distributions.weibull.model import FAMILY as WEIBULL
from capex_engine.distributions.weibull.model import WeibullFamily
from capex_engine.domain.model import Duration, FamilyRegistry, Rate, Renewal
from capex_engine.domain.numerics import KernelRegistry
from capex_engine.packs import general, rental

PACKS = PresetPacks((general, rental))
"""The preset packs on offer, immutable.

Adding a pack is one more name in this tuple (import it with
`from capex_engine.packs import general, rental`, then `PresetPacks((general, rental))`), its
folder, and its name in the `packs-independent` contract of `pyproject.toml`. A pack is listed
once it ships its first `presets.yaml`; `trucking` is not listed yet.
"""


def families() -> FamilyRegistry:
    """A new registry of every distribution family."""
    registry = FamilyRegistry()
    registry.register(DiracFamily())
    registry.register(LognormalFamily())
    registry.register(WeibullFamily())
    return registry


def kernels() -> KernelRegistry:
    """A new registry of the kernel of every distribution family."""
    registry = KernelRegistry()
    registry.register(DIRAC, DiracKernel())
    registry.register(LOGNORMAL, LognormalKernel())
    registry.register(WEIBULL, WeibullKernel())
    return registry


def defaults() -> Defaults:
    """What a draft gets for each assumption it leaves empty."""
    return Defaults(
        economy_inflation=Dirac(Rate(Decimal("0.02"))),
        category_offset=Dirac(Rate(Decimal(0))),
        current_age=Dirac(Duration(Decimal(0))),
        quantity=1,
        renewal=Renewal.LIKE_NEW,
    )
