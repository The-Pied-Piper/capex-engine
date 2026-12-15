# capex-engine architecture

capex-engine computes how much cash to hold for capital expenditure over time. Each asset or event has a lifetime distribution and a replacement cost. The engine returns the full distribution of spend per period and cumulatively, so callers can read any risk level (P90, P95, ...) without recomputing.

This document records the design decisions the code must follow. Change it in the same pull request as the code that changes the design. The import-linter contracts below are the enforced copy of the dependency rules.

Service and frontend design live in their own repositories.

## Components

The engine is hexagonal and mirrors tax-engine's layout. Layers are enforced by import-linter: `factory → registrations → adapters → application → domain`.

```mermaid
flowchart LR
  caller([Caller, e.g. capex-service adapter])
  subgraph engine[capex_engine]
    factory["factory.build_forecaster()<br/>composition root"]
    subgraph adapters
      trace["inbound: trace_english"]
      yaml["outbound: YamlPresetSource"]
    end
    subgraph application
      svc[ForecastService]
      port[[PresetSource port]]
    end
    subgraph domain
      model["model<br/>pure Python, Decimal"]
      numerics["numerics<br/>NumPy"]
    end
    subgraph plugins
      dists["distributions/"]
      packs["packs/"]
    end
  end
  caller --> factory
  factory --> svc
  svc --> port
  yaml -. implements .-> port
  yaml --> packs
  svc --> model
  svc --> numerics
  numerics --> model
  trace --> model
  dists --> model
```

- **Application:** `ForecastService` is the use case callers hold. It groups identical items, runs renewal once per group, loops over shared-assumption scenarios, combines the results and attaches the trace. `PresetSource` is its outbound port, like tax-engine's `JurisdictionSource`.
- **Domain:** the model (the `Distribution` protocol, portfolio, settings, forecast) and the numerical core (discretiser, FFT renewal, dollar mapping, convolution). Both are pure calculation with no I/O.
- **Adapters:** `YamlPresetSource` reads the packs; `trace_english` renders the trace to text.
- **Plugin packages:** `distributions/` (Dirac, Weibull, lognormal) and `packs/`, the equivalent of tax-engine's `jurisdictions/`. They may import only the domain.
- **Composition root:** `build_forecaster()` wires the adapters and registered plugins into `ForecastService`, like `build_tax_computation()`.

## Package layout and dependency rules

Floats and arrays live in only two places: `domain.numerics` and the plugin kernels. Everything else is plain Python and exact `Decimal`.

```text
capex_engine/
  domain/            pure calculation, no I/O
    model/           events, Distribution protocol, forecast types (pure Python, Decimal)
    numerics/        discretiser, FFT renewal, dollar mapping, convolution (NumPy)
  application/
    services/        ForecastService
    ports/           PresetSource
  adapters/
    inbound/         trace_english
    outbound/        YamlPresetSource
  distributions/     plugins: dirac/, weibull/, lognormal/
    weibull/
      model.py       parameters + fitter, pure Python
      kernel.py      vectorised CDF for discretising (NumPy, SciPy allowed)
  packs/             preset packs (YAML), e.g. general/, trucking/
  registrations.py   lists the plugins
  factory.py         build_forecaster(), the composition root
```

| Contract | Rule |
| --- | --- |
| Layers point inward | `factory → registrations → adapters → application → domain`, as in tax-engine |
| NumPy is contained | `numpy` may be imported only from `capex_engine.domain.numerics` and `capex_engine.distributions.*.kernel` |
| Model stays plain | `domain.model` never imports `domain.numerics`; numerics depends on the model, not the other way round |
| SciPy is contained | `scipy` may be imported only from `capex_engine.distributions.*.kernel` |
| Plugins stay plugins | `distributions` and `packs` never import application, adapters, registrations or factory |
| Core never imports a plugin | `domain`, `application` and `adapters` never import a specific distribution or pack |
| Arrays don't escape | `domain.numerics` takes and returns small wrapper types (`Grid`, `Pmf`); results leave as `Money` quantile tables |

Dependencies: PyYAML and NumPy are required. SciPy is optional for v1; Weibull, lognormal and Dirac can be written with NumPy alone, so SciPy is added only when a plugin needs it.

The one deliberate break from tax-engine is floats (NumPy) inside the numerical core, because FFT convolutions need vectorised floats. `Money` stays a `Decimal` at the edges and is rounded to cents only on output.

## Domain model

Every assumption is a distribution. Where there is no data yet, it is a Dirac delta (a single certain value). A `Portfolio` of `CapexEvent`s goes in with `ForecastSettings`; a `ReserveForecast` of full distributions comes out. Everything is an immutable dataclass, as in tax-engine.

**Distributions are plugins.** One interface, typed by what it is over (durations, money, rates). Two lifetime families ship on day one, Weibull and lognormal, to prove the plugin seam.

```python
# domain.model: pure Python, no arrays
class Distribution[T](Protocol):
    family: str                       # "dirac", "weibull", "lognormal", ...
    def cdf(self, x: T) -> float: ...  # scalar, for traces and previews

# plugins (distributions/<family>/model.py)
Dirac[T](value: T)
Weibull(shape: float, scale: Duration)
Lognormal(median: Duration, sigma: float)

# each family may bring fitters, e.g. from plain-language quantiles
Weibull.fit_quantiles(p10: Duration, p50: Duration, p90: Duration) -> Fit[Weibull]
# Fit carries the distribution plus its misfit, shown in the trace

# kernels (distributions/<family>/kernel.py) register a vectorised CDF with domain.numerics;
# the discretiser looks up a family's kernel, so the model never sees an array
```

