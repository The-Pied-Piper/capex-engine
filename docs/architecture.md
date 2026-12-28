# capex-engine architecture

capex-engine computes how much cash to hold for capital expenditure over time. Each asset or event has a lifetime distribution and a replacement cost. The engine returns the full distribution of spend per period and cumulatively, so callers can read any risk level (P90, P95, ...) without recomputing.

This document records the design decisions the code must follow. Change it in the same pull request as the code that changes the design. The import-linter contracts in `pyproject.toml` are the enforced copy of the dependency rules below.

The engine assumes nothing about who calls it: a web service, a CLI or a notebook all use the same entry points. The design of any such caller lives in its own repository.

## A new design is being built

This document describes the engine as it is on `main`: one hexagon plus, since ticket #104, the compute hexagon (`capex_engine.compute`) and, since ticket #105, the packets and the compute inbound adapter that run it from JSON; the forecast side is not yet a hexagon of its own. Milestone 8, "Two hexagons and parallel compute", is building a different design: a forecast hexagon and a compute hexagon that never import each other, with a shared base under both and adapters that pass work between them as JSON packets. The design and its import rules are in [parallel-design.md](parallel-design.md). A later ticket rewrites this document to match once the code is built.

## Components

The engine is hexagonal and mirrors the layout of [tax-engine](https://github.com/The-Pied-Piper/tax-engine) (`src/tax_engine`); later mentions of tax-engine refer to that repo. Layers are enforced by import-linter: `factory → registrations → adapters → application → domain`. Plugin packages sit outside the layers and are governed by their own contracts, as `jurisdictions/` are in tax-engine.

```mermaid
flowchart LR
  caller([Caller, e.g. the capex-service adapter])
  subgraph engine[capex_engine]
    base["base: shared base<br/>values, Distribution, families, lookup"]
    factory["factory<br/>composition root"]
    registrations["registrations<br/>lists plugins, builds registries and defaults"]
    subgraph adapters
      yaml["outbound: YamlPresetSource"]
      packsidx["outbound: PresetPacks"]
      runner["outbound: StageForecastRunner<br/>(temporary until #106)"]
    end
    subgraph application
      fsvc["ForecastService(runner, defaults)"]
      rport[[ForecastRunner port]]
      psvc[PresetCatalog]
      port[[PresetSource port]]
      inputs["drafts + Defaults"]
    end
    subgraph domain
      model["model<br/>pure Python, Decimal"]
    end
    subgraph compute["compute hexagon (milestone 8)"]
      numerics["compute.domain<br/>stages, requests, results, NumPy"]
      cport[["driver port: StageComputing<br/>driven port: StageResultStore"]]
      csvc[ComputeService]
    end
    folder["adapters.compute: FolderStageStore, MemoryStageStore"]
    worker["adapters.compute: packet_mapping, driver.packet_worker"]
    pkts["packets: dto, wire (JSON)"]
    croots["composition: compute_registrations, compute_factory, worker_main"]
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
  fsvc --> inputs
  psvc --> port
  psvc --> inputs
  psvc --> model
  inputs --> model
  yaml -. implements .-> port
  yaml --> model
  fsvc --> rport
  runner -. implements .-> rport
  runner --> model
  runner -. "temporary: calls the driver port" .-> cport
  factory --> runner
  factory --> croots
  factory --> folder
  runner --> numerics
  croots --> numerics
  numerics --> base
  csvc --> cport
  csvc --> numerics
  folder -. implements .-> cport
  croots --> csvc
  croots --> dists
  dists --> model
  dists --> numerics
  dists --> base
  model --> base
  yaml --> base
```

- **Application** holds two use cases. Both are concrete classes that callers hold directly, as tax-engine's `TaxComputationService` is; there is no separate inbound port.
  - `ForecastService(runner: ForecastRunner, defaults: Defaults)`. Its `forecast(draft: PortfolioDraft, settings: ForecastSettings) -> ReserveForecast` resolves the draft into a domain `Portfolio`, filling every assumption the caller left empty from `Defaults`, then has its `ForecastRunner` port calculate (the temporary `StageForecastRunner` adapter, see the compute hexagon below). It holds that one port.
  - `PresetCatalog(source: PresetSource)`. `packs() -> tuple[PackInfo, ...]`, `presets(pack) -> tuple[Preset, ...]` and `event_from(preset_id) -> EventDraft` turn presets into drafts the caller can edit. Fields a preset doesn't cover (such as `current_age` and `quantity`) stay empty for `ForecastService` to fill. `event_from` looks the id up across all packs and raises `UnknownPresetError` (a `LookupError`) when none has it. The draft's `id` is the preset id.
  - `PresetSource` is the outbound port, owned by application, like tax-engine's `JurisdictionSource`: `packs() -> tuple[PackInfo, ...]` and `presets(pack: str) -> tuple[Preset, ...]`.
  - **Input types** live in application: `EventDraft`, `InflationDraft` and `PortfolioDraft` mirror the domain types. `id`, `name`, `lifetime`, `cost` and `cost_as_of` are required; `current_age`, `quantity`, `renewal` and the inflation assumptions are optional, each with a fallback in `Defaults`. The domain never sees a draft or a default.
- **Domain** is pure calculation with no I/O.
  - `domain.model`: the `DistributionFamily` protocol, `FamilyRegistry` (the registry of the forecast halves, for fitting), `Fit`, `Quantiles`, events, `InflationModel`, `CategoryInflation`, portfolio, settings (`ForecastSettings`, `Period`, `View`, `Step`), presets (`Preset`, `PackInfo`, `PresetOrigin`, `Source`, `FittedFrom`), the forecast types and `Renewal`. It re-exports the value types, `Distribution` and `Param` from the shared base so callers keep their imports. Pure Python and `Decimal`.
  - `capex_engine.base`, the **shared base**, sits under the domain and imports nothing of the engine (see "The shared base" below).
- **Compute hexagon** (`capex_engine.compute`, milestone 8, ticket #104; the design is [parallel-design.md](parallel-design.md)). The numerics moved out of the domain into their own hexagon, which imports nothing of the forecast side: it takes its own requests (`compute.domain.requests`) and returns its own results (`compute.domain.results`), frozen values of text, numbers, dates, tuples, shared-base values and distributions (through the shared base's interface), with no grid and no array.
  - `compute.domain`: the three stages as entry functions in `pipeline.py` (`size_grids`, `price_assets`, `total_report_date`), and their parts: discretiser, FFT renewal, dollar mapping, convolution, quadrature over shared assumptions (`inflation_scenarios` takes the economy's distribution and the category offsets, no model type), and the pricing of cumulative spend by replacement date. It also defines `Grid`, `Pmf`, the `Kernel` protocol and `KernelRegistry`, which plugin kernels import, the time grid and reporting periods (`periods.py`), what stage 1 keeps (`stage_output.py`, which writes and reads its own bytes) and the key of a stage 1 result (`keys.py`, a `hashlib` hash of the request's content, the same in every process).
  - `compute.application`: the **driver port for computing stages** (`ports/driver/stage_computing.py`: `size_grids`, `price_assets`, `total_report_date` and `discard_run`, each taking a request and returning a result; a calculation that fails comes back as an `error` in the result, not as an exception), the **driven port for keeping stage results** (`ports/driven/stage_results.py`: `save`, `load` and `remove_run` for bytes with their shape under a run id and a key; it names no domain or shared-base type) and the **compute service** (`services/compute_service.py`), which has the domain run the stage and keeps or loads stage 1 results through the store.
  - `adapters.compute.driven.folder_stage_store`: `FolderStageStore(root)` implements the store port on a folder, one file for each result under `<root>/<run id>/<key>`.
  - **Packets and the compute inbound side** (ticket #105). `capex_engine.packets` is the compute side's published contract. It sits outside both hexagons and imports nothing of the engine. `packets.dto` holds plain frozen dataclasses: one packet and one packet result for each stage (`Stage0Packet`, `Stage0PacketResult`, and so on), the discard message (`DiscardPacket`), the failed packet result (`FailedPacketResult`) and the refusal reply (`Refusal`). `packets.wire` writes and reads them as JSON, `{"version": 1, "type": "stage1", "body": {...}}`, and holds `PACKET_VERSION` with `BASE_FINGERPRINT` beside it (a test compares the fingerprint with the shared base's family names, parameter names and kinds). The form of every value is fixed: a duration is its days and money is its amount in the currency's smallest unit with the currency code, both as decimal text that keeps every digit (the base's `to_plain` writes them without rounding, and a value no float can hold is rejected) (so the stage 1 key, which hashes the digits, is the same on both sides); rates and probabilities are JSON numbers; dates are ISO text; a distribution is its family name and its named parameters, each with its kind. `wire` refuses (`PacketRefused`) whatever it can check from the text alone: text that is not JSON, a missing or extra field, a value of the wrong JSON type, an unknown packet type. Whatever needs the shared base or a compute request type is a failed packet result instead: an unknown family or parameter name, a wrong kind, a value its own type rejects.
  - `adapters.compute.packet_mapping` is library code for the compute inbound adapters: `to_request(packet)` gives one compute request, or a `FailedPacketResult` carrying the error if a value is rejected as it is built (distributions are built through the shared base's lookup), and `to_packet_result(result)` gives one packet result. It decides nothing else and does not import `packets.wire`. `adapters.compute.driver.packet_worker.PacketWorker(stages).handle(text)` is the driver adapter: it reads the version first and answers a refusal for a version or body it cannot read; otherwise it maps the packet, writes a failed packet result without calling the port if the mapping returned one, and else calls the `StageComputing` driver port and writes the mapped result. It imports no shared-base module. The compute hexagon knows nothing of packets or versions.
  - `composition.worker_main` is the composition root of a worker process: `python -m capex_engine.composition.worker_main <folder>` builds the compute service with `compute_factory`, gives it `FolderStageStore(folder)`, puts the packet worker in front, has the packet worker answer the one packet on standard input with one result on standard output (`PacketWorker.run`; bytes that are not UTF-8 are refused too), and exits. The dispatcher that spawns such workers is a later ticket.
  - The shared base's values give and take a plain form (`Duration.to_plain` / `from_plain`, `Money.to_plain` / `from_plain`, `Rate.to_plain` / `from_plain`), which the mapping uses.
  - `composition.compute_registrations` lists the numerics half of each family and builds the `KernelRegistry`; `composition.compute_factory.build_compute_service(store)` builds the service. The compute hexagon imports no lookup: a request holds built definitions, and the kernel for one is found by its family name.
  - The three stages. **Stage 0** sizes the grids from every asset and the inflation (steps 1, 2 and 4, sizing) and returns the money grid, the inflation points and each asset's inflation factors as plain numbers. **Stage 1** prices a bundle of assets at one inflation point (steps 1 to 3 again for its assets, then step 4's scaling and step 5's convolution over the bundle) and keeps the windows of the money grid for each period end and view; only an acknowledgement with the key comes back. **Stage 2** totals one report period and view from the stage 1 results it names (convolving bundles, step 5, and blending the inflation points, step 6) and returns a plain quantile table. One bundle of all the assets gives exactly today's numbers; with several bundles the order of the convolutions differs and the tables agree within 2e-3 relative (a test holds them to that; on 11,209 cumulative entries of one case, 20 differed, by up to 8 money steps).
  - **Temporary, until ticket #106:** `adapters/outbound/stage_forecast_runner.py` (`StageForecastRunner`) implements the application's `ForecastRunner` port on the `StageComputing` driver port: it builds the requests from the forecast model and runs the three stages in turn, every asset in one bundle and one stage 1 request for each inflation point, then discards the run. `build_forecaster()` wires it to a compute service with an in-memory store (`MemoryStageStore`). It is the one place where the forecast side touches the compute side (a named ignore in `forecast-adapters-never-touch-compute`); neither hexagon imports the other.
- **Adapters:** `YamlPresetSource(roots)` reads the pack folders it is given and builds distributions through the shared base's lookup (`build_distribution`). `PresetPacks` holds the list of pack packages and gives their folders (`roots()`), as tax-engine's `JurisdictionPackages` does. Neither imports a plugin.
- **Plugin packages:** `distributions/` (Dirac, Weibull, lognormal) and `packs/`, the equivalent of tax-engine's `jurisdictions/`. Each distribution plugin has two halves: a pure `forecast.py` (fitting and whatever else only the forecast side needs) and a vectorised `numerics.py` (the kernel). The distribution's definition is not in the plugin: it is in the shared base. Each pack is a Python package whose YAML ships as package data.
- **Registrations** (with `composition.compute_registrations` for the compute side) is the one place that imports plugins. It lists them and builds fresh registries on every call, as tax-engine's `registrations.units()` does. The only module-level value is `PACKS`, an immutable list, like tax-engine's `JURISDICTIONS`.
  - `families() -> FamilyRegistry` maps a family name to the forecast half of the family (its `DistributionFamily`), used to fit distributions. It is not how a distribution is built from a name (that is the shared base's lookup, a fixed table that no composition root fills), though each forecast half still offers `from_params`, which calls its definition.
  - The kernel registry is built by the compute side's own registrations, `composition.compute_registrations.kernels() -> KernelRegistry`, which maps a family name to its vectorised CDF.
  - `PACKS`, a `PresetPacks` of the pack packages, e.g. `PresetPacks((packs.general, packs.rental, packs.trucking))`, whose `roots()` gives the pack folders. A pack is listed once it ships its first `presets.yaml` (the adapter rejects a pack folder without one), so `PACKS` lists `general` and `rental` until `trucking` ships its own.
  - `defaults() -> Defaults` gives the fallback assumptions.
- **Composition root:** `build_forecaster()`, `build_preset_catalog()` and `build_families()` wire registrations and adapters into what callers use, like `build_tax_computation()`. `composition.compute_factory.build_compute_service(store)` does the same for the compute hexagon. `build_families()` gives callers such as capex-service the `FamilyRegistry` they need to fit distributions from low/typical/high figures (`fit_quantiles`) and to parse them (`from_params`), without importing registrations or plugins.

There is no trace or text renderer. The explanations a user needs are structured data: each event's share of spend (`drivers` on the result) and each fitted distribution's misfit (the `Fit` a fitter returns, for the caller to show or act on).

## Package layout

```text
capex_engine/
  base/                    the shared base: imports nothing of the engine; no NumPy, no SciPy
    values.py              Money, Rate, Duration, Currency, CategoryId
    kinds.py               Kind: what a named distribution value is
    distribution.py        Distribution protocol, Param, kinds_of
    families/              one definition file per family: dirac.py, weibull.py, lognormal.py
    lookup.py              build_distribution(), family_names(): the fixed table of families
  domain/                  pure calculation, no I/O
    model/                 DistributionFamily, FamilyRegistry, Fit, Quantiles,
                           events, inflation, portfolio, presets, settings, forecast types
                           (pure Python, Decimal)
  compute/                 the compute hexagon (NumPy in its domain); imports no forecast code
    domain/                requests.py, results.py: the published values; pipeline.py: the three stages;
                           discretiser, FFT renewal (`renewal.py`), dollar mapping (`dollars.py`),
                           inflation scenarios and scaling (`quadrature.py`), cumulative spend priced by date (`dated.py`),
                           convolution (`portfolio.py`), windows of the money grid (`window.py`), periods.py, keys.py,
                           stage_output.py; Grid, Pmf, Kernel, KernelRegistry
    application/
      ports/driver/        stage_computing.py: StageComputing
      ports/driven/        stage_results.py: StageResultStore, StoredStage, StageResultStoreError, StageResultNotFound
      services/            compute_service.py: ComputeService
  application/
    inputs.py              EventDraft, InflationDraft, PortfolioDraft, Defaults
    services/              ForecastService, PresetCatalog
    ports/                 PresetSource, ForecastRunner
  adapters/
    outbound/              YamlPresetSource, PresetPacks; stage_forecast_runner.py: StageForecastRunner (TEMPORARY, until #106)
    compute/driven/        folder_stage_store.py: FolderStageStore; memory_stage_store.py: MemoryStageStore
    compute/driver/        packet_worker.py: PacketWorker
    compute/               packet_mapping.py: to_request, to_packet_result
  packets/                 dto.py: the packet and result dataclasses; wire.py: JSON, PACKET_VERSION, BASE_FINGERPRINT
  composition/             compute_registrations.py, compute_factory.py, worker_main.py
  distributions/           plugins
    dirac/                 forecast.py: DiracFamily; numerics.py: DiracKernel
    weibull/
      forecast.py          WeibullFamily: the P10/P50/P90 fitter, pure Python
      numerics.py          WeibullKernel: vectorised CDF (NumPy only)
    lognormal/             forecast.py: LognormalFamily; numerics.py: LognormalKernel
  packs/                   plugins: each a package with YAML as package data
    general/               presets.yaml: cross-industry items (passenger car, light truck)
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
| Model stays plain | `forbidden` | `domain.model` never imports the compute hexagon |
| Plugins stay plugins | `forbidden` | `distributions` and `packs` never import `application`, `adapters`, `registrations` or `factory` |
| Plugins are independent | `independence` | Distribution plugins never import each other (`capex_engine.distributions.*`) |
| Packs are data | `forbidden` | `packs` never imports `distributions` or `compute` |
| Packs are independent | `independence` | Packs never import each other (`capex_engine.packs.*`) |
| No file access in the core | `forbidden` | Sources: `domain`, `application`, `compute`, `distributions`. Forbidden: `pathlib`, `io`, `importlib`, `os`, `subprocess`, `sys`, `multiprocessing`, `concurrent`, `threading`, `asyncio`, `shutil`, `tempfile`, `glob`, `socket`, `urllib`, `http`, `sqlite3`, `time`, `logging` (import-linter can't name `importlib.resources` itself, as a subpackage of an external package). Reading files is the outbound adapters' job. The builtin `open()` can't be caught by an import contract and is left to review |
| YAML only in adapters | `forbidden` | Sources: `domain`, `application`, `compute`, `composition`, `distributions`, `packs`, `registrations`, `factory`. Forbidden: `yaml`. `allow_indirect_imports = true`, so `factory → adapters → yaml` passes. Only the outbound adapters read files |
| Core never imports a plugin | `forbidden` | `domain`, `application`, `adapters` and `compute` never import `distributions` or `packs` |
| Forecast halves stay pure | `forbidden` (`forecast-halves-pure`) | `capex_engine.distributions.*.forecast` never imports `capex_engine.distributions.*.numerics` or `capex_engine.compute`. Replaces the old `plugin-models-pure`, since the definitions moved to the base |
| NumPy only in the compute domain | `forbidden` (`numpy-only-in-compute-domain`) | Source modules: `base`, `domain.model`, `application`, `adapters`, `compute.application`, `composition`, `registrations`, `factory`, `packs`, `distributions.*.forecast`. Forbidden: `numpy`. `allow_indirect_imports = true`, so `compute.application → compute.domain → numpy` is allowed. The numerics halves are not sources, so they may import it |
| No SciPy | `forbidden` (`no-scipy`) | Source: `capex_engine`. Forbidden: `scipy`, `allow_indirect_imports = true`. SciPy is no longer allowed in kernels |
| Base imports nothing | `forbidden` (`base-imports-nothing`) | `capex_engine.base` never imports the domain, application, plugins, packs, adapters, registrations or factory, nor `numpy`, `scipy` or `yaml` |
| Base standard-library list | `forbidden` (`base-allow-list`) | `capex_engine.base` imports only `dataclasses`, `decimal`, `enum`, `math`, `typing`, `__future__`, `collections`, `types` and `statistics` |
| Base shape | `layers`, exhaustive (`base-shape`) | `lookup` above `families` above `distribution` above `values : kinds`. A new module in the base fails until it is given a place |
| Base families are independent | `independence` (`base-families-independent`) | The family definitions never import each other |
| Family modules stay in plugins | `forbidden` (`family-modules-stay-in-plugins`) | Only the base and a plugin's own halves import `capex_engine.base.families.<family>` (one `ignore_imports` line per family); everything else goes through the `Distribution` interface |
| Lookup callers | `forbidden` (`lookup-only-in-yaml-adapter`) | Of the domain, application, adapters, compute hexagon, composition roots, plugins, packs, registrations and factory, only `YamlPresetSource` and the compute packet mapping import `capex_engine.base.lookup`. The design adds the other callers with the tickets that build them |
| Compute hexagon closed | `forbidden` (`compute-hexagon-closed`) | `compute` imports only itself, the shared base and NumPy. The compute hexagon imports nothing of the forecast side, not even temporarily |
| Compute layers | `layers` (`compute-layers`, `compute-application-order`) | `compute.application` above `compute.domain`; inside it `services` above `ports` (exhaustive) |
| Compute ports | `independence`, `layers` (`compute-ports-independent`, `compute-driver-ports-shape`, `compute-driven-ports-shape`) | The driver and driven ports never import each other, and each ports package holds one module (`stage_computing`, `stage_results`); a new module fails until it is given a place |
| Compute port names | `forbidden` (`compute-port-names-published-values-only`, `store-port-plain`) | The driver port names only `compute.domain.requests` and `results`; the store port imports no compute domain, no shared base and no `datetime` or `decimal` |
| Published values are plain | `forbidden` (`published-values-plain`) | `compute.domain.requests` and `results` import only shared-base values, kinds and the distribution interface and `dataclasses`, `typing`, `enum`, `datetime`, `collections`; and `requests` imports `results` (the one adaptation from the design: a request carries what stage 0 found) |
| Compute store and adapters | `forbidden` (`compute-store-driven-port-only`, `compute-adapters-never-touch-forecast`, `forecast-adapters-never-touch-compute`) | `adapters.compute.driven` imports only its driven port; compute-side adapters never import the forecast side and the old outbound adapters never import the compute hexagon, except the temporary `StageForecastRunner`, which `forecast-adapters-never-touch-compute` names (three `ignore_imports` lines: the driver port, `requests` and `results`; ticket #106 removes them) |
| Numerics halves stay compute | `forbidden` (`numerics-halves-stay-compute`) | A numerics half imports only the shared base, the compute domain and NumPy |
| Compute roots | `forbidden` (`compute-roots-stay-compute`, `nothing-imports-composition`) | The compute registrations and factory never import the forecast side; only a composition root imports `composition` |
| Packets | `forbidden`, `layers`, `forbidden` (`packets-closed`, `packets-shape`, `packets-only-for-joining-adapters`, `helpers-allow-list`) | `packets` imports nothing of the engine, holds `wire` above `dto` and nothing else, and imports only `dataclasses`, `typing`, `__future__` and `json`. The shared base, both hexagons (so nothing in `compute/`), the plugins, packs, composition roots, registrations and factory never import it. `packets` is also a source in `no-file-access`, `yaml-only-in-adapters` and `numpy-only-in-compute-domain` |
| Compute adapters | `forbidden`, `independence`, `layers` (`adapters-reach-compute-at-ports`, `compute-mapping-narrow`, `packet-worker-driver-port-only`, `store-and-worker-independent`, `compute-adapters-shape`, `base-only-where-ports-name-it`) | Adapters reach the compute hexagon only at its ports and at `requests` and `results` (the mapping and the worker; the temporary runner is named too). The mapping imports the compute requests and results, the packet DTOs and the shared base, and not `packets.wire`. The worker imports the driver port, `requests`, the packets and the mapping, no shared-base module and no other compute module. The store and the worker never import each other. `adapters.compute` holds `driver` and `driven` above `packet_mapping` (exhaustive). Among compute adapters only the mapping imports the shared base |
| Worker root | `forbidden`, `layers` (`worker-main-builds-the-compute-side`, `composition-shape`, `compute-roots-stay-compute`) | `worker_main` imports the compute factory, the folder store and the packet worker, and (outside the engine) only `sys`, `collections.abc` and `__future__`; no hexagon, shared-base, packet or forecast-side module of its own; it never imports the forecast side. `composition` holds `worker_main` above `compute_factory` above `compute_registrations` (exhaustive). `adapters-and-roots-allow-list` limits the compute adapters and the composition roots to a written list of outside modules (`typing`, `dataclasses`, `__future__`, `collections`; `pathlib`, `shutil`, `uuid` in the folder store, `threading` in the memory store, `sys` in `worker_main`) |
| Family shape | `layers`, exhaustive (`family-shape`) | A `distributions/<family>/` folder holds exactly `forecast.py` and `numerics.py`, and they never import each other |

The contracts for the shared base, the compute hexagon, the packets and the compute adapters are the first of the milestone 8 set in [docs/parallel-design/import-contracts.toml](parallel-design/import-contracts.toml), adapted to the packages that have not moved yet; the rest arrive with the tickets that move the code they cover. The 13 contracts of before the milestone are adjusted in `pyproject.toml` where a move made one fail (the numerics now sits in `capex_engine.compute`).

`include_external_packages = true` is set once, in the global `[tool.importlinter]` section, so the contracts that name external packages (file access, YAML, NumPy, SciPy) can do so.

"Arrays don't escape" is not an import rule, so a test enforces it instead: `compute.domain` and the plugin kernels work on `Grid` and `Pmf` wrappers (and the stages on `SpendWindow`s inside `compute.domain`), everything it returns is plain Python, and a test asserts that no field of a `ReserveForecast` holds a NumPy object.

Dependencies: PyYAML and NumPy are required. SciPy is not allowed (`no-scipy`); Weibull, lognormal and Dirac are written with NumPy alone.

**Floats.** Arrays live only in `compute.domain` and the plugin kernels. Scalar probabilities and shape parameters are floats throughout (`Distribution.cdf`, `Weibull.shape`, `quantile(p)`). Money and rates are `Decimal`, and money is rounded to the currency's smallest unit (cents, whole yen) only on output. This is the deliberate break from tax-engine, whose domain has no floats: FFT convolutions need vectorised floats.

## Domain model

Every assumption is a distribution. Where there is no data yet, it is a Dirac delta (a single certain value). The domain names no family. A family has three parts: its definition (an immutable value that checks itself when it is built) in the shared base, and two plugin halves in `distributions/<family>/`, `forecast.py` for fitting and `numerics.py` for the kernel. The definition and the fixed lookup that builds it from a family name are described next.

```python
# capex_engine.base.distribution (re-exported by domain.model): pure Python, no arrays
class Distribution[T](Protocol):
    family: str                        # "dirac", "weibull", "lognormal", ...
    def cdf(self, x: T) -> float: ...   # scalar, for previews and fits

    def params(self) -> Mapping[str, Param]: ...    # inverse of from_params

kinds_of(distribution) -> Mapping[str, Kind]   # NUMBER, DURATION, MONEY or RATE for each value in
                                               # params(), under the same names

# domain.model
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

FamilyRegistry   # family name -> DistributionFamily (the forecast half); built in registrations,
                 # used to fit, and by callers that fit or parse
                 # register(family), get(name); ValueError on a duplicate or unknown name.
                 # Holds families of different T, so the caller states T on get()

Fit[D](distribution: D, misfit: float)   # what a fitter returns
Quantiles[T](p10: T, p50: T, p90: T)     # plain-language low / typical / high

# value types (capex_engine.base.values, re-exported by domain.model)
Money(amount: Decimal, currency: Currency)
Currency(code: str)                          # ISO 4217; only the supported codes, else ValueError
                                             # supported: USD CAD EUR GBP AUD CHF JPY CNY (coded in
                                             # the base); .decimals = 2, or 0 for JPY
Rate(Decimal)                                # 0.02 = 2% a year
Duration(days: Decimal)                      # "7.0y" parses to this; a year is 365.25 days
CategoryId = str

# settings enums (domain.model)
Renewal = Enum(LIKE_NEW)                     # more kinds later
Period = Enum(MONTH, QUARTER, YEAR)
View = Enum(PER_PERIOD, CUMULATIVE)
Step = Enum(DAY, WEEK, MONTH)                # accuracy knob; DAY is the default

# compute.domain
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
SpendWindow(start: int, probabilities)   # the non-zero stretch of a spend on the money grid: probabilities[k] is grid point start + k (window.py); what forecast() carries instead of a whole-grid Pmf
BinnedLifetimes(width, first, later, bin_of, first_point)   # an asset's two lifetimes on time bins, for pricing by date (dated.py); made by bin_lifetimes. dated_cumulative(...) returns the cumulative spend at each period end as SpendWindows on a private money grid (step 4, pricing by date)
PeriodSpend(per_period, cumulative)   # one asset's spend in one period, each a SpendWindow, or None for a view not built; made by asset_spend_by_period (step 3)
ScenarioSpend(weight, spends)   # one quadrature point: its weight and the inflated AssetSpend of every event, same order in every scenario
PortfolioSpend(per_period, cumulative, drivers, cumulative_drivers)   # combine_spend(scenarios, quantities) (steps 5 and 6): the portfolio's spend as Pmfs on the
                 # money grid; drivers[j][i] = event i's expected spend in period j (all its units), in the currency's smallest unit;
                 # cumulative_drivers[j][i] the same from the start to the end of period j. A view the spends lack is an empty tuple
Lifetimes(first: Pmf, later: Pmf)   # a lifetime on the time grid: first is the remaining life given
                 # the current age, later a new one. Made by discretise_lifetimes (step 1)
ReplacementCounts(grid: Grid, at_least: NDArray)   # at_least[n - 1, i] = P(n or more replacements
                 # by grid point i); read-only. Made by replacement_counts (step 2), which raises
                 # ValueError if first and later sit on different grids
KernelRegistry   # family name -> Kernel, built in composition/compute_registrations.py, injected by the compute factory
                 # register(family, kernel), get(family); ValueError on a duplicate or unknown
                 # family. Like FamilyRegistry, the caller states T on get()

# family definitions (capex_engine.base.families.<family>), each with a `from_params(params)`
# classmethod that raises ValueError on missing, extra or wrongly typed values and checks the
# values as it builds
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

### The shared base

`capex_engine.base` holds what both halves of the engine will share (see [parallel-design.md](parallel-design.md)): the value types (`values`), the kinds a parameter can have (`kinds`), the `Distribution` interface (`distribution`), one definition file per family (`families/dirac.py`, `weibull.py`, `lognormal.py`) and the fixed lookup (`lookup`). It has no ports, no services, no I/O, no NumPy and no SciPy, and imports only a short list of standard-library modules.

`lookup.build_distribution(family, params)` picks the family by name from a table written in code and builds its definition, so no composition root fills it and nothing registers into it. An unknown name raises `ValueError` that names it and the known families. `family_names()` lists them. Adding a family means its definition file in `base/families/`, one line in `lookup.py`, its two plugin halves (the forecast half's line in `registrations.py`, the numerics half's in `composition/compute_registrations.py`) and one `ignore_imports` line for it in `family-modules-stay-in-plugins`. A test checks that every family in the lookup has both halves registered.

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
    tail_trim: float | None = None,                 # None = min(tail_tolerance * 1e-3, 1e-12)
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

The table runs from probability 0 to 1, and neither probabilities nor amounts decrease, so every `p` in [0, 1] has a quantile. `quantile(p)` raises `ValueError` outside [0, 1]. Both methods interpolate linearly between table points, and `cdf` clamps to 0 below the first amount and 1 at or above the last. `ForecastSettings` rejects a non-positive horizon, empty `views`, a `money_step` that is non-positive or in another currency than `currency`, `tail_tolerance` outside (0, 1), `inflation_points` below 1, and a `tail_trim` that is negative or above `tail_tolerance`.

## How the calculation works

All six steps live in the compute domain, run as the three stages of `compute.domain.pipeline` (`size_grids`, `price_assets`, `total_report_date`; see the compute hexagon above) and, for today's callers, in turn by `StageForecastRunner`. `ForecastService` only resolves the draft and hands it to its `ForecastRunner`. A stage 1 request carries one inflation point, so steps 1 to 3 (and the per-period spends of step 4) are repeated for each point; what one pass shared between all scenarios is now rebuilt once per point (about 15% to 20% more time at four points on the 100-asset benchmark; ticket #106 wins it back with its work breakdown). The engine computes the distributions deterministically, by weighing probabilities with FFT convolutions. Nothing is sampled. Monte Carlo is kept as the test oracle, and as the route to assets that affect each other, should that ever be modelled.

1. **Lifetimes onto a grid.** Each lifetime distribution is discretised on the time grid (daily by default) using its family's kernel from the `KernelRegistry`. The first lifetime is conditioned on the asset's current age; later ones start new. `discretise_lifetimes(lifetime, current_age, kernels, grid, tail_tolerance) -> Lifetimes` returns `Lifetimes(first, later)`, two `Pmf`s on the time grid; `grid` must be a `TIME` grid starting at 0, else `ValueError`. `current_age` is a distribution, discretised with its kernel on the same step. The age is therefore rounded up to the next grid point, so an off-grid age is off by less than one step (the `time_step` accuracy knob); an on-grid age is exact. Each age point `k` with probability `w` gets the remaining life given survival past it (cell `i >= 1` holds `P(L in cell k+i) / P(L > age)`, cell 0 holds nothing), and the results are mixed by `w`. The age grid grows from the horizon by doubling until `1 - tail_tolerance` of the age is on it, up to 2^22 points, beyond which it raises `ValueError`; the age mass still off the grid (within tolerance) is spread over the other ages by renormalising. Age 0 is a new asset, so `first` equals `later`. An age with survival below `tail_tolerance` (older than essentially all the mass) fails at once: all its mass goes on the first grid point, never a division by zero. Lifetime mass beyond the horizon stays in each `Pmf` as its missing tail.
2. **Replacement counts per asset (renewal).** The time of the n-th replacement is a sum of lifetimes, so its distribution is a convolution, done with FFT. P(at least n replacements by t) is the CDF of that sum. This needs no age state. `replacement_counts(lifetimes, tail_tolerance) -> ReplacementCounts` takes the `Lifetimes` from step 1 and returns `at_least[n - 1, i]`, the probability of `n` or more replacements by grid point `i`. The n-th replacement time starts as `first` and is convolved with `later` once per further count. Only the first `size` entries of each convolution matter, so the FFT is at least `2 * size - 1` long (the next power of two); a shorter one would wrap the far end round onto the early points. Counting stops at the first `n` whose probability by the end of the grid is below `tail_tolerance`, so an asset that almost surely does not fail inside the grid has no rows. It raises `ValueError` after 1000 counts (a lifetime that can end at once). A caller that uses only the first `r` rows passes `row_limit=r`, and counting then stops quietly after `r` rows (`asset_spend` uses it for the later lifetimes, of which it needs one row fewer than it has replacements). Each lifetime sits on a grid point, so the n-th time is a sum of `n` rounded values and the rounding error grows with `n`; a finer `time_step` shrinks it. The function knows nothing of `quantity`: identical units give the same `Lifetimes`, so the caller calls it once per distinct asset in a stage (stage 0 and each stage 1 request each run it again).
3. **Counts into dollars per asset.** Combine the count distribution with the cost distribution for each reporting period, per period and cumulatively. `asset_spend(lifetimes, counts, cost, ends, tail_tolerance, views) -> AssetSpend` (`views` defaults to both) takes the cost of one replacement as a `Pmf` on the money grid and the time-grid index where each period ends (period `j` covers the points after `ends[j - 1]` up to and including `ends[j]`, the first from point 0). The spend of `n` replacements is the cost convolved `n` times; all the powers are done at once with one FFT, as a polynomial in the cost's spectrum, weighted by the probability of `n` replacements. Cumulative spend uses `counts` as it is. Per-period spend cannot: counts in different periods depend on each other (a replacement just before a boundary makes one just after it unlikely), so `at_least` does not give the count inside a period. The count in `(a, b]` comes from the point `r` of the first replacement after `a`, which either is the first lifetime, or follows a replacement at `s <= a` (the expected replacements at each point, `renewal density`, is the difference of `at_least` summed over `n`) with a later lifetime; the remaining ones are `k - 1` later lifetimes that must fit in `b - r`. So cumulative spend is the convolution of per-period spend only when the replacements in different periods are independent (a certain lifetime, or a geometric one), and the engine never relies on that. A view not in `views` is an empty tuple in the `AssetSpend`, and the per-period view, which needs the renewal of the later lifetimes, is not built at all without it. **Windows.** A spend is non-zero on a short stretch of the money grid (a year's spend of one asset is a few replacements of its cost, a few thousand points of a grid of millions, for a certain cost; a spread-out cost makes it longer), so `forecast()` never builds a whole-grid array per spend. `asset_spend_by_period(lifetimes, counts, cost, ends, tail_tolerance, views, trim) -> Iterator[PeriodSpend]` is `asset_spend` one period at a time, each view as a `SpendWindow` (`start`, the grid point of its first probability, and the `probabilities` from there; `window.py`), so the caller can use a period's spend and let it go. `asset_spend` is that, put back on the full grid. Each FFT is only as long as the most that `most` replacements of the cost can reach (`most` times the cost's last non-zero point, plus one), not the money grid, and nothing is computed beyond it: the far end of a whole-grid spend held only FFT rounding noise. `trim` cuts that much probability from each end of every window (`forecast()` passes `settings.tail_trim`, or `min(tail_tolerance * 1e-3, 1e-12)` when that is `None`; the argument's own default of 0 cuts only points that are exactly 0). A period's spend is built once for each stage 1 request, so once for each inflation point. A cost has no inflation here: scaling it for the shared inflation scenario is step 4's job, and `cost_as_of` only matters there. The money grid is shared by all assets, so it is built once, before step 3. `spend_bound(cost, counts, quantity, kernels, tail_tolerance) -> SpendBound` gives an asset's lower bound on its mean cost, `max_cost` (the point holding all but `tail_tolerance` of one replacement's cost, found on a probe grid whose step doubles) and `replacements` (the most replacements counted, times `quantity`). `money_grid(bounds, money_step, currency)` makes a grid with one point per step of every replacement at its largest cost, plus one: each cost is rounded up to a whole number of steps, so sizing by money alone would leave it short. `asset_spend` raises `ValueError` if more than `tail_tolerance` of the cost lies beyond what the most replacements can put on the grid (the cost tail the grid was built to leave out is dropped, never wrapped), so spend is never silently cut off. `AssetSpend` is for one unit of the asset; `quantity` is combined in step 5, and the inflation factors of step 4 must be counted when the grid is built: `SpendBound.inflated(smallest, largest)` takes the smallest and largest factor over every scenario and date (`factor_bounds`): it keeps the mean (the step is set from the cost before inflation, which is what is put on the grid), and records the largest (at least 1) as `inflation`. The cost is put on the money grid first and the spend scaled after, so `money_grid` counts `ceil(ceil(max_cost / step) * inflation)` points for each replacement, and `max_cost` stays the cost before inflation. With `money_step` given, that step is used and `ValueError` is raised if it needs more than 2^22 points. With `money_step` `None` the step is `RELATIVE_ERROR` (0.5%) of the smallest asset's mean cost, rounded down to 1, 2 or 5 times a power of ten (never below one smallest currency unit). Costs are rounded up to the grid, by less than one step, so the expected spend is overstated by less than 0.5%. That bound holds while the smallest mean cost is at least 200 smallest currency units (below that the one-unit floor makes it up to 1% at $1), and while the grid needs at most 2^22 points: about 21,000 times (0.5% of 2^22) the smallest mean cost in total, counting every replacement at its `max_cost` times its `inflation` (the figure divides by the largest inflation factor). Beyond that the step widens to the smallest that fits 2^22 points, and the bound grows in proportion while the replacements are few next to 2^22; with 2^22 replacements or more `money_grid` raises `ValueError`; with inflation each replacement takes at least `ceil(inflation)` points, so it is `2^22 / ceil(inflation)` replacements or more. Where inflation is what forces the widening, the step is not allowed past 5% of the smallest mean cost (`MAX_INFLATED_STEP`) when that is also more than twice the step without inflation (a portfolio already that coarse is accepted unless inflation more than doubles its step, which a certain rate can also do over a very long horizon, such as 2% over more than 35 years; then only a `money_step` given by the caller helps; the message names the step in the currency's units, as `money_step` is): a scenario of tiny probability with a very large factor (a skewed rate's far tail) would otherwise coarsen every asset's money for a spend it almost never reaches, so `money_grid` raises `ValueError` naming the factor and the ways out (fewer `inflation_points`, a larger `tail_tolerance`, a narrower rate, or a `money_step` given by the caller)
4. **Shared assumptions on the outside.** Shared assumptions (inflation's economy and category layers) are integrated at a handful of weighted quadrature points. Within each point, assets are independent. `quadrature.py` holds this step.
   - **Scenarios.** `inflation_scenarios(economy, offsets, categories, kernels, points, tail_tolerance) -> tuple[Scenario, ...]` (`economy` the economy's rate distribution, `offsets` each category's offset distribution) gives at most `points` (`inflation_points`) scenarios. `categories` are the categories the events use (`None` for an event with only the economy's inflation); a category nobody uses takes no points. The economy and each category's offset are independent, so the scenarios are every combination of their points, and each scenario carries one offset per category: assets in one category see the same offset in every scenario, which keeps their correlation (two assets with a shared uncertain offset have four times the variance of one, two with separate offsets twice). An uncertain rate is put by its family's kernel on a fine rate grid (`Unit.RATE`, 2048 points) that spans all but `tail_tolerance` of it, then cut to the Gauss rule of that distribution (`size` points and weights that give its mean, its variance and every moment up to degree `2 * size - 1` exactly, found with Lanczos on the fine grid; the points lie inside the rate's range and the weights are positive). A skewed rate keeps its spread: equal-width cells would cover mostly empty tail and lose most of it. The range is found with the distribution's own `cdf`, so the domain names no family; the mass outside it is spread over the rest by renormalising, as in step 1. A rate whose range is narrower than 1e-12 a year is one certain value (a Dirac) and takes exactly one point at that value, so with Dirac inflation there is one scenario and no quadrature error. The uncertain rates share the `points`: with `k` of them each gets about `points ** (1 / k)` points, the economy taking any spare points first (16 points: one rate 16 points, two 4 each, three 4, 2 and 2). A rate needs at least two points, so `ValueError` is raised when `2 ** k` is more than `points`; `points = 1` makes every rate its mean. A scenario in which an event's total rate is -100% a year or less raises `ValueError`, as does a rate with more than `tail_tolerance / 2` of its probability at -100% a year or less or beyond reach (no upper end found by doubling to 2^60 a year).
   - **The factor.** An event of category `c` sees the rate `economy + offset[c]` in a scenario (offsets add to the economy's rate, they do not compound with it), and a cost dated `cost_as_of` has grown by `(1 + rate) ** years` at a date, compounded annually, with `years` counted from `cost_as_of` to that date in days over 365.25 (`inflation_factors`). A date before `cost_as_of` has a factor below 1.
   - **Scaling an asset's spend.** An asset's spend is built without inflation (step 3), once for each stage 1 request, and the request scales it for its one inflation point: `inflate_spend(spend, counts, factors, ends, tail_tolerance)`. A replacement should be inflated by the factor of its own date, but a spend per period or cumulative has no dates, so each spend is scaled by one factor: the average of the scenario's factors over the dates the asset is expected to be replaced in, weighted by the probability of a replacement on each date (the renewal density of step 3). For a period the dates are the period's; for cumulative spend up to the end of period `j` they are all dates up to it. Because scaling a sum of costs by `f` is the same as scaling each cost by `f`, this is the same as inflating every replacement of the period (or of the window) by that one factor. The expected spend is then exact, per period and cumulatively, and the two views agree: the expected cumulative spend is the sum of the expected per-period spends. A view that `asset_spend` did not build stays empty. `forecast()` scales the per-period view this way, and the cumulative view of a certain lifetime; for every other asset the cumulative factor only sets the mean of the cumulative view (pricing by date, below). Building cumulative spend from the scaled per-period spends is not an option: that is the convolution step 3 rules out, because the counts of different periods depend on each other. Scaling moves each probability onto the two money grid points around its new amount, which keeps the mean; `ValueError` is raised if more than `tail_tolerance` of the probability would pass the end of the grid. `period_factors(counts, factors, ends)` finds each period's factor and each cumulative factor once per event and scenario (they do not depend on the money grid), and `scale_window` scales one window by one; `inflate_spend` is the two applied to a whole `AssetSpend`.
   - **What the one factor leaves out.** Its error is in the shape of the distribution, never in the mean. (a) In a period, the factor varies across the period's own dates (about the rate times the period's length, so about 3% across a year at 3% inflation). (b) In a cumulative window, the number of replacements and their dates go together: many replacements by a date means the last ones came late, at higher factors, so the upper tail is understated, and the number of replacements by a date is spread over dates that one factor does not follow. Measured against a Monte Carlo simulation of the whole process (uniform lifetimes, a certain cost, a certain inflation rate, 30 years, 300,000 to 400,000 paths, daily steps): per-period spend is within 2.6% of the mean in the area between the two distribution functions (annual periods; this includes the simulation's own noise). Cumulative spend over 30 years, with lifetimes of 8 to 14 years and 3% inflation, is 5% low at P90, 7% low at P95 and 9.5% low at P99, with P50 and the mean within 1%; with lifetimes of 15 to 30 years (one replacement, dated anywhere in the window, gets one factor; figures from the correctness and architecture reviews of the PR, not rerun here) it is 17% low at P95 and 18.8% at P99 at 3% inflation, and 26% low at P95 and 28.6% at P99 at 5%; with lifetimes of 5.5 to 7 years and 5% inflation it is 9.5% low at P95 and 11.5% low at P99; with lifetimes of 6.8 to 7.4 years and 3% it is within 1.5%, so the error grows with the spread of the lifetimes, the length of the window and the rate. The Gauss rule, the grid sizing and the per-period figures are not affected. The scenarios integrate smooth functions of the rate to high accuracy (the Gauss rule is exact for polynomials up to degree `2 * size - 1`), so the mean and variance are those of the rate on the fine grid, exact for it. Quantiles are another matter: a Gauss rule matches moments, not the upper quantile of a skewed rate. With 16 points and one certain replacement at 30 years, P95 is 2.9% low for a rate uniform on 0% to 6% and 24.8% low for an exponential rate with a mean of 2% (architecture review of the PR, not rerun here); and for a very heavy-tailed rate the fine grid is too coarse for the rate itself (a lognormal with sigma 1.5 has its mean rate 34% high; both reviews of the PR, rerun by one). Per-period quantiles carry the same scenario error when the rate is uncertain, so the gap above (cumulative) and this one (per-period and cumulative, uncertain rate) both apply to the quantiles of any inflated spend. The cumulative figures above are those of the one factor, which the cumulative view no longer uses: it is priced by date (next bullet), which removes gap (b); gap (a) and the per-period figures remain. Pricing by the count a replacement comes with was prototyped and not built: it cut the P99 gap of the first case from 9.5% to 4.5% and changed nothing for lifetimes of 15 to 30 years.
   - **Pricing the cumulative view by date.** The one factor above scales the per-period view only; the **cumulative view** is built by `dated.py`, which prices every replacement at its own date (the scenarios and the money grid are as before). It finds the cumulative spend with every replacement at its own date. In a scenario the rate is one number, so inflation compounds: a replacement at `t + u` costs `F(t) * F(u)` times its cost, and what is spent after the first replacement at `t` is the spend of a *new* asset over the time left, scaled by `F(t)`. With `V[h]` the spend of a new asset over `h` time points priced from its own start and `W[h]` the same plus one replacement's cost (the cost convolved with `V[h]`): `V[h] = P(no replacement by h)` at 0 plus the sum over `l <= h` of `P(a later lifetime ends at l)` times `W[h - l]` scaled by `F(l)`; the asset's cumulative spend is the same with the first lifetime in place of the later one and the factor measured from `cost_as_of`. That is exact for a rate that does not change in a scenario (every quadrature point has one): no count, no average factor, no assumption about how the dates go together. It makes a scaling or two for each pair of times, so it runs on **time bins** and a **private money grid**.
     - **Bins.** A lifetime is put on bins of `width` time points, each bin standing for the mean time of the probability in it; the time left after a bin is rarely a whole number of bins, so it is the mixture of the two whole ones around it, and the bin a period end cuts counts only the probability up to the end. `bin_width` picks the width: at most a quarter (a lifetime spread over the horizon), finer where the lifetime is narrower so that one asset and one scenario take about 10,000 scalings (`SCALINGS`) and no more than 2,000 bins (`MAX_BINS`; a horizon past about 500 years exceeds it at a quarter a bin), and single points for a lifetime spread over less than eight of the finest bins (about 48 days at 30 years, measured by where all but 1e-6 of it lies, `_spread`), so that a replacement on either side of a period end stays apart. That last case costs one convolution for each point of the horizon: about 9 s for one asset and scenario at 30 years (measured for a uniform lifetime of 3,651 to 3,654 days). A later lifetime with probability in the first bin (a replacement at once, within half a bin of the last one) is not moved: the recursion solves for it (`_solve_at_once`). With `a` the probability in the bin and its mean time a part `d` of a bin, the spend is `V = known + a * (1 - d) * (the cost convolved with V)`, where `known` is everything else (the other bins, and the `d` part of `a` that leaves a bin less, from `W[h - 1]`), summed as a series in the frequency domain, `V = known / (1 - a * (1 - d) * cost)`, so a run of replacements at once is counted: a replacement that follows one in the same bin is taken as at the same time. A time left that reaches past the newest spend built (a replacement in the early half of the second bin) uses that newest spend, which puts it up to half a bin late. If more than 30% (`_AT_ONCE`) of a later lifetime is in the first bin, the bins are halved until it is not, down to single points.
     - **Priced by count instead.** An asset whose two lifetimes are both certain (`is_narrow`: all but 1e-6 of each on one point) keeps the by-count cumulative view and the one factor: the number of replacements by any date is certain, so one factor is exact, and a bin would only blur a replacement across a period end. (A later lifetime that ends on the first point of the grid more than 30% of the time cannot be binned at all, `bin_lifetimes` gives `None`, and is priced by count too; no lifetime of the plugins does.) The by-count view is built for them (`_DatedEvent.by_count`), scaled by the same cumulative factor, and convolved with the others in `_price_cumulative`.
     - **Money.** An asset's spend is found on a grid of its own of at most `MONEY_POINTS` (65,536) points for its biggest spend, sized for two more replacements than step 2 counted (the bins can place one more) and for the factor of a cost dated at the start (the spends on the way are priced from it); the cost and the result are resampled with `scale_window`, which keeps the mean. The portfolio's money grid is not changed. The resampled spend of one unit is cut at the room the grid gives that unit in step 3 (its biggest cost, times the biggest inflation, times the replacements counted, plus one point): a private step covers several of the grid's, so a spend could end above that, in the room of the other events, and with a dear asset beside a cheap one (a $47,000 one and a $70 one at 0%) the sum would pass the grid's end and be dropped, taking the top of the distribution with it. Probability the resampled spend has past that room (a replacement more than step 2 counted, in the very top) is kept on its last point, and so is what the spend lacks of 1 (the tail left out, up to `tail_tolerance` for each replacement counted), none of it dropped (`_onto`), so the top of the distribution reads as the most the grid holds. `ValueError` if more than `tail_tolerance` for each replacement counted (plus two) of probability passes the private grid.
     - **Mean.** The bins move the mean of the cumulative spend a little (by up to 1% in the cases measured: a ratio of 1.0102 at most, for a lifetime that fails often within a few months, and under 0.35% for the others), and the private money grid moves it only by the rounding of its steps and the cut at the room (about 5e-6 of the mean at most in the cases measured, at the default `tail_tolerance`), which the same correction removes. `_price_cumulative` therefore brings each event's windows, at each period end, to the mean that counting gives exactly (`_matched`): the cost's mean times step 2's expected number of replacements by that end times step 4's cumulative factor. It does so by tilting the probabilities, each multiplied by `exp(lambda * amount)` and the total kept, with `lambda` found by Newton's method, not by scaling the amounts: what the bins get wrong is the probability of one more replacement or one fewer, which the tilt corrects where it is, and a spend that is a few atoms (certain costs, no inflation) stays on its atoms, where scaling by a hair would split each over two grid points and read every quantile a step low. (A first version scaled the amounts and made the time-step tests below read 50 to 99 pp off on such spends.) The expected cumulative spend is then the sum of the expected per-period spends, as in step 6, to about 1e-8 at the default `tail_tolerance` (2e-8 for thousands of units). A window that cannot reach the mean (all on one point, or the mean outside its range) is left as it is.
     - **Blending.** `_price_cumulative` prices one inflation point: the events' spends at every period end, convolved over the events. `total_report_date` (stage 2) blends the points. An event's spend in one scenario (`dated_cumulative`) depends on that event and that scenario alone, so the pairs can be computed in any order, or at once.
   - **What pricing by date still leaves out.** The time bins: a lifetime is placed to within a bin (a quarter at most for a lifetime spread over the horizon, which moves its quantiles very little), and after the mean is brought back to the exact one (Mean, above) what is left of the bins is in the shape of the distribution. Measured against the oracle (`test_monte_carlo.py`, 3% allowed on the cumulative quantiles, 200,000 paths, in the probability band of the quantile): every case of the oracle's inflation table within 1.7%, except one uncertain rate shared by several events (2.4%: its lifetimes are certain, so it is priced by count, and the gap is the 16-point rate rule's, which 64 `inflation_points` close) and 80 years at 5% (3.4%, below), the cases of the issue (uniform lifetimes of 8 to 14 years and 15 to 30 years at 3%, 15 to 30 years and 2,000 to 2,600 days at 5%) within 0.4%, and early failures (Weibull shape 0.5, scale 8 years, 5%, which one factor read 11% to 13% low at P95 and P99) within 1%. Where the distribution jumps by a whole replacement, a quantile sits on the jump and a small error in the probability moves it by a whole cost. Run time, for one event and one scenario at 30 years, on a shared 4-core machine at the 65,536-point grid: about 0.2 to 1 s for a lifetime spread over years, 2 to 14 s for one that fails early (Weibull shapes 0.5 to 1, scales 182 days to 8 years), and more for one spread over a few days or for a horizon of a century (several seconds to tens of seconds; the cost grows with the bins times the lifetime's spread, with the horizon, and with the private grid, up to its limit). These are CPU-time orders of magnitude, not a guarantee. A cost distribution that spreads far (a heavy tail) is cut to 65,536 points of the private grid for the biggest spend, which can misplace it badly (a Weibull cost of shape 0.5 gave a P50 of $0 at years 7 and 8 and $480 at year 10 where the median is $410 to $442, which one factor gets right; the shipped cost family is certain, so this is left to the ticket that adds a spread-out cost). The private grid is also coarse for a certain cost when the number of replacements times the biggest inflation factor is large (a lifetime of a few years over a century, a very high or uncertain rate over decades): its 65,536 points are shared by every replacement at every inflation level, and the private step can then pass a few percent of one cost. Measured against the simulation, the cumulative quantiles of the early periods are within the oracle's allowance (3% plus 1% of rounding) for 80 years at 5% (shape 2, scale 2 years) and 40 years at a rate uniform on 0% to 15% (shape 3, scale 8 years), both cases of the oracle. Beyond them the error is not gone: a century at 5% for a shape-3, 8-year lifetime reads about 4.8% high at one quantile, and, from a review, a shape-3, 8-year lifetime at 8% over 80 years reads up to 13% high (P95 of year 8) and 6% low (P90 of year 5), a shape-2, 2-year one at 5% over a century 9% high, and the shape-3 one at a rate uniform on 0% to 15% over 50 years 9% high (1.5 to 2.5 disagreements per 100 cumulative quantiles against the oracle's allowance, where one factor has dozens). A uniform lifetime of 15 to 30 years at 5% over a century has none. Smaller grids failed the oracle's cases (4,096 points: up to 57% off for the shape-2, 2-year case over 80 years and 20% for the shape-3, 8-year one; 16,384: 15% low at year 4 for 40 years at a rate uniform on 0% to 15%). Tying the private step to the event's mean cost (at most a few percent of it), instead of a fixed number of points, would close the rest and is left to a ticket; 262,144 points cleared every certain-cost case a reviewer reran. A long horizon at a high rate needs a lot of memory, whatever the number of scenarios (one event over 60 years: about 0.1 GB at 0%, 0.2 GB at 3% to 5%, 0.6 GB at 8% and 2.5 GB at 15% or at a rate uniform on 0% to 15%): the portfolio's money grid, up to 2^22 points, is held for every period end of a stage 1 request, and the windows are long. A larger `money_step` lowers it, and so do fewer `inflation_points` (each point's stage 1 request keeps its own windows). The mean is brought to the exact one whatever the grid.
5. **Assets combined by convolution.** At each point, convolve the per-asset dollar distributions on the money grid (an asset's `quantity` identical units are its one-unit spend convolved that many times), then blend the points by their weights. `combine_spend(scenarios, quantities) -> PortfolioSpend` takes one `ScenarioSpend` per quadrature point (its weight and the inflated `AssetSpend` of every event, in the same order and with the same periods in every scenario) and the events' quantities. `convolve_windows(windows, quantities, size, trim) -> SpendWindow` is the convolution itself, on the windows of one scenario and period: an event's `quantity` units are its one-unit spend convolved by repeated squaring, and the events are then convolved two at a time, the two shortest first, so the long windows meet last. Each convolution is an FFT just long enough for the two windows together (the next length with no prime factor above 5, at most about a fifth longer; so a convolution cannot wrap round), its negative rounding noise is cut, and what passes the end of the money grid is dropped, so a sum of any number of units and events never wraps round onto small spends and the `Pmf`s sum to at most 1 (the grid is built so that only the cost tail within `tail_tolerance` of each replacement can pass it). Each result is also scaled down if rounding made its total more than the two spends it came from had (at most 1), which a long chain of units would otherwise accumulate past `Pmf`'s limit. The cost of a convolution follows the windows' lengths, not the money grid's. `trim` cuts that much probability from each end of every event's window before it is convolved, and from each square and product of its units; what an event's units lose is carried into every unit, so the probability lost is at most `4 * trim * sum(quantities)`, in the tails. `forecast()` passes its trim (`settings.tail_trim`, or `min(tail_tolerance * 1e-3, 1e-12)` when `None`). The scenarios' results are added weighted by their weights. The order of the events cannot matter. `combine_spend` does all this for every period and scenario of an `AssetSpend` already built; `forecast()` does not call it, because it would hold every spend at once (see the entry point, below). `ValueError` is raised for no scenario or event, a weight that is negative or weights that do not add up to 1 (to 1e-9), a `quantity` below 1, no period, spends that differ in event count, period count or money grid, or a grid that is not a MONEY grid starting at 0.
6. **Drivers.** Each event's expected share per period is attached to the result: `PortfolioSpend.drivers[j][i]` is event `i`'s expected spend in period `j` for all its units, blended over the scenarios, in the money grid's units (the currency's smallest unit). It comes from the per-period spend, so the drivers of a period add up to that period's expected spend, up to the tail dropped from the grid. `PortfolioSpend.cumulative_drivers[j][i]` is the same for the spend from the start to the end of period `j`: the mean of the event's cumulative spend, which equals the sum of the per-period drivers up to `j` because the two views agree (step 4 and Mean above: the cumulative spend is priced by date and then brought to that mean, and `cumulative_drivers` is the mean of the cumulative spend). A view the spends do not have gives no `Pmf`s and no drivers for it.

**The entry point and the roll-up.** `forecast(portfolio, settings, kernels) -> ReserveForecast` (the test helper `tests/compute/legacy_forecast.py`; production runs it through `adapters/outbound/stage_forecast_runner.py`, temporary until #106; the steps are in `compute/domain/pipeline.py`) runs the three stages and builds the result. The horizon is read as a whole number of days, rounded up, everywhere: in the grid, the period ends and the reported dates. The time grid has a step of one day, seven days or a twelfth of a Julian year (`time_step`) and covers the horizon, rounded up to a whole step. Reporting periods are whole calendar months, quarters or years counted from `start` (a start on the 31st gives the last day of shorter months, a start on 29 February gives 28 February in other years); the last period is cut where the horizon ends, so it can be short. A period ends at the grid point nearest its end day (the last one at the last grid point), and a replacement belongs to the period of the grid point it lands on: exact at the daily step, within half a step otherwise, except that the last period includes the whole last step, which can run up to a step past the horizon. A replacement exactly at a boundary, such as a certain 365-day life from 1 January, belongs to the earlier period, because the period covers the points up to and including its end (step 3). A period that would end on the same grid point as the one before (a short last period, or a month against a month-long step) has no grid point of its own: it spends nothing and its cumulative spend is that of the period before. `views` decides what is built: `asset_spend_by_period` builds only the views asked for (a view not built is `None` in its `PeriodSpend`, and `forecast()` runs no step for it), and the per-period view is skipped entirely when only the cumulative one is wanted. The cumulative view is built differently (step 4, pricing by date): `by_period` is built for the per-period view only, and `_price_cumulative` builds the cumulative view after `_price_per_period`, for its one inflation point over every period end (the memory holds every event's spends at all the period ends for that point, each a few thousand points in the benchmark portfolio and up to over a million for a long horizon at a high rate). The rest of this paragraph describes the per-period view. Stage 1 takes one inflation point and runs one reporting period at a time: every event's spend of the period is built (`asset_spend_by_period`, step 3), scaled by the point's factor (`scale_window`, step 4), convolved with the other events' (`convolve_windows`, step 5) and kept as a window. Stage 2 blends the points' windows of one period and view by their weights (step 6). Stage 1 holds one period's windows of every event and the joined window of each period and view; stage 2 holds one blended `Pmf`; the store holds one stage 1 result for each inflation point. A window is a few thousand points, not the money grid's millions. The per-period result equals `combine_spend` of `inflate_spend` of `asset_spend`, up to `trim` (below, Measured); those three functions stay as the reference the tests compare with, and `asset_spend` builds the cumulative view by count, which `forecast()` uses only for the certain lifetimes. The caller chooses the money step with `money_step`; leaving it `None` gives the automatic step, the starting point. The right step depends on the use case (see Measured for accuracy against time and memory). Steps 1 to 3 run once for each event in each stage request that holds it (stage 0 sizes, then each stage 1 request, one per inflation point, runs them again), so `replacement_counts` runs once per event whatever its `quantity`, in each of those. The inflation sizing sits in `size_grids` and the scaling in `_price_per_period` (the factors from `period_factors`, applied by `scale_window`); the cumulative view skips `_price_per_period` and is built by `_price_cumulative` (step 4, pricing by date). Each period's `Pmf` becomes a quantile table read at every 0.1% of probability and, in the upper tail, finer (99.9%, 99.95%, 99.98%, 99.99% and so on to 1 - 1e-9), each amount the smallest grid point with at least that probability, so the table is a step function sampled at those levels and `quantile` and `cdf` interpolate between its points. The table is divided by the `Pmf`'s total, so the cost tail the money grid leaves out does not show, and its first and last amounts are where `noise` of the probability lies below and above, `max(1e-10, 2e-13 * replacements)` for `replacements` the most replacements counted (`SpendBound.replacements`: step 2's rows times `quantity`) summed over the events. The FFTs leave rounding noise in the far ends of a spend that grows with the replacements convolved: measured up to about 1.3e-13 for each replacement (3,000 units replaced three times each, beside a dearer event, leave 1.2e-9; 50,000 single replacements 4.8e-9). It is a cut of probability from each end, not a floor per grid point, so a long thin tail is kept down to the cut; for a portfolio of 5,000 or more replacements the cut passes 1e-9, so the top levels of the table (1 - 1e-9 first, more as the replacements grow) read the last amount kept. `expected` and each driver are means over the grid, unrounded and to 12 significant digits, in the currency's units, converted from the grid's smallest unit; the caller rounds with `Money.rounded()`, so "rounded only on output" in the Floats paragraph means the caller's output step. `ValueError` is raised for a portfolio with no event, repeated event ids, a `tail_trim` too large for the portfolio (step 5), a cost in another currency than the forecast's, and a horizon whose last day is past the last date `datetime.date` can hold.

**Measured in prototyping** (throwaway scripts): step 2 for 100 assets over 30 years took about 0.2 s, and matched a 2-million-path Monte Carlo within sampling noise at daily steps. Monthly steps were off by up to about 1 percentage point (measured properly in Time-step accuracy, below). Steps 3 to 5 are measured below.

**Measured** (tickets #41 and #83, before the cumulative view was priced by date (#80): the timing table and the money-step table below show the times, the memory and the quantiles of one factor for the cumulative view, so with the cumulative view asked they now take longer, by what the pricing-by-date bullet below measures; `tests/compute/domain/pipeline_benchmark.py`, not run by pytest; the commands are in its docstring). Machine class: a cloud container with 4 vCPUs (Intel Xeon at 2.1 GHz, x86_64), 16 GB of memory, Linux, Python 3.13, NumPy 2.5. The portfolio is 100 events of one unit each over 30 years, daily steps, 30 annual reporting periods, both views, Weibull lifetimes (shape 1.5 to 4, scale 8 to 24 years) at ages 0 to 9 years, and certain replacement costs of $5,000 to $20,000. Seconds for the whole of `forecast()`, in one process, and the peak memory of the process. "Before" is the same case when #41 measured it, with every period, event and scenario held as a whole-grid array (steps 1 to 5 run by the benchmark; `forecast()` before #83 held fewer scenarios but still every period). Times vary by about a third from run to run on this shared machine.

| Case | Money grid | Scenarios | Time | Peak memory | Before |
|---|---|---|---|---|---|
| 100 events, certain 3% inflation, **automatic step ($20)** | 1,237,164 | 1 | 16 s | 0.9 GB | not possible (59 GB of spends) |
| 100 events, rate uniform on 0% to 6%, 16 points, **automatic step ($20)** | 2,900,771 | 16 | 130 s | 1.8 GB | not possible (2.2 TB of spends) |
| 100 events, certain 3% inflation, money step $3,000 | 9,595 | 1 | 4 to 8 s | 0.2 GB | 10.8 s, 1.0 GB |
| 100 events, certain 3% inflation, money step $600 | 42,596 | 1 | 5 s | 0.2 GB | 48 s, 4.1 GB |
| 100 events, rate uniform on 0% to 6%, 4 points, money step $3,000 | 19,796 | 4 | 6 s | 0.2 GB | 54 s, 4.7 GB |
| 100 events, rate uniform on 0% to 6%, 16 points, money step $10,000 | 8,257 | 16 | 9 s | 0.2 GB | 90 s, 6.6 GB |
| 10 events, certain 3% inflation, automatic step ($20) | 108,766 | 1 | 1.1 s | 0.1 GB | 11 s, 1.1 GB |

What this shows:

- **What was wrong, and what changed** (measured on the single-pass path before ticket #104 split it into stages; there steps 1 to 3 ran once and the stages now repeat them for each inflation point, see "The entry point"). Every spend was an array of the whole money grid (8 bytes a point, `events * 2 * periods * scenarios` of them), and every convolution an FFT of the whole grid (0.13 to 0.74 s on 2^20 to 2^22 points; about 6,000 of them a scenario). A spend of one event in one period with a certain cost is non-zero on a few thousand points, so `forecast()` now builds one period at a time, carries each spend as a window, scales and convolves windows (steps 3 to 5, "Windows"), and lets each go. The memory no longer has the factors `scenarios`, `periods` or `events` times the grid, and each FFT is as long as its windows. The 100-event portfolio at the automatic step now fits a 16 GB machine, with a certain rate and with 16 uncertain-rate scenarios. What is left is the blended `Pmf` of each period and view (62 of them for the 31 periods the 30-year horizon makes, 8 bytes a point: 0.6 GB at 1.24 million points, 1.4 GB at 2.9 million), which grows with the money grid and the periods, and the windows of one period (events times their length), which grow with the spread of the costs: a window of a spread-out cost (lognormal, say) is much longer than a certain cost's, and a 100-event portfolio of those at the automatic step used up to 5.9 GB in a review of the PR (not rerun here). The 16-scenario case takes 130 s because each scenario's convolutions run again (60 views and periods times 16 scenarios, about 0.14 s each).
- **Trimming.** `forecast()` cuts `settings.tail_trim`, by default `min(tail_tolerance * 1e-3, 1e-12)`, of probability from each end of every event's window (and of the squares of its units). Without it the automatic-step case with a certain rate took 25 s instead of 17 s (measured on a busier machine than the table's), so trimming saves about a third there, and at the coarser steps $600 and $3,000 it saved nothing measurable. `convolve_windows` alone loses at most `4 * trim * sum(quantities)` (measured at most 0.43 times that, for one event with a thin-ended window); `forecast()` trims each window a second time when it is built, so the per-period view loses at most `6 * trim * sum(quantities)`, in the tails (the cumulative view priced by date was measured at 8 times `trim` for a lifetime of about 8 years and up to about 200 times for one replaced many times, about 2e-10 of probability, with no practical effect). What it does to a quantile depends on how thin the tails are: with certain costs at the automatic step 31 of the 63,178 quantile entries of the forecast (all periods, both views) differ, each by one step ($20), and at $600 and $3,000 none does; with spread-out costs (lognormal, in a review of the PR, not rerun here) a quantile at 1 - 1e-9 moved up to 7 steps, and the far end of the table more, so the top levels of the table are read with that cut. With `tail_trim` 0 the per-period quantiles stay within one step of the default's for certain costs (tested); the cumulative view, whose recursion trims at every bin, can move more at the far end of the table (a few steps in the tests, and up to over a hundred at the last entry, which is read where about 1e-10 of probability is left above it, in a review), so read the top levels of the cumulative table with that in mind. A `tail_trim` above the default raises the loss: the per-period bound is `6 * tail_trim * sum(quantities)`, and the cumulative view's loss grows with the replacements counted (measured at about 1 times `tail_trim` for 2 replacements counted, 8 times for 10, 97 times for 48 and 195 times for 81; the 2e-10 above is for the default trim, so it scales with `tail_trim`). The limit (stated above, in step 5's paragraph on `trim`) keeps the per-period bound within `tail_tolerance`; no case inside it failed the cumulative view's check that mass passing the grid is within tolerance (one with a trim of 1e-9 and three units did before the limit was set, with an error that named no setting). It is the `tail_trim` setting: `None` (the default) is the rule above, a number is the cut itself, and 0 turns trimming off (about half as much time again; see Measured, Trimming, for what it moves). `tail_trim` must be between 0 and `tail_tolerance`. A `tail_trim` no bigger than the default rule's value (`min(tail_tolerance * 1e-3, 1e-12)`, so an explicit `1e-12` at the default tolerance is the same as `None`) is always accepted, whatever the portfolio. A bigger one makes `forecast()` raise `ValueError` naming `tail_trim` if `6 * tail_trim * sum(quantities)` is more than `tail_tolerance`, so that the per-period loss bound stays within the tolerance the engine already allows; the default rule itself keeps today's behaviour and is never checked (its bound passes the tolerance from about 167 units at the default, as in the benchmark portfolio). `combine_spend` and `asset_spend` use `trim` 0 (only points that are exactly 0 go). About two thirds of the time that is left is FFTs inside `convolve_windows` (a profile of the 4-scenario uncertain-rate case).
- **Pricing by date costs time, and matters most for few assets (#80).** The same 100 events at the automatic step, run alone (`--assets 100`, with `--views cumulative` for the first and third rows): certain 3% inflation, cumulative view only, 122 s and 1.8 GB; both views 129 s and 2.2 GB; rate uniform on 0% to 6% with 16 points, cumulative only, 2,229 s (37 minutes) and 3.7 GB. (With a private grid of 4,096 points, `MONEY_POINTS` in earlier heads of this PR, the same runs took 59 s, 66 s and 638 s, but a long horizon or a high rate then read the early quantiles up to 57% off. These assets need 15,600 points for the median event and up to 29,900 for the largest with a certain rate, and with 16 scenarios all of them need more than 16,384, up to 65,200.) Before the cumulative view was priced by date (one factor) the same runs took 7.5 s and 0.5 GB, 14.7 s and 0.9 GB, and 80 s and 1.0 GB, so the cumulative view costs about 16 to 28 times as much. The recursion takes about 1.4 s for each event and scenario here, so the time grows with both (100 events times 16 scenarios is 1,600 of them). On this portfolio it moves the quantiles little: the cumulative P95 at the horizon goes from $4,623,040 to $4,639,480 (+0.4%) and the P99 from $4,740,180 to $4,763,500 (+0.5%) with a certain rate, and from $7,043,100 to $7,048,780 (+0.1%) and from $7,499,760 to $7,551,320 (+0.7%) with 16 scenarios, because a sum of 100 assets averages out most of one asset's gap. The gap is large for a few assets (7% to 29% at P95 and P99 in the cases of step 4). The ways to make it cheaper are a smaller `MONEY_POINTS`, a coarser `MAX_BINS` or `widest` (fewer scalings and convolutions, a coarser time), a larger `money_step` (129 s at the automatic $20 step and 44 s at $3,000, for the same 100 events and both views), fewer `inflation_points`, or doing the independent event and scenario pairs at once (step 4, Blending); of these only `money_step` and `inflation_points` are settings.

- **The money step is the caller's choice.** The automatic step (0.5% of the smallest mean cost) is the starting point, and `ForecastSettings.money_step` sets another. The right step depends on the use case; there is no single sweet spot. These runs (cumulative spend at the horizon, uncertain rate unless noted; amounts in dollars) show what a coarser step costs in accuracy and saves in time and memory. A step coarser than the automatic one raises every cost by up to a step (rounded up), so the expected spend and the quantiles move up by about the step over the smallest mean cost, per replacement:

| Portfolio | Money step | Money grid | Time | Peak memory | Expected | P50 | P95 | P99 |
|---|---|---|---|---|---|---|---|---|
| 100 events, $5,000 to $20,000, certain 3% | $20 (automatic) | 1,237,164 | 16 s | 0.9 GB | 4,348,506 | 4,346,820 | 4,623,040 | 4,740,180 |
| | $40 | 619,239 | 11 s | 0.6 GB | 4,351,860 (+0.08%) | 4,350,160 | 4,626,560 | 4,743,800 |
| | $100 | 248,574 | 6 s | 0.3 GB | 4,362,816 (+0.3%) | 4,361,100 | 4,638,100 | 4,755,600 |
| | $300 | 83,782 | 5 s | 0.3 GB | 4,398,260 (+1.1%) | 4,396,500 | 4,675,800 | 4,794,000 |
| | $1,000 | 26,125 | 5 s | 0.2 GB | 4,537,336 (+4.3%) | 4,536,000 | 4,822,000 | 4,943,000 |
| 10 events of 50 units, $5,000 to $20,000, rate uniform on 0% to 6%, 16 points | $61 (automatic, widened to fit 2^22 points) | 4,192,851 | 35 s | 2.2 GB | 19,992,003 | 19,000,915 | 30,544,939 | 32,069,756 |
| | $100 | 2,560,051 | 26 s | 1.4 GB | 20,012,926 (+0.1%) | 19,020,800 | 30,577,400 | 32,103,900 |
| | $400 | 653,351 | 8 s | 0.4 GB | 20,293,167 (+1.5%) | 19,287,200 | 31,006,800 | 32,555,200 |
| | $1,600 | 173,551 | 4 s | 0.2 GB | 21,486,940 (+7.5%) | 20,420,800 | 32,836,800 | 34,476,800 |
| 5 events, $200,000 to $800,000, rate uniform on 0% to 6%, 16 points | $500 (automatic) | 144,869 | 2.8 s | 0.1 GB | 5,569,467 | 5,232,000 | 9,218,500 | 10,730,000 |
| | $2,000 | 36,361 | 1.1 s | 0.1 GB | 5,580,350 (+0.2%) | 5,240,000 | 9,238,000 | 10,750,000 |
| | $8,000 | 9,269 | 0.7 s | 0.1 GB | 5,625,014 (+1.0%) | 5,280,000 | 9,320,000 | 10,840,000 |
| | $32,000 | 2,408 | 0.6 s | 0.1 GB | 5,866,416 (+5.3%) | 5,504,000 | 9,728,000 | 11,328,000 |

Each portfolio's first row is the automatic step; the others are a caller's `money_step`. The error of a coarser step is the rounding of each replacement's cost up to a step, so it grows with the step over the cost and the number of replacements: the quantiles move by about the same fraction as the expected spend. A $1,000 step on costs of $5,000 to $20,000 is +4.3% and a $32,000 step on costs of $200,000 to $800,000 is +5.3%, while $300 on the first portfolio is +1.1% and takes about a third of the memory of the automatic step. A caller who wants accuracy takes the automatic step or a finer `money_step` where it fits (up to 2^22 points); one who wants a quick answer for a big portfolio takes a coarser one, and what it costs is in this table.

The time budget test (`tests/compute/domain/test_pipeline_budget.py`) runs the case of the $3,000 row and fails above 240 s, about five times what it takes now (44 s, most of it the cumulative view priced by date) and about twenty times what it took in #41. It guards against a large regression, not against a small one; the figures above are for people, and are not checked.

**Time-step accuracy** (ticket #42; `tests/compute/domain/test_time_step.py`, run by pytest). These are measurements for the listed cases with annual reporting periods, not ceilings: the drift grows with the total number of replacements (more units, shorter lifetimes), with younger off-grid ages and with shorter reporting periods (below). Fourteen cases without inflation are forecast at each `time_step` and compared with one daily simulation of 200,000 paths: the oracle's nine and three more aged 1, 731 and 1,100 days (these twelve, with at most three units for each event, six in all, and about five replacements per unit, are "typical") and two with many replacements (a lifetime of two years over twenty, four or ten units, about ten replacements per unit). Inflation is left out: its gap in the quantiles (step 4) is another error. The mean is the gap of a coarse step's expected spend from the daily step's, as a share of the daily one (the daily step has no sampling noise and is inside the oracle's tolerance (0.6% plus four standard errors) of the simulation, so this does not depend on the seed; periods whose daily mean is under 1% of the final cumulative mean, or 0.1% for the per-period view, and a last period that the horizon cuts shorter than 30 days, are skipped). `drifts()` (in `monte_carlo.py`) measures each quantile with the simulation's noise (four standard errors) taken off, as the probability by which it is off (the engine's amount sits in the simulation between two probabilities, and the drift is how far the level lies outside them), in percentage points (pp), split by direction because a quantile that is too high can only drift by `1 - level`. Worst drift measured over the cases of a class (same seed and paths as the oracle). The test holds each figure to a bound per level and direction (`BOUNDS`) of about 1.4 to 2.3 times it, and 0.1 to 0.2 pp where it is 0 or a few hundredths of a pp; the mean of the asset aged 1 day has bounds of its own (`YOUNG_MEAN`: 15% and 30% at `MONTH`), and the other typical cases at `MONTH` are held to 7% and 12%, above their worst of 4.7% cumulative and 8.1% per period (the quantile figures depend on the seed: another seed moves them by up to about 0.25 pp where they are under 1 pp, and by a few tenths where they are several pp):

| Step | Cases | Mean, cumulative | Quantiles, cumulative, engine low (P50 / P90 / P95 / P99) | Mean, per period | Quantiles, per period, engine low |
| --- | --- | --- | --- | --- | --- |
| `DAY` | all | inside the oracle's tolerance (0.6% plus four standard errors) | 0.03 pp (engine high; the oracle's band) | inside the oracle's tolerance (0.6% plus four standard errors) | 0.00 pp |
| `WEEK` | typical | 4.9% | 0 | 4.9% | 0 |
| `WEEK` | many replacements | 0.81% | 4.1 / 1.85 / 0.84 / 0.11 pp | 1.2% | 0.31 / 0 / 0 / 0 pp |
| `MONTH` | typical | 10.2% (age 1 day; 4.7% at 731 days, 2.8% for 1,100, 1.7% for an uncertain age, and the other eight cases under 1%) | 0.22 / 0.28 / 0.23 / 0.02 pp | 21.2% (age 1 day) | 0 |
| `MONTH` | many replacements | 2.1% | 19.2 / 12.5 / 8.5 / 3.1 pp | 3.7% | 2.2 / 0.67 / 0.17 / 0.15 pp |

The typical `WEEK` mean of 4.9% is the case of a Weibull with a three-year delay aged 365 days; the other typical cases at `WEEK` are under 3.5% (the age of 1 day, 3.4% per period). Engine too high: 0 to 0.04 pp everywhere (the skipped one-day stub of a 25-year horizon is 0.88 pp too high at P99). The bounds leave out a certain lifetime that lands near a period end: a whole replacement then moves across the end (or in or out of the horizon), so a share of a period's spend is off by 100% (a test pins that the gaps are whole replacements). The error has three sources. Every lifetime is rounded up to a grid point, so the n-th replacement is late by about n half-steps (step 2): the mean falls short, and a quantile of a spend that many replacements pin down tightly (the many-replacement cases) moves by many pp for a small shift of the mean. An age that is not on a grid point is rounded up too (step 1), which brings the first replacement forward and pushes the mean above: this is the largest mean drift of the typical `MONTH` cases and is larger the younger the age (1 day is 10.2% of the cumulative mean and 21.2% of a period's, in the first year or two). And at the `WEEK` step with annual periods a period ends up to three days from its grid point, so a replacement near the end can fall in the neighbouring period (the roll-up paragraph above); with monthly reporting periods this rises to about 20% to 21% of the per-period mean (against the daily step) in the two cases measured at `WEEK` (about 9% at `MONTH`, worst in February). At `MONTH` with annual periods the period ends are within a day of a grid point and the per-period figures are the first two sources. The last step can run past the horizon and count a replacement there. The prototype's "about 1 percentage point" for monthly steps holds for the cumulative quantiles of the typical cases (under 0.3 pp) and is far short for many replacements (19 pp), and the mean of a young asset drifts by 10% or more. Use `DAY` where the reserve depends on a high quantile of many replacements or on the mean of young assets, and `WEEK` or `MONTH` for a first quick view.

**Tests:** the pipeline is tested directly in the domain, without the application layer. At a fine time step it must match a large Monte Carlo run on the same model, within tolerance. Distribution fits get round-trip tests, and known closed forms (an exponential lifetime gives a Poisson process) give exact checks. The `aggregate` library is a dev-only cross-check of the replacement counts at age 0, where its iid waits match ours (it has no delayed first lifetime, and it is heavy and fast moving, and its renewal function is in a private module). It sits in the `cross-check` dependency group, never in the runtime dependencies, and its test is skipped when it is missing. The Monte Carlo oracle (#19) is `tests/compute/domain/monte_carlo.py` (the simulator, `compare()` and `drifts()`) with its cases in `test_monte_carlo.py`; `drifts()` measures the error of the coarser steps (Time-step accuracy, above). The simulator plays the model out path by path: age and first lifetime given survival, later lifetimes, a cost at each replacement, the shared rates drawn once per path, and each replacement priced at the factor of its own date. It rounds each lifetime up to a whole day, as the daily grid does, and draws only `Generator.random()` uniforms, a seeded stream that NumPy does not promise to keep, but whose paths the tolerances do not depend on across versions. Every case runs 200,000 paths from one seed, and the file takes about 2 to 4 minutes of CPU time (about 80 s on 4 cores). `forecast()` is run at daily steps and compared in the expected spend of every period (per period and cumulative; within 0.6% plus four standard errors, since costs are rounded up to the money grid) and in the P50, P90, P95 and P99 of every period (inside a band of four standard errors around the level in the simulation, plus 1%). The plugins give only certain costs and rates and Dirac and Weibull lifetimes the oracle can sample (lognormal is not covered), so `monte_carlo.py` adds stand-in families (a Weibull cost, uniform lifetimes, a uniform rate); the cases cover age conditioning (certain, Weibull and delayed lifetimes, certain and uncertain age), quantity, category offsets and several events together. Without inflation nothing beyond that is allowed. With inflation the known gap of step 4 is allowed in the quantiles only, never in the expected spend: 2% either way for per-period quantiles (5% for one uncertain rate shared by several units), and 3% for cumulative quantiles, which are priced by date (`test_dated.py`, and the inflation cases of `test_monte_carlo.py`: the table of the oracle, the other cases of issue #80, and early failures; measured, beyond the simulation's own noise band of four standard errors, at most 0.6% in 13 of the 16 cases, 1.7% for 40 years at a rate uniform on 0% to 15%, 2.4% for one uncertain rate shared by several events (certain lifetimes, priced by count: the gap of the 16-point rate rule, not of the pricing by date) and 3.4% for 80 years at 5%; the test allows 3% plus the 1% of rounding), and for long horizons and high rates: 60 years at 5% (shape 3, scale 6 years), 80 years at 5% (shape 2, scale 2 years), and rates uniform on 0% to 15% over 30 and 40 years (shape 3, scale 8 years, 5% allowed on the per-period quantiles for the rate's own gap, 3% on the cumulative ones). `test_dated.py` also checks that the cumulative mean is the sum of the period means at every period end (to 0.2%) for lifetimes that fail early, are replaced many times, sit on a few days or are certain, and that the recursion counts a run of replacements at once exactly. The comparison also has to fail for a model that differs by 2% in cost, half a year in lifetime, a unit or a year of age, and a test checks that. The same oracle is run through the public entry point in `tests/test_end_to_end.py` (#24): drafts through `build_forecaster().forecast()` (one Weibull asset, many aged identical units, mixed categories with inflation), with the allowances above (no new kind; the mixed-categories case now needs none beyond the 3% of the cumulative quantiles), plus one uncertain-rate case through the same `ForecastService` with the oracle's kernels, because no registered family is a rate. That file also holds the "arrays don't escape" walk. Property tests (#43) in `tests/compute/domain/test_properties.py` draw random portfolios (Hypothesis, a `dev`-only dependency, a fixed number of examples per property, no example database) and check that lifetime probabilities add up to at most 1, every distribution function never decreases, `quantile` and `cdf` are inverses, and the expected spend of the periods adds up to the expected cumulative spend. A counterexample found by a longer search is kept as an `@example` in the test.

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

A preset whose life and cost come from different documents or pages gives `source` as a list, one entry per source document, each saying what it backs. A document may appear twice when different pages back the lifetime and the cost:

```yaml
    source:
      - { title: "<life source>", url: "<url>", retrieved: 2026-12-26, covers: [lifetime] }
      - { title: "<cost source>", url: "<url>", retrieved: 2026-12-26, covers: [cost] }
```

- Every assumption has the same shape: `family`, `params`, an optional `fitted_from` and an optional `estimate` note (below). The adapter parses unit strings (`7.0y`, `25000 USD`), builds the distribution with the shared base lookup (`build_distribution(family, params)`), so no YAML reaches the domain. The adapter reads `presets.yaml` in each root it is given (a root is an `importlib.resources` folder, so packs work from an installed wheel). It checks everything when it is created and raises `PresetFileError`, which names the file, the preset id and the field, for a non-string `version`, a missing `source`, an unknown family, a malformed unit string or an unknown field. It also rejects a repeated YAML key, a duplicate pack name and a duplicate preset id within a pack. Rules about the values themselves live in the domain, not the adapter: `Preset` rejects a lifetime in money, a cost in time, or a cost whose `fitted_from` is in another currency than its params, and `PresetOrigin` rejects a `fitted_from` that is out of order or mixes currencies, and sources that between them leave the lifetime or the cost uncovered, and `Source` rejects a `covers` that is empty or names something other than `lifetime` or `cost`; the adapter turns those `ValueError`s into `PresetFileError`. `PresetCatalog.event_from()` raises `ValueError` if two packs offer the same preset id. `presets(pack)` raises `LookupError` for a pack it doesn't have.
- `PresetCatalog.event_from()` gives an `EventDraft` with those values and `origin` set. The caller can change any field, and anything still empty is filled from `Defaults` at forecast time.
- Every number needs a `source`. A single mapping backs both the lifetime and the cost unless it has `covers`. A list has one entry per source document and each entry has `covers`, a list drawn from `lifetime` and `cost`; together the entries must cover both, and `PresetOrigin.sources` holds them. When a shape is borrowed from another product (form (d)), its source is listed too, covering the lifetime. CI fails if a number has no source, like the tax-engine rule that datasets are copied as printed. `tests/test_preset_sources.py` loads every pack in `PACKS` and fails, naming the preset, for a missing or blank source field, an assumption no source covers, a blank estimate note, or a `fitted_from` that fitting again does not reproduce (P10, P50 and P90 within 1%, misfit at most 0.05; see Estimates). It cannot tell whether a figure ought to have been labelled an estimate; review does that.

### Conventions for pack authors

The rental pack set these; the general and trucking packs follow them.

- A pack names the categories its items need, so a caller can attach a category inflation layer to each (the rental pack uses `residential-building` for all of its items). Packs ship no inflation figures.
- `cost_as_of` is 1 January of the year the source labels its dollars with, or the first of the month when the source prices one month (the general pack's vehicle prices are December 2025, so 2025-12-01). The preset never moves a cost to another year; the engine inflates from `cost_as_of`.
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
| **(c2) A survival table** (the share of a cohort still in service at each age, printed per age, not as percentiles) | The author reads the ages where the printed curve crosses 90%, 50% and 10% still in service, by straight-line interpolation between printed ages, and stores them as `fitted_from`; `params` are the fit, subject to the same misfit limit of 0.05 (above it, the preset is not shipped as a fit). The note names the table and column used, how the source defines age and what the life measures (time until the item leaves service, not until its owner replaces it) | estimate (the percentiles are our reading, not printed) |
| **(d) A single average** | Estimate. The shape is borrowed from a sourced Weibull of a similar product, named in the note, and the scale is set so the mean equals the average (scale = (average - delay) / Gamma(1 + 1/shape), where the delay is 0 unless the borrowed Weibull has one, and then that delay) | estimate |
| **No published life figure** (only a warranty term, a regulatory minimum or a cleaning interval), **or a published range that other published figures show is far narrower than the real spread** | Estimate, an assumed wide range. The note names the anchor figure and its source, and says which of P10, P50 and P90 each came from: an anchor read as one of them (our reading, since a minimum or a term is not a stated percentile) and the rest chosen by the author as a width, with the reason; all three may be chosen when the anchor is a narrow range. This row takes precedence over the loose-range row below when its condition holds. Stored as `fitted_from` and fitted. Always labelled an estimate; used only when no published Weibull, percentiles, survival table or average exist. Why: leaving a large item out understates the reserve more than a wide, labelled assumption does | estimate |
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

**Estimates.** An assumption is an estimate when its YAML has an `estimate` note, which `YamlPresetSource` loads into `PresetOrigin.estimates`; one without a note is sourced. The note says what was assumed and how the spread was chosen, so a reviewer sees it next to the number, and a caller can show an "estimate" badge. The CI source check requires a non-blank note on every estimate and, for every assumption with `fitted_from` (lifetime or cost), that fitting it again gives a curve whose P10, P50 and P90 are within 1% of the stored `params` curve's, with a misfit of at most 0.05. It cannot tell whether a figure ought to have been labelled an estimate, and it does not check the figures used for (c), the percentiles read from a survival table for (c2) or the average used for (d) against the YAML; review does that.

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
| Calculation | Deterministic FFT renewal with convolution, in the compute hexagon's domain. Monte Carlo is the test oracle and the route to assets that affect each other |
| Dependence | Per-asset assumptions are independent. Shared ones (inflation's economy and category layers) are integrated as scenarios outside |
| Inflation | Three layers: economy-wide (default Dirac 2%), category offsets, asset-specific via the cost distribution. One uncertain rate in v1; persistence over time later |
| Distribution plugins | Every family is a plugin, Dirac included; the domain names none. Weibull and lognormal ship to prove the seam. The definition of each family is in the shared base; each plugin splits into a pure forecast half (fitting) and a vectorised numerics half |
| Defaults | Callers send drafts; `Defaults` (an application type, built in registrations) fills empty assumptions in `ForecastService`. No assumption has a default in the domain |
| Plugin wiring | Only `registrations` and `composition/compute_registrations.py` import plugins. Registries (families in the first, kernels in the second) are built fresh there; `PACKS` is an immutable module-level list. The factories inject them, as in tax-engine. No global registries |
| Cost | A distribution; presets use Dirac until there is data for a range |
| Published lifetimes | Weibull parameters as printed; P10/P50/P90 fitted (misfit at most 0.05); two stated percentiles solved exactly; a survival table read at 90%, 50% and 10% still in service (form (c2), an estimate); an average, an opinion range or an assumed wide range (no published life) is an estimate. A range's ends are never silently read as P10 and P90 (see Preset packs) |
| Lifetimes are time only | The engine has no miles input. A caller converts a mileage-based life with their own miles per year (years = miles / miles per year). A pack that converts source miles states the annual-miles assumption it used (see Preset packs) |
| Weibull delay | Optional `delay` on the Weibull plugin, default 0, so published fits are stored as printed. The fitter stays two-parameter and returns delay 0. A delay is not a warranty |
| Warranties | Not modelled in v1: no field, no preset warranty. A warranty is not the Weibull delay. The design to build when a source gives lengths is recorded under Warranties |
| Estimates | `PresetOrigin.estimates` maps an assumption to a required note; a blank note raises `ValueError` at construction, and the CI source check also covers the YAML |
| Output | Full per-period and cumulative distributions as quantile tables; the engine rolls up to the reporting period; risk levels are queries |
| Explanation | No text trace. Drivers are structured data on the result; fit misfit is on the `Fit` a fitter returns |
| Accuracy knobs | Public, with safe defaults |
| Architecture | Hexagonal, mirroring tax-engine: domain, application with ports, adapters, plugin packages, registrations, composition root |
| NumPy and SciPy | The numerics is the compute hexagon's domain. NumPy only there and in the numerics halves of the plugins; the forecast model never imports the compute hexagon; SciPy nowhere. Enforced by import-linter |
