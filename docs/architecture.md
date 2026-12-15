# capex-engine architecture

capex-engine computes how much cash to hold for capital expenditure over time. Each asset or event has a lifetime distribution and a replacement cost. The engine returns the full distribution of spend per period and cumulatively, so callers can read any risk level (P90, P95, ...) without recomputing.

This document records the design decisions the code must follow. Change it in the same pull request as the code that changes the design. The import-linter contracts in `pyproject.toml` are the enforced copy of the dependency rules below.

Service and frontend design live in their own repositories.

## Components

The engine is hexagonal and mirrors tax-engine's layout. Layers are enforced by import-linter: `factory → registrations → adapters → application → domain`. Plugin packages sit outside the layers and are governed by their own contracts, as `jurisdictions/` are in tax-engine.

```mermaid
flowchart LR
  caller([Caller, e.g. the capex-service adapter])
  subgraph engine[capex_engine]
    factory["factory<br/>composition root"]
    registrations["registrations<br/>lists plugins, builds registries and defaults"]
    subgraph adapters
      yaml["outbound: YamlPresetSource"]
    end
    subgraph application
      fsvc[ForecastService]
      psvc[PresetCatalog]
      port[[PresetSource port]]
    end
    subgraph domain
      model["model<br/>pure Python, Decimal"]
      numerics["numerics<br/>forecast pipeline, NumPy"]
    end
    subgraph plugins
      dists["distributions/<br/>dirac, weibull, lognormal"]
      packs["packs/<br/>general, trucking"]
    end
  end
  caller --> factory
  caller --> fsvc
  caller --> psvc
  factory --> registrations
  factory --> yaml
  factory --> fsvc
  factory --> psvc
  registrations --> dists
  registrations --> packs
  fsvc --> numerics
  fsvc --> model
  psvc --> port
  yaml -. implements .-> port
  yaml --> model
  numerics --> model
  dists --> model
  dists --> numerics
```

- **Application** holds two use cases. Both are concrete classes that callers hold directly, as tax-engine's `TaxComputationService` is; there is no separate inbound port.
  - `ForecastService.forecast(portfolio, settings) -> ReserveForecast` fills any assumption the caller left out from the injected `Defaults`, then calls the domain pipeline. It holds no ports.
  - `PresetCatalog.packs() -> tuple[PackInfo, ...]`, `PresetCatalog.presets(pack) -> tuple[Preset, ...]` and `PresetCatalog.event_from(preset_id, overrides) -> CapexEvent` turn presets into events. It holds the `PresetSource` port.
  - `PresetSource` is the outbound port, owned by application, like tax-engine's `JurisdictionSource`: `packs() -> tuple[PackInfo, ...]` and `presets(pack: str) -> tuple[Preset, ...]`.
- **Domain** is pure calculation with no I/O.
  - `domain.model`: the `Distribution` and `DistributionFamily` protocols, events, portfolio, settings and the forecast types. Pure Python and `Decimal`.
  - `domain.numerics`: the forecast pipeline, `forecast(portfolio, settings, kernels) -> ReserveForecast`, and its parts: discretiser, FFT renewal, dollar mapping, convolution, quadrature over shared assumptions. It also defines the `Kernel` protocol and `KernelRegistry`.
- **Adapters:** `YamlPresetSource` reads the pack folders it is given and builds distributions through the injected `FamilyRegistry`. It never imports a plugin.
- **Plugin packages:** `distributions/` (Dirac, Weibull, lognormal) and `packs/`, the equivalent of tax-engine's `jurisdictions/`. Each distribution plugin has a pure `model.py` and a vectorised `kernel.py`. Each pack is a Python package whose YAML ships as package data.
- **Registrations** is the one place that imports plugins. It lists them and builds fresh values on every call, as tax-engine's `registrations.units()` does: nothing is shared between calls.
  - `families() -> FamilyRegistry` maps a family name to its `DistributionFamily`, used to build distributions from YAML or wire data.
  - `kernels() -> KernelRegistry` maps a family name to its vectorised CDF.
  - `PACKS.roots()` gives the pack folders.
  - `defaults() -> Defaults` gives the default assumptions (see the domain model).
- **Composition root:** `build_forecaster()` and `build_preset_catalog()` wire registrations and adapters into the two services, like `build_tax_computation()`.

There is no trace or text renderer. The explanations a user needs are structured data on the result: each event's share of spend (`drivers`) and each fitted distribution's misfit (`Fit`).

## Package layout