**Shared vs per-asset assumptions.** Each assumption declares its scope. Per-asset ones are combined by convolution; shared ones are integrated over as weighted scenarios on the outside, because every asset sees the same value.

```python
InflationModel(
    economy: Distribution[Rate] = Dirac(Rate("0.02")),     # layer 1, shared by all
    categories: Mapping[CategoryId, CategoryInflation] = {}, # layer 2, shared within a category
)
CategoryInflation(offset: Distribution[Rate] = Dirac(Rate(0)))  # rides on top of layer 1

CapexEvent(
    id: str, name: str,
    lifetime: Distribution[Duration],      # per-asset
    cost: Distribution[Money],             # per-asset; layer 3 of inflation lives here
    current_age: Distribution[Duration] = Dirac(Duration(0)),
    quantity: int = 1,                     # identical units share one computation
    category: CategoryId | None = None,    # picks the layer-2 inflation, else economy only
    renewal: Renewal = Renewal.LIKE_NEW,
    preset_id: str | None = None,
)

Portfolio(events: tuple[CapexEvent, ...], inflation: InflationModel)
```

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

**Output: distributions, not bands.** Risk levels are queries on the result.

```python
ReserveForecast(
    per_period: tuple[PeriodDistribution, ...],   # spend within each period
    cumulative: tuple[PeriodDistribution, ...],   # spend from start to end of each period
    trace: tuple[TraceLine, ...],
)
PeriodDistribution(
    start: date, end: date,
    def quantile(self, p: float) -> Money: ...
    def cdf(self, x: Money) -> float: ...
    expected: Money,
    drivers: Mapping[str, Money],                 # each event's expected share
)
```

## How the calculation works

The engine computes the distributions deterministically, by weighing probabilities with FFT convolutions. Nothing is sampled. Monte Carlo is kept as the test oracle, and as the route to assets that affect each other, should that ever be modelled.

1. **Lifetimes onto a grid.** Each lifetime distribution is discretised on the time grid (daily by default). The first lifetime is conditioned on the asset's current age; later ones start new.
2. **Replacement counts per asset (renewal).** The time of the n-th replacement is a sum of lifetimes, so its distribution is a convolution, done with FFT. P(at least n replacements by t) is the CDF of that sum. This needs no age state. Identical units share one computation.
3. **Counts into dollars per asset.** Combine the count distribution with the cost distribution (Dirac by default) for each reporting period, per period and cumulatively.
4. **Shared assumptions on the outside.** Shared assumptions (inflation's economy and category layers) are integrated at a handful of weighted quadrature points. Within each point, assets are independent.
5. **Assets combined by convolution.** At each point, convolve the per-asset dollar distributions on the money grid, then blend the points by their weights. The result is the full per-period and cumulative spend distribution.
6. **Explanation.** Trace lines name each event's fit, its replacement odds per period and its expected share, in the tax-engine style.

**Measured in prototyping** (throwaway scripts): step 2 for 100 assets over 30 years took about 0.2 s, and matched a 2-million-path Monte Carlo within sampling noise at daily steps. Monthly steps were off by up to about 1 percentage point. Steps 3 to 5 are not benchmarked yet.

**Tests:** at a fine time step the engine must match a large Monte Carlo run on the same model, within tolerance. Distribution fits get round-trip tests, and known closed forms (an exponential lifetime gives a Poisson process) give exact checks.

## Preset packs

Presets are YAML data files grouped into packs, loaded through a registry the same way tax-engine loads jurisdictions. Adding a pack never touches the core.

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
      dirac: { value: 25000 USD, as_of: 2026 }   # until there is data for a range
    renewal: like_new
    source: { title: "<cited source>", url: "<url>", retrieved: 2026-11-20 }
```

- A caller picks a preset and gets a `CapexEvent` with those defaults and `preset_id` set. Any field can be overridden.
- Every number needs a `source`. CI fails if one is missing, like the tax-engine rule that datasets are copied as printed.

## Decisions

| Topic | Decision |
| --- | --- |
| Principle | Distributions are first-class. Every assumption is a distribution; a Dirac delta where there is no data yet |
| Calculation | Deterministic FFT renewal with convolution. Monte Carlo is the test oracle and the route to assets that affect each other |
| Dependence | Per-asset assumptions are independent. Shared ones (inflation's economy and category layers) are integrated as scenarios outside |
| Inflation | Three layers: economy-wide (default Dirac 2%), category offsets, asset-specific via the cost distribution. One uncertain rate in v1; persistence over time later |
| Distribution plugins | Pluggable from day one; Weibull and lognormal both ship, to prove the seam. Each plugin splits into a pure model and a vectorised kernel |
| Cost | A distribution, Dirac by default |
| Output | Full per-period and cumulative distributions; the engine does the yearly roll-up; risk levels are queries |
| Accuracy knobs | Public, with safe defaults |
| Architecture | Hexagonal, mirroring tax-engine: domain, application with ports, adapters, plugin packages, composition root |
| NumPy and SciPy | Numerics is part of the domain. NumPy only there and in plugin kernels; the model never imports numerics; SciPy only in kernels and optional in v1. Enforced by import-linter |

**Still open:** which industry pack ships first.
