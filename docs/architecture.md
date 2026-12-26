# capex-engine architecture

capex-engine computes how much cash to hold for capital expenditure over time. Each asset or event has a lifetime distribution and a replacement cost. The engine returns the full distribution of spend per period and cumulatively, so callers can read any risk level (P90, P95, ...) without recomputing.

This document records the design decisions the code must follow. Change it in the same pull request as the code that changes the design. The import-linter contracts in `pyproject.toml` are the enforced copy of the dependency rules below.

The engine assumes nothing about who calls it: a web service, a CLI or a notebook all use the same entry points. The design of any such caller lives in its own repository.

## Components

The engine is hexagonal and mirrors the layout of [tax-engine](https://github.com/The-Pied-Piper/tax-engine) (`src/tax_engine`); later mentions of tax-engine refer to that repo. Layers are enforced by import-linter: `factory → registrations → adapters → application → domain`. Plugin packages sit outside the layers and are governed by their own contracts, as `jurisdictions/` are in tax-engine.

```mermaid
flowchart LR
  caller([Caller, e.g. the capex-service adapter])
  subgraph engine[capex_engine]
    factory["factory<br/>composition root"]
    registrations["registrations<br/>lists plugins, builds registries and defaults"]
    subgraph adapters
      yaml["outbound: YamlPresetSource"]
      packsidx["outbound: PresetPacks"]
    end
    subgraph application
      fsvc["ForecastService(kernels, defaults)"]
      psvc[PresetCatalog]
      port[[PresetSource port]]
      inputs["drafts + Defaults"]
    end
    subgraph domain
      model["model<br/>pure Python, Decimal"]
      numerics["numerics<br/>forecast pipeline, NumPy"]
    end
    subgraph plugins
      dists["distributions/<br/>dirac, weibull, lognormal"]
      packs["packs/<br/>general, rental, trucking"]
    end
  end
  caller --> factory
  caller --> fsvc
  caller --> psvc
  caller --> inputs
  caller --> model
  factory --> model
  factory --> registrations
  factory --> yaml
  factory --> fsvc
  factory --> psvc
  registrations --> dists
  registrations --> packs
  registrations --> packsidx
  registrations --> inputs
  registrations --> model
  registrations --> numerics
  fsvc --> inputs
  fsvc --> numerics
  fsvc --> model
  psvc --> port
  psvc --> inputs
  psvc --> model
  inputs --> model
  yaml -. implements .-> port
  yaml --> model
  numerics --> model
  dists --> model
  dists --> numerics
```

- **Application** holds two use cases. Both are concrete classes that callers hold directly, as tax-engine's `TaxComputationService` is; there is no separate inbound port.
  - `ForecastService(kernels: KernelRegistry, defaults: Defaults)`. Its `forecast(draft: PortfolioDraft, settings: ForecastSettings) -> ReserveForecast` resolves the draft into a domain `Portfolio`, filling every assumption the caller left empty from `Defaults`, then calls the domain pipeline. It holds no ports.
  - `PresetCatalog(source: PresetSource)`. `packs() -> tuple[PackInfo, ...]`, `presets(pack) -> tuple[Preset, ...]` and `event_from(preset_id) -> EventDraft` turn presets into drafts the caller can edit. Fields a preset doesn't cover (such as `current_age` and `quantity`) stay empty for `ForecastService` to fill. `event_from` looks the id up across all packs and raises `UnknownPresetError` (a `LookupError`) when none has it. The draft's `id` is the preset id.
  - `PresetSource` is the outbound port, owned by application, like tax-engine's `JurisdictionSource`: `packs() -> tuple[PackInfo, ...]` and `presets(pack: str) -> tuple[Preset, ...]`.
  - **Input types** live in application: `EventDraft`, `InflationDraft` and `PortfolioDraft` mirror the domain types. `id`, `name`, `lifetime`, `cost` and `cost_as_of` are required; `current_age`, `quantity`, `renewal` and the inflation assumptions are optional, each with a fallback in `Defaults`. The domain never sees a draft or a default.
- **Domain** is pure calculation with no I/O.
  - `domain.model`: the `Distribution` and `DistributionFamily` protocols, `FamilyRegistry`, `Fit`, `Quantiles`, `Param`, events, `InflationModel`, `CategoryInflation`, portfolio, settings (`ForecastSettings`, `Period`, `View`, `Step`, `Currency`), presets (`Preset`, `PackInfo`, `PresetOrigin`, `Source`, `FittedFrom`), the forecast types and the value types (`Money`, `Rate`, `Duration`, `CategoryId`, `Renewal`). Pure Python and `Decimal`.
  - `domain.numerics`: the forecast pipeline, `forecast(portfolio, settings, kernels) -> ReserveForecast`, and its parts: discretiser, FFT renewal, dollar mapping, convolution, quadrature over shared assumptions. It also defines `Grid`, `Pmf`, the `Kernel` protocol and `KernelRegistry`, which plugin kernels import.
- **Adapters:** `YamlPresetSource(roots, families: FamilyRegistry)` reads the pack folders it is given and builds distributions through the registry. `PresetPacks` holds the list of pack packages and gives their folders (`roots()`), as tax-engine's `JurisdictionPackages` does. Neither imports a plugin.
- **Plugin packages:** `distributions/` (Dirac, Weibull, lognormal) and `packs/`, the equivalent of tax-engine's `jurisdictions/`. Each distribution plugin has a pure `model.py` and a vectorised `kernel.py`. Each pack is a Python package whose YAML ships as package data.
- **Registrations** is the one place that imports plugins. It lists them and builds fresh registries on every call, as tax-engine's `registrations.units()` does. The only module-level value is `PACKS`, an immutable list, like tax-engine's `JURISDICTIONS`.
  - `families() -> FamilyRegistry` maps a family name to its `DistributionFamily`, used to build distributions from YAML or wire data.
  - `kernels() -> KernelRegistry` maps a family name to its vectorised CDF.
  - `PACKS`, a `PresetPacks` of the pack packages, e.g. `PresetPacks((packs.general, packs.rental, packs.trucking))`, whose `roots()` gives the pack folders. A pack is listed once it ships its first `presets.yaml` (the adapter rejects a pack folder without one), so `PACKS` lists only `rental` until `general` and `trucking` ship theirs.
  - `defaults() -> Defaults` gives the fallback assumptions.
- **Composition root:** `build_forecaster()`, `build_preset_catalog()` and `build_families()` wire registrations and adapters into what callers use, like `build_tax_computation()`. `build_families()` gives callers such as capex-service the `FamilyRegistry` they need to parse and serialise distributions (`from_params`, `params()`) and to fit them from low/typical/high figures (`fit_quantiles`), without importing registrations or plugins.

There is no trace or text renderer. The explanations a user needs are structured data: each event's share of spend (`drivers` on the result) and each fitted distribution's misfit (the `Fit` a fitter returns, for the caller to show or act on).

## Package layout

```text
capex_engine/
  domain/                  pure calculation, no I/O
    model/                 Distribution, DistributionFamily, FamilyRegistry, Fit, Quantiles,
                           Param, value types,
                           events, inflation, portfolio, presets, settings, forecast types
                           (pure Python, Decimal)
    numerics/              forecast pipeline: discretiser, FFT renewal (`renewal.py`), dollar mapping (`dollars.py`), the `forecast()` entry point (`pipeline.py`),
                           inflation scenarios and scaling (`quadrature.py`), convolution and blending (`portfolio.py`); Grid, Pmf, Kernel,
                           KernelRegistry (NumPy)
  application/
    inputs.py              EventDraft, InflationDraft, PortfolioDraft, Defaults
    services/              ForecastService, PresetCatalog
    ports/                 PresetSource
  adapters/
    outbound/              YamlPresetSource, PresetPacks
  distributions/           plugins
    dirac/                 model.py: Dirac, DiracFamily; kernel.py: DiracKernel
    weibull/
      model.py             Weibull (with optional delay), WeibullFamily (parameters + P10/P50/P90 fitter), pure Python
      kernel.py            WeibullKernel: vectorised CDF (NumPy only)
    lognormal/             model.py: Lognormal, LognormalFamily; kernel.py: LognormalKernel
  packs/                   plugins: each a package with YAML as package data
    general/
    rental/                presets.yaml: the rental and homeowner pack
    trucking/
  registrations.py         lists the plugins; builds registries, PACKS and Defaults
  factory.py               build_forecaster(), build_preset_catalog(), build_families()
```

## Dependency rules

| Contract | import-linter type | Rule |
| --- | --- | --- |
| Layers point inward | `layers` | `factory → registrations → adapters → application → domain`, as in tax-engine |
| Adapters use ports only | `forbidden` | `adapters` never import `application`, except `application.ports` (`ignore_imports`). Adapters implement ports and build domain types; they never call services or touch drafts. This narrows the `layers` rule, which on its own would let adapters import any of `application` |
| Model stays plain | `layers` (inside domain) | `domain.numerics` above `domain.model`: numerics may use the model, never the reverse |
| Plugins stay plugins | `forbidden` | `distributions` and `packs` never import `application`, `adapters`, `registrations` or `factory` |
| Plugins are independent | `independence` | Distribution plugins never import each other (`capex_engine.distributions.*`) |
| Packs are data | `forbidden` | `packs` never imports `distributions` or `domain.numerics` |
| Packs are independent | `independence` | Packs never import each other (`capex_engine.packs.*`) |
| No file access in the core | `forbidden` | Sources: `domain`, `application`. Forbidden: `pathlib`, `io`, `importlib` (import-linter can't name `importlib.resources` itself, as a subpackage of an external package). Reading files is the outbound adapters' job. The builtin `open()` can't be caught by an import contract and is left to review |
| YAML only in adapters | `forbidden` | Sources: `domain`, `application`, `distributions`, `packs`, `registrations`, `factory`. Forbidden: `yaml`. `allow_indirect_imports = true`, so `factory → adapters → yaml` passes. Only the outbound adapters read files |
| Core never imports a plugin | `forbidden` | `domain`, `application` and `adapters` never import `distributions` or `packs` |
| Plugin models stay pure | `forbidden` | `capex_engine.distributions.*.model` never imports `capex_engine.distributions.*.kernel` or `capex_engine.domain.numerics` |
| NumPy is contained | `forbidden` | Source modules: `domain.model`, `application`, `adapters`, `registrations`, `factory`, `packs`, `distributions`. Forbidden: `numpy`. `allow_indirect_imports = true`, so `application → domain.numerics → numpy` is allowed. `ignore_imports = ["capex_engine.distributions.*.kernel -> numpy"]` lets kernels import it (use `*.kernel.**` if a kernel becomes a package) |
| SciPy is contained | `forbidden` | Source: `capex_engine`. Forbidden: `scipy`, with `allow_indirect_imports = true`. No `ignore_imports` in v1: import-linter fails on an ignore that matches nothing. When a kernel first needs SciPy, add `"capex_engine.distributions.*.kernel -> scipy"` in the same PR |

`include_external_packages = true` is set once, in the global `[tool.importlinter]` section, so the contracts that name external packages (file access, YAML, NumPy, SciPy) can do so.

"Arrays don't escape" is not an import rule, so a test enforces it instead: `domain.numerics` and the plugin kernels work on `Grid` and `Pmf` wrappers, everything it returns is plain Python, and a test asserts that no field of a `ReserveForecast` holds a NumPy object.

Dependencies: PyYAML and NumPy are required. SciPy is optional for v1; Weibull, lognormal and Dirac can be written with NumPy alone, so SciPy is added only when a plugin needs it.

**Floats.** Arrays live only in `domain.numerics` and the plugin kernels. Scalar probabilities and shape parameters are floats throughout (`Distribution.cdf`, `Weibull.shape`, `quantile(p)`). Money and rates are `Decimal`, and money is rounded to the currency's smallest unit (cents, whole yen) only on output. This is the deliberate break from tax-engine, whose domain has no floats: FFT convolutions need vectorised floats.

## Domain model

Every assumption is a distribution. Where there is no data yet, it is a Dirac delta (a single certain value). All distribution families, Dirac included, are plugins. The domain names no family.

```python
# domain.model: pure Python, no arrays
class Distribution[T](Protocol):
    family: str                        # "dirac", "weibull", "lognormal", ...
    def cdf(self, x: T) -> float: ...   # scalar, for previews and fits

    def params(self) -> Mapping[str, Param]: ...    # inverse of from_params

class DistributionFamily[T](Protocol):
    name: str
    def from_params(self, params: Mapping[str, Param]) -> Distribution[T]: ...
    # Param = float | Duration | Money | Rate: always parsed domain values, never
    # unit strings. Parsing "7.0y" or "25000 USD" is the YAML adapter's job, and
    # the job of callers such as capex-service for wire data
    def fit_quantiles(self, q: Quantiles[T]) -> Fit[Distribution[T]] | None: ...
    # None when the family can't be fitted from quantiles (e.g. Dirac). Otherwise the fit is least
    # squares on ln(t) over the three quantiles, so the fitted P50 need not equal the one given, and
    # misfit is the RMS of ln(fitted/given) (0.0 exact, about 0.05 for 5% off), the same for every
    # family. Quantiles that aren't 0 < P10 < P50 < P90, finite and in float range, raise ValueError

FamilyRegistry   # family name -> DistributionFamily; built in registrations,
                 # used by YamlPresetSource and by callers parsing wire data
                 # register(family), get(name); ValueError on a duplicate or unknown name.
                 # Holds families of different T, so the caller states T on get()

Fit[D](distribution: D, misfit: float)   # what a fitter returns
Quantiles[T](p10: T, p50: T, p90: T)     # plain-language low / typical / high

# value types and settings enums (domain.model)
Money(amount: Decimal, currency: Currency)
Currency(code: str)                          # ISO 4217; only the supported codes, else ValueError
                                             # supported: USD CAD EUR GBP AUD CHF JPY CNY (coded in
                                             # the domain); .decimals = 2, or 0 for JPY
Rate(Decimal)                                # 0.02 = 2% a year
Duration(days: Decimal)                      # "7.0y" parses to this; a year is 365.25 days
CategoryId = str
Renewal = Enum(LIKE_NEW)                     # more kinds later
Period = Enum(MONTH, QUARTER, YEAR)
View = Enum(PER_PERIOD, CUMULATIVE)
Step = Enum(DAY, WEEK, MONTH)                # accuracy knob; DAY is the default

# domain.numerics
Grid(unit, step, size, start=0.0)   # `size` evenly spaced points; unit is Unit.TIME (days),
                                    # Unit.MONEY (smallest currency unit) or Unit.RATE (per year)
Pmf(grid, probabilities)   # probabilities on a Grid; wraps an array, never leaves numerics
                           # and plugin kernels. Non-negative, finite, one per grid point, sum
                           # at most 1 (+1e-9); the missing mass is the tail beyond the grid.
                           # The stored array is a read-only copy
class Kernel[T](Protocol):
    def discretise(self, dist: Distribution[T], grid: Grid) -> Pmf: ...  # vectorised CDF
    # one method for every grid: lifetimes on the time grid, costs on the money
    # grid, shared rates on a fine grid that is cut to the quadrature points
SpendBound(mean_cost, max_cost, replacements, inflation=1.0)   # what money_grid needs of one asset, in the currency's smallest unit; made by spend_bound;
                 # .inflated(smallest, largest) keeps mean_cost and max_cost (the cost before inflation) and sets inflation to the largest
                 # factor (never below 1)
Scenario(weight, economy, offsets)   # one weighted scenario of the shared inflation assumptions: rates per year, the
                 # economy's and one offset for each category in use; .rate(category) = economy + offset (or economy for None).
                 # Made by inflation_scenarios (step 4)
AssetSpend(per_period: tuple[Pmf, ...], cumulative: tuple[Pmf, ...])   # one unit's spend on the money grid; made by asset_spend (step 3)
ScenarioSpend(weight, spends)   # one quadrature point: its weight and the inflated AssetSpend of every event, same order in every scenario
PortfolioSpend(per_period, cumulative, drivers, cumulative_drivers)   # combine_spend(scenarios, quantities) (steps 5 and 6): the portfolio's spend as Pmfs on the
                 # money grid; drivers[j][i] = event i's expected spend in period j (all its units), in the currency's smallest unit;
                 # cumulative_drivers[j][i] the same from the start to the end of period j. A view the spends lack is an empty tuple
Lifetimes(first: Pmf, later: Pmf)   # a lifetime on the time grid: first is the remaining life given
                 # the current age, later a new one. Made by discretise_lifetimes (step 1)
ReplacementCounts(grid: Grid, at_least: NDArray)   # at_least[n - 1, i] = P(n or more replacements
                 # by grid point i); read-only. Made by replacement_counts (step 2), which raises
                 # ValueError if first and later sit on different grids
KernelRegistry   # family name -> Kernel, built in registrations, injected by the factory
                 # register(family, kernel), get(family); ValueError on a duplicate or unknown
                 # family. Like FamilyRegistry, the caller states T on get()

# plugins (distributions/<family>/model.py)
Dirac[T](value: T)        # T is Duration, Money or Rate. Its kernel puts all the mass on the first
                          # grid point at or after the value (below the grid: the first point;
                          # past the grid: none, so it is all tail)
Weibull(shape: float, scale: Duration, delay: Duration = Duration(0))   # lifetime = delay + Weibull(shape, scale), so
                          # cdf(x) = 0 up to the delay and the plain Weibull cdf at x - delay after it.
                          # cdf(x), quantile(p) for p in [0, 1). The fitter works on the two-parameter form:
                          # least squares on ln(t) against ln(-ln(1-p)) over P10/P50/P90, and always
                          # returns delay 0; misfit is the RMS of ln(fitted/given). Needs 0 < P10 < P50 < P90,
                          # else ValueError (never None). A negative delay raises ValueError.
                          # from_params takes an optional `delay`; params() always returns it.
                          # A delay is a published fitting parameter, not a warranty
Lognormal(median: Duration, sigma: float)

# each family's DistributionFamily object exposes its fitter, so callers reach it
# through the FamilyRegistry (build_families()), never by importing a plugin
```

**Shared vs per-asset assumptions.** An assumption's scope comes from where it sits: those on `InflationModel` are shared, those on `CapexEvent` are per asset. Per-asset ones are combined by convolution; shared ones are integrated over as weighted scenarios on the outside, because every asset sees the same value. No assumption has a default in the domain: every one is required, and typed only as a `Distribution`.

```python
InflationModel(
    economy: Distribution[Rate],                       # layer 1, shared by all
    categories: Mapping[CategoryId, CategoryInflation], # layer 2, shared within a category
)
CategoryInflation(offset: Distribution[Rate])           # rides on top of layer 1

CapexEvent(
    id: str, name: str,
    lifetime: Distribution[Duration],      # per-asset
    cost: Distribution[Money],             # per-asset; layer 3 of inflation lives here
    cost_as_of: date,                      # inflation applies from this date
    current_age: Distribution[Duration],
    quantity: int,                         # identical units share one computation
    category: CategoryId | None,           # picks the layer-2 inflation, else economy only
    renewal: Renewal,                      # LIKE_NEW in v1
    origin: PresetOrigin | None,           # preset id, fitted_from, estimates, sources; None if custom
)

Portfolio(events: tuple[CapexEvent, ...], inflation: InflationModel)

Preset(id, name, lifetime, cost, cost_as_of,
       renewal: Renewal,                   # required in packs
       category: CategoryId | None,        # optional in packs; passed through to the draft
       origin: PresetOrigin)
PackInfo(name: str, version: str)
Source(title: str, url: str, retrieved: date,
       covers: tuple[str, ...] = ("lifetime", "cost"))   # title and url must not be blank; covers is
                                                       # the assumptions this source backs
PresetOrigin(
    preset_id: str,
    fitted_from: Mapping[str, FittedFrom], # per assumption, e.g. {"lifetime": Quantiles(4y, 6y, 9y)};
                                           # FittedFrom = Quantiles[Duration] | Quantiles[Money] | Quantiles[Rate]
    sources: tuple[Source, ...],           # together they cover both "lifetime" and "cost", else ValueError
    estimates: Mapping[str, str] = {},     # per assumption, e.g. {"lifetime": "range read as P10 and P90"}:
                                           # what was assumed instead of read from the source; empty when
                                           # every assumption is sourced. A blank note, or a key that is not
                                           # an assumption of the preset ("lifetime" or "cost"), raises
                                           # ValueError at construction, as a blank Source title does
)
```

**Drafts and defaults live in application, not the domain.** Callers build a `PortfolioDraft` of `EventDraft`s, where the assumptions that have a fallback may be left empty. `Defaults` is an application type; `registrations.defaults()` builds the value (economy inflation `Dirac(2%)`, category offset `Dirac(0)`, current age `Dirac(0)`, quantity 1, renewal like-new) and the factory injects it into `ForecastService`, which resolves the draft into a complete domain `Portfolio` before calling the domain. Changing a default, or using another family as one, is a one-line change in registrations.

```python
# application.inputs
EventDraft(id, name, lifetime, cost, cost_as_of,                  # required
           current_age=None, quantity=None, renewal=None,         # None = use Defaults
           category=None, origin=None)                            # None passes through
InflationDraft(
    economy: Distribution[Rate] | None = None,                    # None = Defaults.economy_inflation
    categories: Mapping[CategoryId, Distribution[Rate] | None] = {},
)   # a category an event uses that is missing here, or None, gets Defaults.category_offset
PortfolioDraft(events: tuple[EventDraft, ...], inflation: InflationDraft = InflationDraft())
Defaults(
    economy_inflation: Distribution[Rate],
    category_offset: Distribution[Rate],
    current_age: Distribution[Duration],
    quantity: int,
    renewal: Renewal,
)
```

**Settings** hold scope, output, economics and accuracy. Accuracy knobs are public, with safe defaults. Nothing here is an assumption, so nothing here is a distribution.

```python
ForecastSettings(
    start: date, horizon: Duration,                 # scope
    currency: Currency,                             # economics
    report_period: Period = Period.YEAR,            # output: MONTH | QUARTER | YEAR
    views: frozenset[View] = frozenset({View.PER_PERIOD, View.CUMULATIVE}),
    time_step: Step = Step.DAY,                     # accuracy
    money_step: Money | None = None,                # None = automatic
    tail_tolerance: float = 1e-9,
    inflation_points: int = 16,                     # quadrature points for shared assumptions
)
```

**Output: distributions, not bands.** Risk levels are queries on the result. Each period's distribution is stored as a plain quantile table built by numerics, so no array reaches the model.

```python
ReserveForecast(
    per_period: tuple[PeriodDistribution, ...],   # spend within each period
    cumulative: tuple[PeriodDistribution, ...],   # spend from start to end of each period
)
PeriodDistribution(
    start: date, end: date,
    table: tuple[tuple[float, Money], ...],       # (cumulative probability, amount), fine grid
    expected: Money,
    drivers: Mapping[str, Money],                 # each event's expected share
    def quantile(self, p: float) -> Money: ...    # pure-Python interpolation on the table
    def cdf(self, x: Money) -> float: ...
)
```

The table runs from probability 0 to 1, and neither probabilities nor amounts decrease, so every `p` in [0, 1] has a quantile. `quantile(p)` raises `ValueError` outside [0, 1]. Both methods interpolate linearly between table points, and `cdf` clamps to 0 below the first amount and 1 at or above the last. `ForecastSettings` rejects a non-positive horizon, empty `views`, a `money_step` that is non-positive or in another currency than `currency`, `tail_tolerance` outside (0, 1), and `inflation_points` below 1.

## How the calculation works

All six steps live in the domain, in `domain.numerics.forecast()`. `ForecastService` only resolves the draft and calls it. The engine computes the distributions deterministically, by weighing probabilities with FFT convolutions. Nothing is sampled. Monte Carlo is kept as the test oracle, and as the route to assets that affect each other, should that ever be modelled.

1. **Lifetimes onto a grid.** Each lifetime distribution is discretised on the time grid (daily by default) using its family's kernel from the `KernelRegistry`. The first lifetime is conditioned on the asset's current age; later ones start new. `discretise_lifetimes(lifetime, current_age, kernels, grid, tail_tolerance) -> Lifetimes` returns `Lifetimes(first, later)`, two `Pmf`s on the time grid; `grid` must be a `TIME` grid starting at 0, else `ValueError`. `current_age` is a distribution, discretised with its kernel on the same step. The age is therefore rounded up to the next grid point, so an off-grid age is off by less than one step (the `time_step` accuracy knob); an on-grid age is exact. Each age point `k` with probability `w` gets the remaining life given survival past it (cell `i >= 1` holds `P(L in cell k+i) / P(L > age)`, cell 0 holds nothing), and the results are mixed by `w`. The age grid grows from the horizon by doubling until `1 - tail_tolerance` of the age is on it, up to 2^22 points, beyond which it raises `ValueError`; the age mass still off the grid (within tolerance) is spread over the other ages by renormalising. Age 0 is a new asset, so `first` equals `later`. An age with survival below `tail_tolerance` (older than essentially all the mass) fails at once: all its mass goes on the first grid point, never a division by zero. Lifetime mass beyond the horizon stays in each `Pmf` as its missing tail.
2. **Replacement counts per asset (renewal).** The time of the n-th replacement is a sum of lifetimes, so its distribution is a convolution, done with FFT. P(at least n replacements by t) is the CDF of that sum. This needs no age state. `replacement_counts(lifetimes, tail_tolerance) -> ReplacementCounts` takes the `Lifetimes` from step 1 and returns `at_least[n - 1, i]`, the probability of `n` or more replacements by grid point `i`. The n-th replacement time starts as `first` and is convolved with `later` once per further count. Only the first `size` entries of each convolution matter, so the FFT is at least `2 * size - 1` long (the next power of two); a shorter one would wrap the far end round onto the early points. Counting stops at the first `n` whose probability by the end of the grid is below `tail_tolerance`, so an asset that almost surely does not fail inside the grid has no rows. It raises `ValueError` after 1000 counts (a lifetime that can end at once). A caller that uses only the first `r` rows passes `row_limit=r`, and counting then stops quietly after `r` rows (`asset_spend` uses it for the later lifetimes, of which it needs one row fewer than it has replacements). Each lifetime sits on a grid point, so the n-th time is a sum of `n` rounded values and the rounding error grows with `n`; a finer `time_step` shrinks it. The function knows nothing of `quantity`: identical units give the same `Lifetimes`, so the caller (`forecast()`) calls it once per distinct asset and shares the result.
3. **Counts into dollars per asset.** Combine the count distribution with the cost distribution for each reporting period, per period and cumulatively. `asset_spend(lifetimes, counts, cost, ends, tail_tolerance, views) -> AssetSpend` (`views` defaults to both) takes the cost of one replacement as a `Pmf` on the money grid and the time-grid index where each period ends (period `j` covers the points after `ends[j - 1]` up to and including `ends[j]`, the first from point 0). The spend of `n` replacements is the cost convolved `n` times; all the powers are done at once with one FFT, as a polynomial in the cost's spectrum, weighted by the probability of `n` replacements. Cumulative spend uses `counts` as it is. Per-period spend cannot: counts in different periods depend on each other (a replacement just before a boundary makes one just after it unlikely), so `at_least` does not give the count inside a period. The count in `(a, b]` comes from the point `r` of the first replacement after `a`, which either is the first lifetime, or follows a replacement at `s <= a` (the expected replacements at each point, `renewal density`, is the difference of `at_least` summed over `n`) with a later lifetime; the remaining ones are `k - 1` later lifetimes that must fit in `b - r`. So cumulative spend is the convolution of per-period spend only when the replacements in different periods are independent (a certain lifetime, or a geometric one), and the engine never relies on that. A view not in `views` is an empty tuple in the `AssetSpend`, and the per-period view, which needs the renewal of the later lifetimes, is not built at all without it. A cost has no inflation here: scaling it for the shared inflation scenario is step 4's job, and `cost_as_of` only matters there. The money grid is shared by all assets, so it is built once, before step 3. `spend_bound(cost, counts, quantity, kernels, tail_tolerance) -> SpendBound` gives an asset's lower bound on its mean cost, `max_cost` (the point holding all but `tail_tolerance` of one replacement's cost, found on a probe grid whose step doubles) and `replacements` (the most replacements counted, times `quantity`). `money_grid(bounds, money_step, currency)` makes a grid with one point per step of every replacement at its largest cost, plus one: each cost is rounded up to a whole number of steps, so sizing by money alone would leave it short. `asset_spend` raises `ValueError` if more than `tail_tolerance` of the cost lies beyond what the most replacements can put on the grid (the cost tail the grid was built to leave out is dropped, never wrapped), so spend is never silently cut off. `AssetSpend` is for one unit of the asset; `quantity` is combined in step 5, and the inflation factors of step 4 must be counted when the grid is built: `SpendBound.inflated(smallest, largest)` takes the smallest and largest factor over every scenario and date (`factor_bounds`): it keeps the mean (the step is set from the cost before inflation, which is what is put on the grid), and records the largest (at least 1) as `inflation`. The cost is put on the money grid first and the spend scaled after, so `money_grid` counts `ceil(ceil(max_cost / step) * inflation)` points for each replacement, and `max_cost` stays the cost before inflation. With `money_step` given, that step is used and `ValueError` is raised if it needs more than 2^22 points. With `money_step` `None` the step is `RELATIVE_ERROR` (0.5%) of the smallest asset's mean cost, rounded down to 1, 2 or 5 times a power of ten (never below one smallest currency unit). Costs are rounded up to the grid, by less than one step, so the expected spend is overstated by less than 0.5%. That bound holds while the smallest mean cost is at least 200 smallest currency units (below that the one-unit floor makes it up to 1% at $1), and while the grid needs at most 2^22 points: about 21,000 times (0.5% of 2^22) the smallest mean cost in total, counting every replacement at its `max_cost` times its `inflation` (the figure divides by the largest inflation factor). Beyond that the step widens to the smallest that fits 2^22 points, and the bound grows in proportion while the replacements are few next to 2^22; with 2^22 replacements or more `money_grid` raises `ValueError`; with inflation each replacement takes at least `ceil(inflation)` points, so it is `2^22 / ceil(inflation)` replacements or more. Where inflation is what forces the widening, the step is not allowed past 5% of the smallest mean cost (`MAX_INFLATED_STEP`) when that is also more than twice the step without inflation (a portfolio already that coarse is accepted unless inflation more than doubles its step, which a certain rate can also do over a very long horizon, such as 2% over more than 35 years; then only a `money_step` given by the caller helps; the message names the step in the currency's units, as `money_step` is): a scenario of tiny probability with a very large factor (a skewed rate's far tail) would otherwise coarsen every asset's money for a spend it almost never reaches, so `money_grid` raises `ValueError` naming the factor and the ways out (fewer `inflation_points`, a larger `tail_tolerance`, a narrower rate, or a `money_step` given by the caller)
4. **Shared assumptions on the outside.** Shared assumptions (inflation's economy and category layers) are integrated at a handful of weighted quadrature points. Within each point, assets are independent. `quadrature.py` holds this step.
   - **Scenarios.** `inflation_scenarios(inflation, categories, kernels, points, tail_tolerance) -> tuple[Scenario, ...]` gives at most `points` (`inflation_points`) scenarios. `categories` are the categories the events use (`None` for an event with only the economy's inflation); a category nobody uses takes no points. The economy and each category's offset are independent, so the scenarios are every combination of their points, and each scenario carries one offset per category: assets in one category see the same offset in every scenario, which keeps their correlation (two assets with a shared uncertain offset have four times the variance of one, two with separate offsets twice). An uncertain rate is put by its family's kernel on a fine rate grid (`Unit.RATE`, 2048 points) that spans all but `tail_tolerance` of it, then cut to the Gauss rule of that distribution (`size` points and weights that give its mean, its variance and every moment up to degree `2 * size - 1` exactly, found with Lanczos on the fine grid; the points lie inside the rate's range and the weights are positive). A skewed rate keeps its spread: equal-width cells would cover mostly empty tail and lose most of it. The range is found with the distribution's own `cdf`, so the domain names no family; the mass outside it is spread over the rest by renormalising, as in step 1. A rate whose range is narrower than 1e-12 a year is one certain value (a Dirac) and takes exactly one point at that value, so with Dirac inflation there is one scenario and no quadrature error. The uncertain rates share the `points`: with `k` of them each gets about `points ** (1 / k)` points, the economy taking any spare points first (16 points: one rate 16 points, two 4 each, three 4, 2 and 2). A rate needs at least two points, so `ValueError` is raised when `2 ** k` is more than `points`; `points = 1` makes every rate its mean. A scenario in which an event's total rate is -100% a year or less raises `ValueError`, as does a rate with more than `tail_tolerance / 2` of its probability at -100% a year or less or beyond reach (no upper end found by doubling to 2^60 a year).
   - **The factor.** An event of category `c` sees the rate `economy + offset[c]` in a scenario (offsets add to the economy's rate, they do not compound with it), and a cost dated `cost_as_of` has grown by `(1 + rate) ** years` at a date, compounded annually, with `years` counted from `cost_as_of` to that date in days over 365.25 (`inflation_factors`). A date before `cost_as_of` has a factor below 1.
   - **Scaling an asset's spend.** An asset's spend is built once, without inflation (step 3), and each scenario scales it: `inflate_spend(spend, counts, factors, ends, tail_tolerance)`. A replacement should be inflated by the factor of its own date, but a spend per period or cumulative has no dates, so each spend is scaled by one factor: the average of the scenario's factors over the dates the asset is expected to be replaced in, weighted by the probability of a replacement on each date (the renewal density of step 3). For a period the dates are the period's; for cumulative spend up to the end of period `j` they are all dates up to it. Because scaling a sum of costs by `f` is the same as scaling each cost by `f`, this is the same as inflating every replacement of the period (or of the window) by that one factor. The expected spend is then exact, per period and cumulatively, and the two views agree: the expected cumulative spend is the sum of the expected per-period spends. A view that `asset_spend` did not build stays empty. Building cumulative spend from the scaled per-period spends is not an option: that is the convolution step 3 rules out, because the counts of different periods depend on each other. Scaling moves each probability onto the two money grid points around its new amount, which keeps the mean; `ValueError` is raised if more than `tail_tolerance` of the probability would pass the end of the grid.
   - **What the one factor leaves out.** Its error is in the shape of the distribution, never in the mean. (a) In a period, the factor varies across the period's own dates (about the rate times the period's length, so about 3% across a year at 3% inflation). (b) In a cumulative window, the number of replacements and their dates go together: many replacements by a date means the last ones came late, at higher factors, so the upper tail is understated, and the number of replacements by a date is spread over dates that one factor does not follow. Measured against a Monte Carlo simulation of the whole process (uniform lifetimes, a certain cost, a certain inflation rate, 30 years, 300,000 to 400,000 paths, daily steps): per-period spend is within 2.6% of the mean in the area between the two distribution functions (annual periods; this includes the simulation's own noise). Cumulative spend over 30 years, with lifetimes of 8 to 14 years and 3% inflation, is 5% low at P90, 7% low at P95 and 9.5% low at P99, with P50 and the mean within 1%; with lifetimes of 15 to 30 years (one replacement, dated anywhere in the window, gets one factor; figures from the correctness and architecture reviews of the PR, not rerun here) it is 17% low at P95 and 18.8% at P99 at 3% inflation, and 26% low at P95 and 28.6% at P99 at 5%; with lifetimes of 5.5 to 7 years and 5% inflation it is 9.5% low at P95 and 11.5% low at P99; with lifetimes of 6.8 to 7.4 years and 3% it is within 1.5%, so the error grows with the spread of the lifetimes, the length of the window and the rate. The Gauss rule, the grid sizing and the per-period figures are not affected. The scenarios integrate smooth functions of the rate to high accuracy (the Gauss rule is exact for polynomials up to degree `2 * size - 1`), so the mean and variance are those of the rate on the fine grid, exact for it. Quantiles are another matter: a Gauss rule matches moments, not the upper quantile of a skewed rate. With 16 points and one certain replacement at 30 years, P95 is 2.9% low for a rate uniform on 0% to 6% and 24.8% low for an exponential rate with a mean of 2% (architecture review of the PR, not rerun here); and for a very heavy-tailed rate the fine grid is too coarse for the rate itself (a lognormal with sigma 1.5 has its mean rate 34% high; both reviews of the PR, rerun by one). Per-period quantiles carry the same scenario error when the rate is uncertain, so the gap above (cumulative) and this one (per-period and cumulative, uncertain rate) both apply to the quantiles of any inflated spend. The Monte Carlo oracle (#19) must allow for this gap in the upper quantiles of cumulative spend with inflation, or a later change must price each replacement by the count it comes with (the factor of the replacements, given how many there are by the date, computed from the same convolutions as step 3; in prototyping it cut the P99 gap of the first case from 9.5% to 4% and changed nothing for very wide lifetimes, and it does not capture the spread of dates at a given count).
5. **Assets combined by convolution.** At each point, convolve the per-asset dollar distributions on the money grid (an asset's `quantity` identical units are its one-unit spend convolved that many times), then blend the points by their weights. `combine_spend(scenarios, quantities) -> PortfolioSpend` takes one `ScenarioSpend` per quadrature point (its weight and the inflated `AssetSpend` of every event, in the same order and with the same periods in every scenario) and the events' quantities. Each convolution is an FFT of at least `2 * size - 1` points (the next power of two, so two spends never wrap), and its result is cut back to the money grid at once, so a sum of any number of units and events never wraps round onto small spends; what passes the end of the grid is dropped, so the `Pmf`s sum to at most 1 (the grid is built so that only the cost tail within `tail_tolerance` of each replacement can pass it). Each result is also scaled down if rounding made its total more than the two spends it came from had (at most 1), which a long chain of units would otherwise accumulate past `Pmf`'s limit. An event's `quantity` units are its one-unit spend convolved by repeated squaring; the events are then convolved, and the scenarios' results are added weighted by their weights. The order of the events cannot matter. Every convolution is a full FFT of the money grid, about `log2(quantity)` of them per event and view, so a large grid and many scenarios cost real time (see Measured, below). `ValueError` is raised for no scenario or event, a weight that is negative or weights that do not add up to 1 (to 1e-9), a `quantity` below 1, no period, spends that differ in event count, period count or money grid, or a grid that is not a MONEY grid starting at 0.
6. **Drivers.** Each event's expected share per period is attached to the result: `PortfolioSpend.drivers[j][i]` is event `i`'s expected spend in period `j` for all its units, blended over the scenarios, in the money grid's units (the currency's smallest unit). It comes from the per-period spend, so the drivers of a period add up to that period's expected spend, up to the tail dropped from the grid. `PortfolioSpend.cumulative_drivers[j][i]` is the same for the spend from the start to the end of period `j`: the mean of the event's cumulative spend, which equals the sum of the per-period drivers up to `j` because the two views agree (step 4). A view the spends do not have gives no `Pmf`s and no drivers for it.

**The entry point and the roll-up.** `forecast(portfolio, settings, kernels) -> ReserveForecast` (`domain/numerics/pipeline.py`, exported from `domain.numerics`) runs the steps above and builds the result. The horizon is read as a whole number of days, rounded up, everywhere: in the grid, the period ends and the reported dates. The time grid has a step of one day, seven days or a twelfth of a Julian year (`time_step`) and covers the horizon, rounded up to a whole step. Reporting periods are whole calendar months, quarters or years counted from `start` (a start on the 31st gives the last day of shorter months, a start on 29 February gives 28 February in other years); the last period is cut where the horizon ends, so it can be short. A period ends at the grid point nearest its end day (the last one at the last grid point), and a replacement belongs to the period of the grid point it lands on: exact at the daily step, within half a step otherwise, except that the last period includes the whole last step, which can run up to a step past the horizon. A replacement exactly at a boundary, such as a certain 365-day life from 1 January, belongs to the earlier period, because the period covers the points up to and including its end (step 3). A period that would end on the same grid point as the one before (a short last period, or a month against a month-long step) has no grid point of its own: it spends nothing and its cumulative spend is that of the period before. `views` decides what is built: `asset_spend`, `inflate_spend` and `combine_spend` build only the views asked for, and the per-period view, which costs the most, is skipped entirely when only the cumulative one is wanted. The scenarios are combined one at a time and added into the blend by weight (`combine_spend` of a single scenario, weight 1), so only one scenario's inflated spends are in memory at once; the uninflated spends of every event and period still are (issue #83). Steps 1 to 3 run once for each event, so `replacement_counts` runs once per event whatever its `quantity` (step 2). The inflation sizing and scaling sit in two small functions of the module, `_inflated_bound` and `_inflate`; a different treatment of inflation (issue #80) would change those two, and could also change what `forecast()` passes them (the lifetimes and the cost `Pmf`). Each period's `Pmf` becomes a quantile table read at every 0.1% of probability and, in the upper tail, finer (99.9%, 99.95%, 99.98%, 99.99% and so on to 1 - 1e-9), each amount the smallest grid point with at least that probability, so the table is a step function sampled at those levels and `quantile` and `cdf` interpolate between its points. The table is divided by the `Pmf`'s total, so the cost tail the money grid leaves out does not show, and its first and last amounts are where `noise` of the probability lies below and above, `max(1e-10, 2e-13 * replacements)` for `replacements` the most replacements counted (`SpendBound.replacements`: step 2's rows times `quantity`) summed over the events. The FFTs leave rounding noise in the far ends of a spend that grows with the replacements convolved: measured up to about 1.3e-13 for each replacement (3,000 units replaced three times each, beside a dearer event, leave 1.2e-9; 50,000 single replacements 4.8e-9). It is a cut of probability from each end, not a floor per grid point, so a long thin tail is kept down to the cut; for a portfolio of 5,000 or more replacements the cut passes 1e-9, so the top levels of the table (1 - 1e-9 first, more as the replacements grow) read the last amount kept. `expected` and each driver are means over the grid, unrounded and to 12 significant digits, in the currency's units, converted from the grid's smallest unit; the caller rounds with `Money.rounded()`, so "rounded only on output" in the Floats paragraph means the caller's output step. `ValueError` is raised for a portfolio with no event, repeated event ids, a cost in another currency than the forecast's, and a horizon whose last day is past the last date `datetime.date` can hold.

**Measured in prototyping** (throwaway scripts): step 2 for 100 assets over 30 years took about 0.2 s, and matched a 2-million-path Monte Carlo within sampling noise at daily steps. Monthly steps were off by up to about 1 percentage point. Steps 3 to 5 are measured below.

**Measured** (ticket #41; `tests/domain/numerics/pipeline_benchmark.py`, not run by pytest; the commands are in its docstring). Machine class: a cloud container with 4 vCPUs (Intel Xeon at 2.1 GHz, x86_64), 16 GB of memory, Linux, Python 3.13, NumPy 2.5. The portfolio is 100 events of one unit each over 30 years, daily steps, 30 annual reporting periods, both views, Weibull lifetimes (shape 1.5 to 4, scale 8 to 24 years) at ages 0 to 9 years, and certain replacement costs of $5,000 to $20,000. Seconds per step, one process, peak memory of the process:

| Case | Money grid | Scenarios | 1+2 | 3 | 4 | 5 | Total | Peak memory |
|---|---|---|---|---|---|---|---|---|
| 100 events, certain 3% inflation, money step $3,000 | 9,595 | 1 | 0.7 s | 4.8 s | 1.4 s | 3.9 s | 10.8 s | 1.0 GB |
| 100 events, certain 3% inflation, money step $600 | 42,596 | 1 | 0.5 s | 10.2 s | 10.6 s | 26.9 s | 48 s | 4.1 GB |
| 100 events, rate uniform on 0% to 6%, 4 points, money step $3,000 | 19,796 | 4 | 0.6 s | 6.5 s | 12.6 s | 33.8 s | 54 s | 4.7 GB |
| 100 events, rate uniform on 0% to 6%, 16 points, money step $10,000 | 8,257 | 16 | 0.8 s | 4.4 s | 23.7 s | 61.0 s | 90 s | 6.6 GB |
| 10 events, certain 3% inflation, automatic step ($20) | 108,766 | 1 | 0.1 s | 2.3 s | 2.3 s | 6.5 s | 11 s | 1.1 GB |

Steps 1 and 2 together take 0.5 to 0.8 s for 100 events (the prototype's 0.2 s was step 2 alone). One convolution inside `combine_spend` (a full FFT of the money grid, three transforms; measured alone, so it includes some fixed overhead at small sizes) takes 0.003 s on 2^14 points, 0.008 s on 2^16, 0.036 s on 2^18, 0.13 s on 2^20 and 0.74 s on 2^22 (and 0.45 GB of memory on 2^22).

What this shows:

- **Memory is the limit, not time.** An `AssetSpend` holds `2 * periods` arrays of the money grid's size (60 for 30 annual periods, 8 bytes a point), and step 4 makes one per scenario, so the spends take about `events * 2 * periods * money points * scenarios * 8` bytes, and the process needs that times `(scenarios + 1) / scenarios` (the uninflated spends are kept beside the scenarios') plus working memory: measured peaks are 4.7 GB for 4 scenarios and 6.6 GB for 16, against 3.8 GB and 6.3 GB by the formula. At the automatic step (0.5% of the smallest mean cost) the portfolio above needs a money grid of 1.24 million points with a certain rate, and 2.9 million with the uncertain rate above, which is 59 GB and 139 GB of spends for one scenario (and 2.2 TB for 16). That is more than the container has, so those runs were not made. A 10-event portfolio at the automatic step fits (the last row), but 10 events with 16 uncertain-rate scenarios at the automatic step was killed by the container for lack of memory. So at the engine's stated accuracy a 100-event portfolio with 30 annual periods cannot be forecast on a machine of this class; the table's rows use money steps of $600 to $10,000 against costs of $5,000 to $20,000, far coarser than the 0.5% the engine aims for, so they measure speed, not accuracy.
- **Step 5's time follows the convolution count.** Each view and period needs about one convolution per event (more for `quantity` above 1), so the 100-event portfolio makes about 6,000 per scenario: 5,940 times 4.5 ms is the 27 s in row 2. At the automatic step (1.24 million points, an FFT of 2^22) that is 6,000 times 0.13 to 0.74 s, from 13 minutes to over an hour for one scenario, and 16 scenarios multiply it (extrapolated from the convolution times above, not run end to end).
- **What `forecast()` holds.** The table and its `scenarios` factor describe this benchmark, which builds every scenario's spends before combining them. `forecast()` combines one scenario at a time, so it holds the uninflated spends of every event and period plus one scenario's inflated ones: about `2 * events * 2 * periods * money points * 8` bytes whatever the number of scenarios. That removes the `scenarios` factor but not the rest, and the uninflated and one scenario's inflated spends are both held, so for 100 events at the automatic step `forecast()` needs about 2 times the 59 GB (certain rate) or 2 times the 139 GB (uncertain rate) of one scenario's spends, whatever the number of scenarios: more than 16 GB either way (issue #83 is about the rest).
- **Steps 3 and 4.** Step 3 has a part that does not depend on the money grid (about 3 s for 100 events: the per-period counts) and a part that does. Step 4 (scaling every period's spend) grows with the money grid and with the number of scenarios, and at 4 to 16 scenarios or a grid of 40,000 points it takes as long as step 3 or longer.

The time budget test (`tests/domain/numerics/test_pipeline_budget.py`) runs the first row's case and fails above 120 s, about ten times what it took here. It guards against a large regression, not against a small one; the figures above are for people, and are not checked.

**Tests:** the pipeline is tested directly in the domain, without the application layer. At a fine time step it must match a large Monte Carlo run on the same model, within tolerance. Distribution fits get round-trip tests, and known closed forms (an exponential lifetime gives a Poisson process) give exact checks. The `aggregate` library is a dev-only cross-check of the replacement counts at age 0, where its iid waits match ours (it has no delayed first lifetime, and it is heavy and fast moving, and its renewal function is in a private module). It sits in the `cross-check` dependency group, never in the runtime dependencies, and its test is skipped when it is missing. The comparison with Monte Carlo has to allow for the known gaps of step 4 in the upper quantiles with inflation (cumulative spend, and any spend with an uncertain rate).

## Preset packs

Presets are YAML data files grouped into packs. Each pack is a Python package listed in `registrations.PACKS`, a `PresetPacks`, once it ships its `presets.yaml`; the factory passes the pack folders (`PACKS.roots()`) to `YamlPresetSource`, which reads whatever it is given. Adding a pack means creating its folder, adding one line to registrations and adding its name to the `packs-independent` contract's `modules` list in `pyproject.toml`; the adapter and the core never change. This is how tax-engine loads jurisdictions.

```yaml
# capex_engine/packs/trucking/presets.yaml
pack: trucking
version: "2026.1"                       # a string, so 2026.10 stays 2026.10
presets:
  - id: trucking.engine-overhaul
    name: Diesel engine overhaul (Class 8)
    category: heavy-trucks              # picks the category inflation layer
    lifetime:
      family: weibull
      params: { shape: 3.87, scale: 7.0y }
      fitted_from: { p10: 4y, p50: 6y, p90: 9y }   # optional, on any assumption
    cost:
      family: dirac
      params: { value: 25000 USD }      # until there is data for a range
    cost_as_of: 2026-01-01
    renewal: like_new
    source: { title: "<cited source>", url: "<url>", retrieved: 2026-11-20 }
```

A preset whose life and cost come from different publishers gives `source` as a list, one entry per source document, each saying what it backs. The same document appears twice when different pages back the lifetime and the cost:

```yaml
    source:
      - { title: "<life source>", url: "<url>", retrieved: 2026-12-26, covers: [lifetime] }
      - { title: "<cost source>", url: "<url>", retrieved: 2026-12-26, covers: [cost] }
```

- Every assumption has the same shape: `family`, `params`, an optional `fitted_from` and an optional `estimate` note (below). The adapter parses unit strings (`7.0y`, `25000 USD`), looks up `family` in the injected `FamilyRegistry` and calls `from_params(params)`, so no YAML reaches the domain. The adapter reads `presets.yaml` in each root it is given (a root is an `importlib.resources` folder, so packs work from an installed wheel). It checks everything when it is created and raises `PresetFileError`, which names the file, the preset id and the field, for a non-string `version`, a missing `source`, an unknown family, a malformed unit string or an unknown field. It also rejects a repeated YAML key, a duplicate pack name and a duplicate preset id within a pack. Rules about the values themselves live in the domain, not the adapter: `Preset` rejects a lifetime in money, a cost in time, or a cost whose `fitted_from` is in another currency than its params, and `PresetOrigin` rejects a `fitted_from` that is out of order or mixes currencies, a source whose `covers` is empty or names something other than `lifetime` or `cost`, and sources that between them leave the lifetime or the cost uncovered; the adapter turns those `ValueError`s into `PresetFileError`. `PresetCatalog.event_from()` raises `ValueError` if two packs offer the same preset id. `presets(pack)` raises `LookupError` for a pack it doesn't have.
- `PresetCatalog.event_from()` gives an `EventDraft` with those values and `origin` set. The caller can change any field, and anything still empty is filled from `Defaults` at forecast time.
- Every number needs a `source`. A single mapping backs both the lifetime and the cost unless it has `covers`. A list has one entry per source document and each entry has `covers`, a list drawn from `lifetime` and `cost`; together the entries must cover both, and `PresetOrigin.sources` holds them. When a shape is borrowed from another product (form (d)), its source is listed too, covering the lifetime. CI fails if a number has no source, like the tax-engine rule that datasets are copied as printed. `tests/test_preset_sources.py` loads every pack in `PACKS` and fails, naming the preset, for a missing or blank source field, an assumption no source covers, a blank estimate note, or a `fitted_from` that fitting again does not reproduce (P10, P50 and P90 within 1%, misfit at most 0.05; see Estimates). It cannot tell whether a figure ought to have been labelled an estimate; review does that.

### Conventions for pack authors

The rental pack set these; the general and trucking packs follow them.

- A pack names the categories its items need, so a caller can attach a category inflation layer to each (the rental pack uses `residential-building` for all of its items). Packs ship no inflation figures.
- `cost_as_of` is 1 January of the year the source labels its dollars with. The preset never moves a cost to another year; the engine inflates from `cost_as_of`.
- The cost is a `dirac`. When a source gives only a range of costs, the preset takes the midpoint and the cost carries an `estimate` note saying so. When a source gives a figure for a job that differs from the preset's item (an upscale job, a whole house), the note says how it differs.
- A published Weibull is stored as printed even when its mean does not match the average printed beside it; a comment in the YAML records the mismatch. A shape borrowed for form (d) comes from a sourced Weibull (form (a) or (c)) of a similar product (the rule in the form (d) row); the donor is named in the `estimate` note and the donor's source document is listed with `covers: [lifetime]`. With no similar product with a sourced Weibull, the item gets no preset.
- An item that has a life but no usable cost, or a cost but no usable life, gets no preset. The research note says why.
- Names and descriptions use no landlord-only or owner-only wording.

### Lifetimes are time only

The engine takes lifetimes as `Duration` and has no miles input: miles only apply to some assets (trucks), and time is the unit every asset shares. No `Defaults` or settings field for miles exists. A caller whose life is in miles converts it with their own expected miles per year:

```
years = miles / miles per year
```

and enters the result as a normal `Duration` lifetime. For example, a 600,000-mile engine life at 100,000 miles per year is 6 years. A pack that builds presets from sources published in miles (such as the trucking pack's engine B10 and B50 figures) does the same conversion when it builds the preset. Because the source does not publish the annual-miles figure, the converted lifetime is an estimate (below), whichever form in the table below it started from, and its `estimate` note states the published miles figures and the annual-miles figure the pack assumed, with the source of that figure if it has one. The research note records them too.

### Published figures become lifetimes

Sources publish lifetimes in different forms, and the preset records which form it started from. Reading the two ends of a published range as P10 and P90 is our assumption, not something a source says, so a figure that needs it is an estimate (below). A published delay is a fitted parameter of a stock model, such as EIA's or Berkeley Lab's, and is stored as printed; it is not a warranty or a measured minimum life.

| Form of the published figure | How it becomes a preset lifetime | Label |
| --- | --- | --- |
| **(a) Weibull parameters** (scale, shape and, if printed, delay) | `family: weibull` and `params` exactly as printed, with the `source`; no `fitted_from`. The author compares the mean of the parameters with the average printed beside them and records a mismatch in a YAML comment (EIA's cooking fits do not reproduce their own averages) | sourced |
| **(b) P10, P50 and P90** as printed | Stored as `fitted_from` and fitted with `fit_quantiles`; `params` are the fit. A fit with misfit above 0.05 (about 5% off) is not shipped as a fit: the preset uses a published Weibull for the item if there is one, else the item is left out | sourced |
| **(c) Two published figures that fix a Weibull:** two stated percentiles (for example a median and a maximum the source says is the 95th percentile), or an average and one stated percentile (DOE's dishwasher: average 15.4 years and a maximum of 50 that DOE takes as the 99th percentile) | The two-parameter Weibull (delay 0) through the two figures is solved and stored as `params` with no `fitted_from`. Two percentiles have a closed form: with L = -ln(1-p), shape = ln(L2/L1) / ln(t2/t1) and scale = t1 / L1^(1/shape). An average and a percentile are solved numerically for the shape at which the mean and the percentile both hold. The figures used go in a YAML comment and the research note. A minimum or maximum whose percentile the source does not state is never read as a P-anything of a sourced lifetime (the "No published life figure" row below may use one as an anchor of an estimate) | sourced |
| **(d) A single average** | Estimate. The shape is borrowed from a sourced Weibull of a similar product, named in the note, and the scale is set so the mean equals the average (scale = (average - delay) / Gamma(1 + 1/shape), where the delay is 0 unless the borrowed Weibull has one, and then that delay) | estimate |
| **No published life figure** (only a warranty term, a regulatory minimum or a cleaning interval), **or a published range that other published figures show is far narrower than the real spread** | Estimate, an assumed wide range. The note names the anchor figure and its source, and says which of P10, P50 and P90 each came from: an anchor read as one of them (our reading, since a minimum or a term is not a stated percentile) and the rest chosen by the author as a width, with the reason; all three may be chosen when the anchor is a narrow range. This row takes precedence over the loose-range row below when its condition holds. Stored as `fitted_from` and fitted. Always labelled an estimate; used only when no published Weibull, percentiles or average exist. Why: leaving a large item out understates the reserve more than a wide, labelled assumption does | estimate |
| **A loose range from an opinion chart** | Estimate. The low end is read as P10, the high end as P90 and the midpoint as P50; stored as `fitted_from` and fitted. A narrow range gives a very tight curve, which is a sign the range is not a spread | estimate |

```yaml
- id: rental.dishwasher
  lifetime:
    family: weibull
    params: { shape: 1.8, scale: 15.9y, delay: 1y }   # (a): EIA prints (scale, shape, delay) = (15.9, 1.8, 1)
- id: rental.carpet
  lifetime:
    family: weibull
    params: { shape: 14.0, scale: 9.35y }              # the fit of the three quantiles below
    fitted_from: { p10: 8y, p50: 9y, p90: 10y }
    estimate: "Range of 8 to 10 years read as P10 and P90; P50 taken as the midpoint."
```

**Estimates.** An assumption is an estimate when its YAML has an `estimate` note, which `YamlPresetSource` loads into `PresetOrigin.estimates`; one without a note is sourced. The note says what was assumed and how the spread was chosen, so a reviewer sees it next to the number, and a caller can show an "estimate" badge. The CI source check requires a non-blank note on every estimate and, for every assumption with `fitted_from` (lifetime or cost), that fitting it again gives a curve whose P10, P50 and P90 are within 1% of the stored `params` curve's, with a misfit of at most 0.05. It cannot tell whether a figure ought to have been labelled an estimate, and it does not check the figures used for (c) or the average used for (d) against the YAML; review does that.

**Delay.** The Weibull plugin takes an optional `delay`, so a published fit is stored as printed. Without it the options are worse. On the ten published fits with a delay (at 1 year: EIA's gas and electric storage water heaters, gas tankless, heat pump, dishwasher and chest freezer; at 3 to 9 years: EIA's refrigerator at 5.13 and Berkeley Lab's gas water heater at 3.2, refrigerator at 8.9 and freezer at 6.5), refitting a two-parameter Weibull to the P10, P50 and P90 of the published curve is close for a delay of 1 year (P10, P50 and P90 within 3%, but the first percentile 19% to 33% off) and poor for 3 to 9 years (misfit 0.03 to 0.08, P99 10% to 22% off). Dropping the delay moves the whole curve earlier: for a delay of 1 year P10 is 14% to 21% too early and P50 5% to 8%, and for 3 to 9 years P50 is 27% to 50% too early and P10 54% to 82%. The delay does not make the hazard jump: the published fits that have a delay have shapes of 1.27 to 2.0, above 1, so the hazard starts at 0 and rises. A warranty is a different thing (the item ages from day 0 and the owner pays for failures only after it ends, so the hazard steps up at expiry); it is not modelled (see Warranties below).

### Warranties

**Decision (Umar, 2026-12-26): v1 does not model warranties.** There is no warranty field on `CapexEvent`, `EventDraft` or `Preset`, and no preset records a warranty length. The reserve is the cost of every failure of the unit, whoever would pay for it.

**Why.** The sources behind the rental pack (EIA, DOE, Berkeley Lab; see `docs/research/`) give lifetimes and costs, and no source found so far gives a warranty length for a pack item, so a preset would have nothing to record. Typical warranties (general knowledge, not from those sources) are short and partial: one to two years on most appliances, five on a compressor or a refrigerator's sealed system, pro-rated over 25 to 30 years on shingles, and mostly parts only, with the owner still paying labor. For a short warranty the effect is small. Take EIA's dishwasher scale and shape (15.9 and 1.8) with EIA's published 1-year delay left out, as an illustration: with a 1-year warranty the chance the owner pays for a failure by the end of year 3 is 4.2% against 4.8% with no warranty, because only 0.7% of units fail in year 1. On the curve as EIA prints it, with the delay, no unit fails in year 1 and a 1-year warranty changes nothing. It matters for long warranties, and no pack item has one on record. Without a warranty the reserve is larger, so the omission errs safe.

**A warranty is not the Weibull `delay`.** The delay moves a published curve to the right (risk 0 up to the delay, then building). A warranty keeps the item ageing from day 0 and steps the owner's risk from 0 up to the item's normal risk at that age on the day it ends. On the same scale and shape without EIA's delay, the owner's chance of having paid by year 3 is 4.2% under a 1-year warranty and 2.4% if a 1-year delay is added. The two must not be used for each other.

**Design to build if a source ever gives warranty lengths.** It keeps the renewal steps of "How the calculation works" unchanged and changes only step 1, because replacing the lifetime by "time until the next failure the owner pays for" turns a warranty into an ordinary lifetime:

- Rule: a failure at an age before the term `w` is free; a failure at or after `w` is paid by the owner.
- Time to the next paid failure = free lives shorter than `w` (each starts a new unit) followed by one life of at least `w` (the grid point at `w` belongs to the free part, because a grid point holds the failures of the step that ends there). With the short part `S` and the long part `L` of the lifetime on the time grid, that is `L` convolved with `1 + S + S*S + ...`, which is an FFT geometric series, like step 2.
- Free replacement: it carries a fresh warranty (the other choice, the remainder of the original, differs by 0.9 points of probability at year 10 in the worked example below, and by more for shorter-lived items, and needs the renewal density inside the term).
- Where it is recorded: an optional `warranty: Duration` on `EventDraft`, `CapexEvent` and `Preset`, so a caller can enter their own. It is a plain `Duration`, not a distribution, because a warranty is a contract term and not an uncertain quantity. A paid replacement is a new purchase and carries a new warranty (`renewal: like_new`).
- `current_age`: an item already past its term has only the long branch, so its first paid failure is the remaining life. An item inside the term has a first cycle conditioned on its age.
- Not covered: pro-rated or parts-only cover. A cost that depends on the age at failure breaks the shortcut of one count distribution times one cost distribution in step 3, and no source gives the data.
- Worked example, a 5-year term on a shape 2, scale 15 lifetime: the owner's chance of having paid by year 10 is 0% before year 5 and 26.2% at year 10 (25.4% if free replacements are ignored, 27.1% with the remainder rule).

Do not build this until a source gives warranty lengths for an item that has a preset. When it does, open a ticket that quotes this section.

## Decisions

| Topic | Decision |
| --- | --- |
| Principle | Distributions are first-class. Every assumption is a distribution; a Dirac delta where there is no data yet |
| Calculation | Deterministic FFT renewal with convolution, in the domain. Monte Carlo is the test oracle and the route to assets that affect each other |
| Dependence | Per-asset assumptions are independent. Shared ones (inflation's economy and category layers) are integrated as scenarios outside |
| Inflation | Three layers: economy-wide (default Dirac 2%), category offsets, asset-specific via the cost distribution. One uncertain rate in v1; persistence over time later |
| Distribution plugins | Every family is a plugin, Dirac included; the domain names none. Weibull and lognormal ship to prove the seam. Each plugin splits into a pure model and a vectorised kernel |
| Defaults | Callers send drafts; `Defaults` (an application type, built in registrations) fills empty assumptions in `ForecastService`. No assumption has a default in the domain |
| Plugin wiring | Only `registrations` imports plugins. Registries (families, kernels) are built fresh there; `PACKS` is an immutable module-level list. The factory injects them, as in tax-engine. No global registries |
| Cost | A distribution; presets use Dirac until there is data for a range |
| Published lifetimes | Weibull parameters as printed; P10/P50/P90 fitted (misfit at most 0.05); two stated percentiles solved exactly; an average, an opinion range or an assumed wide range (no published life) is an estimate. A range's ends are never silently read as P10 and P90 (see Preset packs) |
| Lifetimes are time only | The engine has no miles input. A caller converts a mileage-based life with their own miles per year (years = miles / miles per year). A pack that converts source miles states the annual-miles assumption it used (see Preset packs) |
| Weibull delay | Optional `delay` on the Weibull plugin, default 0, so published fits are stored as printed. The fitter stays two-parameter and returns delay 0. A delay is not a warranty |
| Warranties | Not modelled in v1: no field, no preset warranty. A warranty is not the Weibull delay. The design to build when a source gives lengths is recorded under Warranties |
| Estimates | `PresetOrigin.estimates` maps an assumption to a required note; a blank note raises `ValueError` at construction, and the CI source check also covers the YAML |
| Output | Full per-period and cumulative distributions as quantile tables; the engine rolls up to the reporting period; risk levels are queries |
| Explanation | No text trace. Drivers are structured data on the result; fit misfit is on the `Fit` a fitter returns |
| Accuracy knobs | Public, with safe defaults |
| Architecture | Hexagonal, mirroring tax-engine: domain, application with ports, adapters, plugin packages, registrations, composition root |
| NumPy and SciPy | Numerics is part of the domain. NumPy only there and in plugin kernels; the model never imports numerics; SciPy only in kernels and optional in v1. Enforced by import-linter |