```text
capex_engine/
  domain/                  pure calculation, no I/O
    model/                 Distribution + DistributionFamily protocols, events, settings,
                           forecast types (pure Python, Decimal)
    numerics/              forecast pipeline: discretiser, FFT renewal, dollar mapping,
                           convolution, quadrature; Kernel + KernelRegistry (NumPy)
  application/
    services/              ForecastService, PresetCatalog
    ports/                 PresetSource
  adapters/
    outbound/              YamlPresetSource
  distributions/           plugins
    dirac/
    weibull/
      model.py             parameters + fitter, pure Python
      kernel.py            vectorised CDF (NumPy, SciPy allowed)
    lognormal/
  packs/                   plugins: each a package with YAML as package data
    general/
    trucking/
  registrations.py         lists the plugins; builds registries and Defaults
  factory.py               build_forecaster(), build_preset_catalog()
```

## Dependency rules

| Contract | import-linter type | Rule |
| --- | --- | --- |
| Layers point inward | `layers` | `factory → registrations → adapters → application → domain`, as in tax-engine |
| Model stays plain | `layers` (inside domain) | `domain.numerics` above `domain.model`: numerics may use the model, never the reverse |
| Plugins stay plugins | `forbidden` | `distributions` and `packs` never import `application`, `adapters`, `registrations` or `factory`. They may import the domain only |
| Core never imports a plugin | `forbidden` | `domain`, `application` and `adapters` never import `distributions` or `packs` |
| NumPy is contained | `forbidden` | Forbidden: `numpy`, with `include_external_packages = true` and `allow_indirect_imports = true` (so `application → domain.numerics → numpy` is allowed). Source: every package except `domain.numerics`, plus `distributions` with `ignore_imports = ["capex_engine.distributions.*.kernel -> numpy"]`, which confines it to kernels |
| SciPy is contained | `forbidden` | Source: `capex_engine`. Forbidden: `scipy`. Same settings, with `ignore_imports = ["capex_engine.distributions.*.kernel -> scipy"]` |

"Arrays don't escape" is not an import rule, so a test enforces it instead: `domain.numerics` works on its own `Grid` and `Pmf` wrappers internally, everything it returns is plain Python, and a test asserts that no field of a `ReserveForecast` holds a NumPy object.

Dependencies: PyYAML and NumPy are required. SciPy is optional for v1; Weibull, lognormal and Dirac can be written with NumPy alone, so SciPy is added only when a plugin needs it.

**Floats.** Arrays live only in `domain.numerics` and the plugin kernels. Scalar probabilities and shape parameters are floats throughout (`Distribution.cdf`, `Weibull.shape`, `quantile(p)`). Money and rates are `Decimal`, and money is rounded to cents only on output. This is the deliberate break from tax-engine, whose domain has no floats: FFT convolutions need vectorised floats.

## Domain model

Every assumption is a distribution. Where there is no data yet, it is a Dirac delta (a single certain value). All distribution families, Dirac included, are plugins. The domain names no family.

```python
# domain.model: pure Python, no arrays
class Distribution[T](Protocol):
    family: str                        # "dirac", "weibull", "lognormal", ...
    def cdf(self, x: T) -> float: ...   # scalar, for previews and fits

class DistributionFamily(Protocol):
    name: str
    def from_params(self, params: Mapping[str, object]) -> Distribution: ...
    # used by YamlPresetSource and by callers parsing wire data

# domain.numerics
class Kernel(Protocol):
    def discretise(self, dist: Distribution, grid: Grid) -> Pmf: ...  # vectorised CDF
KernelRegistry   # family name -> Kernel, built in registrations, injected by the factory

# plugins (distributions/<family>/model.py)
Dirac[T](value: T)
Weibull(shape: float, scale: Duration)
Lognormal(median: Duration, sigma: float)

# each family may bring fitters, e.g. from plain-language quantiles
Weibull.fit_quantiles(p10: Duration, p50: Duration, p90: Duration) -> Fit[Weibull]
# Fit carries the distribution plus its misfit, for the editor to show
```

**Shared vs per-asset assumptions.** Each assumption declares its scope. Per-asset ones are combined by convolution; shared ones are integrated over as weighted scenarios on the outside, because every asset sees the same value. Domain fields have no defaults: every assumption is required, and typed only as a `Distribution`.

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
    origin: PresetOrigin | None,           # preset id, fitted_from, source; None if custom
)

