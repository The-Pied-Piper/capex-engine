"""The compute hexagon's registrations: lists the numerics half of every distribution family and
builds the kernel registry. The one place of the compute side that names plugins."""

from __future__ import annotations

from capex_engine.compute.domain.kernel import KernelRegistry
from capex_engine.distributions.dirac.numerics import DiracKernel
from capex_engine.distributions.lognormal.numerics import LognormalKernel
from capex_engine.distributions.uniform_rate.numerics import UniformRateKernel
from capex_engine.distributions.weibull.numerics import WeibullKernel


def kernels() -> KernelRegistry:
    """A new registry of the kernel of every distribution family, under the family's name."""
    registry = KernelRegistry()
    registry.register("dirac", DiracKernel())
    registry.register("lognormal", LognormalKernel())
    registry.register("uniform-rate", UniformRateKernel())
    registry.register("weibull", WeibullKernel())
    return registry
