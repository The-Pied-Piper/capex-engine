"""Cross-check of `replacement_counts` against the `aggregate` library.

`aggregate` is a dev-only cross-check, never a runtime dependency (it is heavy: pandas, SciPy,
matplotlib, IPython and more). It is installed from the `cross-check` dependency group in
pyproject.toml, and this module is skipped when it is missing.

Caution: `aggregate._renewal.renewal_count_pmf` is in a private module of a fast-moving library
(2.1.0 at the time of writing; the ticket's "pre-1.0" is out of date). A new release may rename
or change it; if this
test breaks without a change in capex-engine, check `aggregate` first.

Scope: only where the two agree by construction. `aggregate` takes one wait pmf and treats every
wait as an independent copy of it, so it has no delayed first lifetime. That is why this test
uses age 0 (the first and later lifetimes are the same pmf) and stops there. Age conditioning
is checked in test_renewal.py and test_discretiser.py, against closed forms and brute force.
"""

import importlib

import numpy as np
import pytest

from capex_engine.compute.domain.discretiser import Lifetimes
from capex_engine.compute.domain.grid import Grid, Unit
from capex_engine.compute.domain.pmf import Pmf
from capex_engine.compute.domain.renewal import replacement_counts

pytestmark = pytest.mark.cross_check

pytest.importorskip("aggregate")  # skipped only when the library is missing
renewal = importlib.import_module("aggregate._renewal")  # a renamed module fails loudly

TAIL_TOLERANCE = 1e-12
TOLERANCE = 1e-8
"""Largest allowed gap between P(N >= n) from the two libraries, an absolute probability.

Both do FFT convolutions of the same pmf, so they differ only by rounding (`aggregate` also tilts
the transform to damp wrap-around). Observed gaps are up to about 2e-9, in the far tail."""


def weibull_pmf(grid: Grid, shape: float, scale: float) -> Pmf:
    cdf = 1.0 - np.exp(-((grid.points() / scale) ** shape))
    return Pmf(grid, np.diff(cdf, prepend=0.0))


@pytest.mark.parametrize(
    ("shape", "scale", "size"),
    [
        (1.0, 500.0, 3001),  # exponential: wide spread of counts
        (3.0, 400.0, 3001),  # wear-out: counts tightly bunched
        (1.8, 25.0, 481),  # a typical appliance on a monthly step
    ],
)
def test_counts_match_aggregate_at_age_zero(shape: float, scale: float, size: int) -> None:
    grid = Grid(Unit.TIME, 1.0, size)
    pmf = weibull_pmf(grid, shape, scale)
    ours = replacement_counts(Lifetimes(first=pmf, later=pmf), TAIL_TOLERANCE)

    horizon = float(grid.points()[-1])
    # `aggregate` wants headroom after the horizon, so pad the pmf with zeros.
    padded = np.concatenate([pmf.probabilities, np.zeros(size // 2)])
    _, count_pmf = renewal.renewal_count_pmf(padded, grid.step, horizon, lattice=True)
    at_least = 1.0 - np.cumsum(count_pmf)  # at_least[n - 1] = P(N >= n)

    rows = min(ours.at_least.shape[0], len(at_least))
    assert rows > 3
    np.testing.assert_allclose(ours.at_least[:rows, -1], at_least[:rows], atol=TOLERANCE, rtol=0)
    # Counts that we left out as rarer than the tail tolerance are rare in aggregate too.
    assert at_least[ours.at_least.shape[0] :].max(initial=0.0) < TOLERANCE