Portfolio(events: tuple[CapexEvent, ...], inflation: InflationModel)
```

**Defaults are configuration, not domain.** `registrations.defaults()` builds a `Defaults` value: economy inflation `Dirac(2%)`, category offset `Dirac(0)`, current age `Dirac(0)`, quantity 1, renewal like-new. The factory injects it, and `ForecastService` fills in anything the caller omitted before calling the domain. Changing a default, or using another family as one, is a one-line change in registrations.

**Settings** hold scope, output, economics and accuracy. Accuracy knobs are public, with safe defaults. Nothing here is an assumption, so nothing here is a distribution.

```python
ForecastSettings(
    start: date, horizon: Duration,                 # scope
    report_period: Period = Period.YEAR,            # output: MONTH | QUARTER | YEAR
    views: frozenset[View] = {PER_PERIOD, CUMULATIVE},
    currency: Currency,                             # economics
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

## How the calculation works

All six steps live in the domain, in `domain.numerics.forecast()`. `ForecastService` only fills defaults and calls it. The engine computes the distributions deterministically, by weighing probabilities with FFT convolutions. Nothing is sampled. Monte Carlo is kept as the test oracle, and as the route to assets that affect each other, should that ever be modelled.

1. **Lifetimes onto a grid.** Each lifetime distribution is discretised on the time grid (daily by default) using its family's kernel from the `KernelRegistry`. The first lifetime is conditioned on the asset's current age; later ones start new.
2. **Replacement counts per asset (renewal).** The time of the n-th replacement is a sum of lifetimes, so its distribution is a convolution, done with FFT. P(at least n replacements by t) is the CDF of that sum. This needs no age state. Identical units share one computation.
3. **Counts into dollars per asset.** Combine the count distribution with the cost distribution for each reporting period, per period and cumulatively.
4. **Shared assumptions on the outside.** Shared assumptions (inflation's economy and category layers) are integrated at a handful of weighted quadrature points. Within each point, assets are independent.
5. **Assets combined by convolution.** At each point, convolve the per-asset dollar distributions on the money grid, then blend the points by their weights.
6. **Drivers.** Each event's expected share per period is attached to the result.

**Measured in prototyping** (throwaway scripts): step 2 for 100 assets over 30 years took about 0.2 s, and matched a 2-million-path Monte Carlo within sampling noise at daily steps. Monthly steps were off by up to about 1 percentage point. Steps 3 to 5 are not benchmarked yet.

**Tests:** the pipeline is tested directly in the domain, without the application layer. At a fine time step it must match a large Monte Carlo run on the same model, within tolerance. Distribution fits get round-trip tests, and known closed forms (an exponential lifetime gives a Poisson process) give exact checks.

## Preset packs

Presets are YAML data files grouped into packs. Each pack is a Python package listed in `registrations.py`; the factory passes the pack folders (`PACKS.roots()`) to `YamlPresetSource`, which reads whatever it is given. Adding a pack means creating its folder and adding one line to registrations; the adapter and the core never change. This is how tax-engine loads jurisdictions.

```yaml
# capex_engine/packs/trucking/presets.yaml
pack: trucking
version: 2026.1
presets:
  - id: trucking.engine-overhaul
    name: Diesel engine overhaul (Class 8)
    category: heavy-trucks              # picks the category inflation layer
    lifetime:
      weibull: { shape: 3.87, scale: 7.0y }
      fitted_from: { p10: 4y, p50: 6y, p90: 9y }
    cost:
      dirac: { value: 25000 USD }       # until there is data for a range
    cost_as_of: 2026-01-01
    renewal: like_new
    source: { title: "<cited source>", url: "<url>", retrieved: 2026-11-20 }
```

- The adapter parses unit strings (`7.0y`, `25000 USD`) and looks up each family (`weibull`, `dirac`) in the injected `FamilyRegistry`, so no YAML reaches the domain.
- `PresetCatalog.event_from()` gives a `CapexEvent` with those values and `origin` set. Any field can be overridden.
- Every number needs a `source`. CI fails if one is missing, like the tax-engine rule that datasets are copied as printed.

## Decisions

| Topic | Decision |
| --- | --- |
| Principle | Distributions are first-class. Every assumption is a distribution; a Dirac delta where there is no data yet |
| Calculation | Deterministic FFT renewal with convolution, in the domain. Monte Carlo is the test oracle and the route to assets that affect each other |
| Dependence | Per-asset assumptions are independent. Shared ones (inflation's economy and category layers) are integrated as scenarios outside |
| Inflation | Three layers: economy-wide (default Dirac 2%), category offsets, asset-specific via the cost distribution. One uncertain rate in v1; persistence over time later |
| Distribution plugins | Every family is a plugin, Dirac included; the domain names none. Weibull and lognormal ship to prove the seam. Each plugin splits into a pure model and a vectorised kernel |
| Defaults | Configuration built in registrations and applied by `ForecastService`; the domain model has no defaults |
| Plugin wiring | Only `registrations` imports plugins. Registries (families, kernels) and pack folders are built fresh there and injected by the factory, as in tax-engine. No global registries |
| Cost | A distribution, Dirac by default |
| Output | Full per-period and cumulative distributions as quantile tables; the engine does the yearly roll-up; risk levels are queries |
| Explanation | No text trace. Drivers and fit misfit are structured data on the result |
| Accuracy knobs | Public, with safe defaults |
| Architecture | Hexagonal, mirroring tax-engine: domain, application with ports, adapters, plugin packages, registrations, composition root |
| NumPy and SciPy | Numerics is part of the domain. NumPy only there and in plugin kernels; the model never imports numerics; SciPy only in kernels and optional in v1. Enforced by import-linter |

**Still open:** which industry pack ships first.
