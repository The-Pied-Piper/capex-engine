# Parallel forecast computation

Accepted by the owner on 2026-12-27. This is the reference design for milestone 8, “Two hexagons and parallel compute”. `docs/architecture.md` describes the engine as it is on `main`; this document is the design record.

This is the top-level design: what each piece is in hexagonal terms, who owns it, and what data crosses each boundary. It follows the 14-step flow the owner set on 2026-12-27: adapters convert between DTOs and domain values, and neither service ever sees a DTO. The module layout and the import-linter rules for it are at the end. Built so far: the shared base package (`capex_engine.base`, ticket #103): values, kinds, the distribution interface, the four family definitions (the fourth, the registered `uniform-rate`, came with ticket #123 by the owner's choice, so the uncertain inflation rate of the benchmarks is a real family) and the lookup. The values give and take a plain form since ticket #105: a duration as its days and money as its amount in the currency's smallest unit with the currency code, both as decimal text that keeps every digit, and a rate as a number. The compute hexagon is built too (`capex_engine.compute`, ticket #104): the three stages as entry functions over compute requests and results, the driver port for computing stages, the driven port for keeping stage results, the compute service, the folder stage results store and the compute registrations and factory. The packets (`capex_engine.packets`: `dto` and `wire`, with the version number and the shared base's fingerprint), the compute-side packet mapping, the packet worker and the worker entry point (`composition.worker_main`) are built too (ticket #105): a worker started with `python -m capex_engine.composition.worker_main <folder>` answers one packet on standard input with one result on standard output. A packet is `{"version": 3, "type": ..., "body": ...}`; a refusal is `{"version": 3, "type": "refusal", "body": {"reason": ...}}`, and a failed packet result is type `failed` with an `error`. The forecast side's work is built too (ticket #106): the work units, the work breakdown and the assembly in the forecast domain, the driven port for getting work units computed, `ForecastService` on that port, the forecast-side packet mapping, the worker-process dispatcher and the forecast factory. A forecast is computed by worker processes on the local machine, one fewer than the cores at a time by default, and the old single-process path, the temporary runner and its port are gone. The two hexagons never import each other, with no exception. Ticket #107 moved the code to the final layout below (`capex_engine.forecast`, the three declared driver ports, the distribution catalog, empty package files) and put 83 of the import contracts into `pyproject.toml` (the nine that name the adapters came with ticket #108); `docs/architecture.md` now describes `main`. The request, preset and distribution adapters and their dataclasses are built too (ticket #108: `capex_engine.api.dto`, `adapters.forecast.driver`), and `pyproject.toml` holds all 92 contracts of the design file.

## Terms used

The hexagonal terms are from Cockburn and Garrido de Paz. The DTO is from Fowler. Layers, bounded contexts, shared kernel and published language are from Evans. The hexagonal pattern itself says nothing about layers. Having a domain and an application layer inside each hexagon is this project’s choice.

| Term | Meaning |
| --- | --- |
| Hexagon | The business logic and its ports. In the sources it depends on no adapter and no technology. Here each hexagon also uses the shared base, and the compute domain uses NumPy, as explained under Against zero violations |
| Driver port | An interface the hexagon owns and implements. It is the hexagon’s API |
| Driver adapter, or inbound adapter | Converts an outside request into a call on a driver port, and converts the answer back |
| Driven port | An interface the hexagon owns and calls, named for its purpose |
| Driven adapter, or outbound adapter | Implements a driven port with a specific technology |
| Composition root | The code that builds and connects the hexagon and adapters of one process |
| DTO | A plain object that only carries data. This design has two sets. The packets carry work between the two processes. The request and response dataclasses of the three forecast driver adapters, such as ForecastRequest and ForecastResponse, carry a call into an adapter and its answer out. The adapters’ error types sit with them. No DTO reaches a service or a domain |
| Published value | An immutable value of a hexagon that a port names in its signature. Most live in the domain. The forecast inputs, which are the events and settings that the forecasting port takes, live in the application layer. They are domain values, and are not the ForecastRequest dataclass. An adapter may build and read published values, and nothing else of a domain |
| Published language | A documented language that one bounded context offers, which others translate into and out of |

## The data flow

The owner set this flow. Each step names the piece that does it.

1. The forecast inbound adapter receives a request DTO. The engine ships this adapter, called the request adapter here. Its request DTO, ForecastRequest, is a simple frozen dataclass that holds only text, numbers and dates, with money in the currency’s smallest unit. It is tied to no transport and no framework. The way of being called that this adapter serves is a plain Python call with plain data. capex-service is the driver actor: its API handler receives a JSON POST, fills in a ForecastRequest, and calls the adapter. That handler touches no domain value. The other two inbound doors work the same way, each with its own adapter and its own simple dataclasses: the preset adapter for browsing presets and the distribution adapter for describing distributions. The owner decided this on 2026-12-27.
2. It converts the DTO into the forecast inputs, which are published values of the forecast hexagon made of events and settings, and calls the driver port for forecasting. It gets each distribution from the shared base’s lookup by family name. If a value is rejected by its own type, the adapter raises its own invalid-request error, which names the field. If the forecast itself fails, it raises its own forecast-failed error. Both error types are defined beside the dataclasses, so a host needs nothing else from the engine to handle them. The driver port for forecasting declares its own errors in its own module, one for inputs the hexagon rejects and one for a forecast that failed, and the adapter maps the first to invalid-request and the second to forecast-failed. The preset adapter and the distribution adapter raise the same invalid-request error, for an unknown preset or for named values a distribution rejects.
3. `ForecastService` has the forecast domain break the request down into work units, and passes them to its driven port. The composition root decides which outbound adapter stands behind that port.
4. The outbound adapter converts each work unit into one work packet, a DTO, and sends it to the compute side.
5. A compute inbound adapter receives the work packet.
6. It converts the packet into a compute request, which is a published value of the compute domain, and calls the driver port for computing stages.
7. The compute service has its domain run the calculation.
8. The compute service returns a compute result, also a published value.
9. The compute inbound adapter converts it into a result DTO.
10. The result DTO travels back to the forecast outbound adapter.
11. That adapter converts it into a work unit result, a published value of the forecast domain, and returns it through the driven port.
12. `ForecastService` has its domain put the results together into the forecast.
13. The service returns the forecast to the inbound adapter.
14. The inbound adapter converts it into a response DTO, also a simple frozen dataclass, and returns it to its caller.

No domain value crosses between the two hexagons. Only packets do. Neither service, and neither domain, ever sees a packet.

The published sources set five conditions for these 14 steps. This design meets them as follows.

| Condition | How the design meets it |
| --- | --- |
| An adapter builds only types that a port publishes | Forecast inputs with their events and settings, forecast results, presets with their figures, work units, work unit results, compute requests and compute results are all named in a port signature. Import rules stop adapters from reaching anything else in a domain |
| Those types are immutable values | They are frozen values, as today’s events, settings and presets already are, made of text, numbers, dates, tuples and the shared base’s values. A distribution travels in them as the shared base’s definition, which checks itself when it is built. A compute request holds no grid and no array. The compute domain builds grids from it in step 7 |
| Adapters copy and do not decide | One work unit becomes one packet, field for field. Which assets go together, which inflation point and which report date are all decided in the forecast domain’s work breakdown |
| The packet DTOs belong to the compute side’s published contract | They live in their own package, outside both hexagons. Only the adapters that join the two sides import it |
| The answer leaves as a DTO | A notebook or a test that calls the driver port directly has no steps 1, 2 and 14. Otherwise it is step 14, done by the engine’s request adapter |

## Two hexagons in one package

|  | Forecast hexagon | Compute hexagon |
| --- | --- | --- |
| Purpose | Takes a forecast request and returns a forecast | Runs one stage of the calculation for one compute request |
| Driver ports | For forecasting. For browsing presets. For describing distributions | For computing stages: size the grids, price the assets, total a report date, discard a run |
| Application services | `ForecastService`, `PresetCatalog`, and a distribution catalog | Compute service |
| Domain | Portfolio, events, settings, report periods, results. Also the work units, their results, the work breakdown and the assembly of the forecast | Grids, FFTs, the calculation. Also the compute requests and compute results |
| Driven ports | For getting work units computed. For reading presets | For keeping stage results |
| Driver actors | Users of the package: capex-service, a notebook, tests | The forecast hexagon, and tests |
| Driven actors | The compute hexagon. The preset pack files | A folder, or S3 |
| Part of the engine’s public API for forecasting | Yes | No |
| NumPy | Never | Inside its domain, as today |

Neither hexagon imports the other, in either direction. The owner chose this two-way wall. In Evans’ terms the compute side offers a published language, the work packets, and the forecast side’s outbound adapters map into it. Those terms are borrowed, since one team owns both sides. Shipping both hexagons in one package is a packaging choice that the sources leave open.

The forecast domain’s work units follow the compute side’s three stages closely. The driven port follows the compute side’s protocol too: a run is begun and ended, stage 1 returns only an acknowledgement, and a stage 2 unit names stage 1 results by key. This resembles Evans’ conformist, except that the types are copied and not shared. The sources allow it: a driven port deals in the information sent to and received from its actor. That is a choice, made because the owner wants the forecast service to plan the work. The two domains may not share these types, so each side keeps its own.

## The shared base package

Both hexagons import one small third part of the engine, the shared base, and it imports neither of them. Evans calls this a shared kernel. The owner chose it so that each distribution’s rules are written once.

| In the shared base | Not in it |
| --- | --- |
| The basic value types both sides use: duration, money, currency, rate, and the kinds a parameter can have. Each value gives and takes its own plain form: a duration as its days and money as its amount in the currency’s smallest unit with the currency code, both as decimal text that keeps every digit (days need not be whole, and the stage 1 key hashes the digits), and a rate as a number | NumPy, grids, FFTs and everything that works on arrays. They stay in the compute domain |
| Each distribution family’s definition: an immutable value with its family name, its typed parameters and its validity rules | Portfolios, events, settings, report periods and results. They stay in the forecast domain |
| The interface every definition meets, with the single-number functions that define what the distribution means. Through it a definition also gives its family name and its named values, and `kinds_of` gives their kinds (a function over the interface, so a definition written outside the base, such as a test double, needs no extra method). That is what a mapping writes into a packet and what the compute side hashes for a key | Work units, compute requests, packets and every other type that exists for a port or for the wire |
| A fixed lookup that picks the family by its name and builds the definition from typed values. The definition checks itself as it is built | Fitting, reading files, presets. They stay in the forecast hexagon |

It has no ports, no services, no I/O, no clock, and no NumPy. The lookup is a fixed table, and no composition root fills it. Four places call it, each where a distribution arrives as a name and values: the forecast hexagon’s distribution catalog, the compute-side packet mapping, the YAML preset adapter, and the request adapter in step 2. In the forecast hexagon only the distribution catalog imports it. No domain module and nothing in the compute hexagon imports it. The caller passes a family name and typed values, the lookup picks the family, and the definition checks itself as it is built. The code of every rule stays in the shared base or a hexagon. An adapter that gets an error from it turns the error into its own reply.

Outside itself, a hexagon depends on two things only.

- **The shared base**, for both hexagons. Evans names a shared kernel as a legitimate relationship between two contexts.
- **NumPy**, for the compute domain and the numerics plugin halves, as today.

Its costs: a change to it affects both sides, so both hexagons’ tests run on every change. Both sides must run versions that agree on every family name, parameter name and validity rule, which matters when they are deployed separately, as with a Lambda. The packet version number guards this. Adding a distribution family edits the shared base, both plugin halves and both registrations. And because the lookup is fixed, a family that exists only in a test cannot be sent in a packet.

The largest change in this design is on the compute side. Today the numerics takes portfolios, events, inflation models and settings from the forecast domain. After the split it takes only its own compute requests and the shared base.

## The data types that travel

| Type | Owner | What it is | Who may touch it |
| --- | --- | --- | --- |
| Work unit, work unit result | Forecast domain | Published values of the driven port for getting work units computed. One kind for each stage. A unit says everything the compute side needs: the assets, the distributions through the shared base’s distribution interface, the inflation point, the dates, the settings. A stage 2 unit names the stage 1 results it needs, by the keys their acknowledgements carried | The forecast hexagon, the forecast-side packet mapping, and each forecast outbound adapter for the types in its port method |
| Work packet, packet result | The compute side’s published contract. Its own package, outside both hexagons | DTOs of text, numbers and tuples, one pair for each stage, a discard message for a run with its result (`DiscardPacketResult`), a failed packet result, and a refusal reply. They carry a version number. With their byte form they are the compute side’s published language | The two packet mappings, and the adapters that send and receive packets |
| Compute request, compute result | Compute domain | Published values of the driver port for computing stages. The same information as the packet, as typed values: shared-base durations, money and distributions. No grid and no array | The compute hexagon, the compute-side packet mapping, and each compute inbound adapter for the types of the port it calls |

The published language states everything the two sides must agree on.

- The packets and results, with a version number, and the form of every value: durations in days, money in the currency’s smallest unit with its currency code, rates and probabilities as plain numbers, dates as text. A money-grid step is a plain number in the currency’s smallest unit. Durations and money are decimal text, as the shared base’s values write them, so a value comes back with the digits it went with (ticket #105 chose this over whole numbers, because a duration such as 2556.75 days is not whole). The version number also covers the shared base: a change to any family name, parameter name or validity rule raises it. A test compares a fingerprint of the shared base’s family names, parameter names and kinds with a constant kept beside the version number, since the packets may not import the shared base. A change to a validity rule is not caught by that test and must be caught in review.
- How a distribution is written in a packet: its family name and its named parameters as plain values, each with its kind. The compute-side mapping builds the definition through the shared base’s lookup. If the definition rejects its values, the mapping itself returns a failed packet result that carries the error, so every compute inbound adapter answers the same way and none needs to import the shared base.
- The run id, plain text that names one forecast run, and the discard message for a run.
- How a failure is reported as data in a result. There are two kinds: a calculation that failed in the compute hexagon, and a packet that was well formed but held a value its own type rejected.
- The refusal reply, for a packet whose version the receiving adapter cannot read, or whose version it reads but whose body it cannot decode. The line between the two is fixed. Whatever the packet module can check on its own is a refusal: text that is not JSON, a missing or extra field, a JSON value of the wrong type, an unknown packet type. Whatever needs the shared base or a compute request type is a failed result: an unknown family or parameter name, a wrong kind, or a value its type rejects. The refusal has one form that never changes between versions. The version number is a top-level field of every packet in every version, and the compute inbound adapter checks it before it decodes the body into a DTO. The compute hexagon knows nothing of packets or versions. On the forecast side the outbound adapter turns a refusal into the driven port’s one error.

The byte form is JSON text. The owner chose it. Step Functions passes JSON to a Lambda as it is, and a local worker reads it from its standard input. The large stage 1 results never travel: they stay in the compute side’s store.

## One pair of adapters for each way of running

The owner expects one outbound adapter on the forecast side and one inbound adapter on the compute side for each way of running, each wired by a composition root.

| Way of running | Forecast outbound adapter | Compute inbound adapter | Composition root of the compute process | Where it lives |
| --- | --- | --- | --- | --- |
| Local worker processes | Worker-process dispatcher | Packet worker | Worker entry point | The engine |
| AWS | Step Functions dispatcher | Lambda handler | The Lambda’s main | capex-service |
| GPU, later | Not designed | Not designed | Not designed | Not designed |
| Same process, for tests | In-process dispatcher | None. It calls the compute driver port itself, through the compute mapping (a test-only mode for families that are not in the lookup skips both mappings) | The test | Tests only |

Every forecast outbound adapter uses the same forecast-side packet mapping, and every compute inbound adapter uses the same compute-side packet mapping, so each translation is written once.

The owner noted that a GPU would probably also need its own implementation behind an interface in the compute domain. That is kept out for now.

## The pieces

| Piece | Hexagonal term | Owner | What it does |
| --- | --- | --- | --- |
| For forecasting | Driver port | Forecast hexagon | `forecast(...)`. It takes the forecast inputs and waits for the answer. The inputs are made of the events and settings the port names, with distributions as definitions, as today. Today the port is the service class, undeclared |
| For browsing presets | Driver port | Forecast hexagon | The preset catalog, as today, now declared |
| For describing distributions | Driver port | Forecast hexagon | Listing the families and the values each needs, building a distribution from named values, writing one out, and fitting one to figures. The figures type is a published value in its own domain module, apart from the fitting logic. Implemented by a small application service, the distribution catalog |
| `ForecastService` | Application service | Forecast hexagon | Builds the portfolio from the request’s events, has the domain break the work down, gets each stage’s work units computed through its driven port, and has the domain build the forecast |
| Work breakdown | Domain logic, pure functions | Forecast domain | Decides the work units from the portfolio, the settings, the stage 0 result and, for stage 2, the stage 1 acknowledgements: which assets go together, which inflation point, which report date |
| Bundle size | Configuration value | Forecast hexagon | How many assets go in one stage 1 work unit. Given by the composition root |
| Forecast domain | Domain | Forecast hexagon | Portfolio, events, settings, report periods, results, presets, work units and their results. Its assembly functions build and validate the `ReserveForecast` |
| For getting work units computed | Driven port | Forecast hexagon | `begin()` gives a run id. `compute(run, units)` gives the results and waits for them. `end(run)` says the run is over. A calculation that fails comes back as a result marked failed. So does a packet the compute side found well formed but invalid, with its own reason. That can only come from a version mismatch or a fault in a mapping, so the forecast service stops the forecast with an error and still ends the run. The port’s one error type is for units that could not be delivered or answered at all |
| For reading presets | Driven port, as today | Forecast hexagon | Used by `PresetCatalog` |
| YAML preset source | Driven adapter, as today | Forecast side | Reads the pack files and builds the presets the port names, as today. It gets each distribution from the shared base’s lookup. Figures a preset was fitted from are copied in as figures values. The adapter fits nothing |
| For computing stages | Driver port | Compute hexagon | One operation for each stage, each taking that stage’s compute request and giving its compute result. One more discards a run’s stored results |
| Compute service | Application service | Compute hexagon | Has the domain run the stage, keeps or loads stage results through its driven port, and returns the result. A failed calculation becomes data in the result |
| Compute domain | Domain | Compute hexagon | Compute requests and results, grids, FFTs, the calculation. It builds its grids and arrays from the compute request. It no longer imports the forecast domain |
| For keeping stage results | Driven port | Compute hexagon | Saves and loads a stage result in plain form, bytes with their shape, under a run id and a key, and removes everything under a run id. The numerics value writes and reads its own bytes, so no array crosses a port. The compute hexagon derives the key from the request’s content with a standard-library hash that gives the same key in every process. The stage 1 acknowledgement carries the key, and a stage 2 unit names stage 1 results by it. A stage 1 result is kept as one item for each view and report period, not as one whole: the compute hexagon derives the key of an item from the stage 1 key, the view and the period end (`<key>-<view>-<index of the period end>`), so a stage 2 unit loads only the one item of each stage 1 result that it totals. The port itself is unchanged (`save` and `load`), and so are the acknowledgement and the packets. The owner chose this on 2026-12-30 (ticket #121) |
| Distribution plugin | Two domain extensions in one folder | One file for each hexagon | The forecast half adds what only that side needs, such as fitting. The numerics half turns a definition into numbers on a grid. Each half imports the definition from the shared base. The halves never import each other |
| Work packets | Published language, DTOs | Compute side’s contract, outside both hexagons | The packet and result DTOs, and their byte form |
| Forecast-side packet mapping | Translator shared by the forecast outbound adapters | Forecast side’s adapters | Turns one work unit into one packet and one packet result into one work unit result, a refusal into the driven port’s error, and the end of a run into the discard message. It decides nothing |
| Compute-side packet mapping | Translator shared by the compute inbound adapters | Compute side’s adapters | Turns one packet into one compute request and one compute result into one packet result. It builds each distribution through the shared base’s lookup, and returns a failed packet result if a value is rejected by its own type. It decides nothing else |
| Worker-process dispatcher | Driven adapter | Forecast side, in the engine | Implements the driven port for getting work units computed. Makes the run id. For each batch it maps the units to packets, spawns workers, sends the packets as bytes, reads the results, maps them back, and lets the workers exit. The worker count, the name of the worker entry point, the folder the workers keep stage results in, all as plain text, and the environment the workers start with are given by the composition root. The dispatcher passes the folder to each worker as an argument, and the worker entry point gives it to the store adapter |
| Packet worker | Driver adapter | Compute side, in the engine | Runs in a spawned process. Reads the version number, and writes a refusal back if it cannot read that version or cannot decode the packet. Otherwise it has the mapping turn it into a compute request. If the mapping returns a failed packet result instead, the worker writes that back and does not call the port. Otherwise it calls the driver port, and maps and writes the result back |
| Folder stage results store | Driven adapter | Compute side, in the engine | Implements the port for keeping stage results on a folder. It writes the plain form it is given and reads it back |
| Registrations | Part of each composition root | One list for each hexagon | Lists the plugin halves that hexagon uses: the forecast side's list gives the halves that fit, the compute side builds its kernel registry |
| Factory functions | Part of the composition root | Engine | Build a wired hexagon from the adapters they are given, with local defaults |
| Worker entry point | Composition root of a local worker process | Engine | Builds the compute hexagon, its store adapter and the packet worker, and starts the worker |
| A host’s main | Composition root of a host process | capex-service’s API, a notebook, a test | Calls the forecast factory, which builds the forecast hexagon and the request adapter in front of it. The factory hands back the three inbound adapters and the three driver ports. capex-service’s API handlers use only the adapters. A notebook or a test may call the driver ports directly with domain values. A host’s main never builds the compute hexagon. In capex-service the main also builds the AWS dispatcher and passes it to the factory |
| Step Functions dispatcher, Lambda handler, S3 store, Lambda’s main | Driven adapter, driver adapter, driven adapter, composition root | capex-service | The AWS pair, with the same two packet mappings |
| In-process dispatcher, test doubles | Driven adapters | Tests only | The in-process dispatcher runs the compute hexagon in the same process, through both mappings (a test-only mode skips them for test-only families). A test double for each driven port returns prepared answers |

On one machine, each batch spawns its workers and they exit when it is done. No process keeps running. The number of workers is a setting on the local dispatcher, one fewer than the machine’s cores by default, so that many packets run at once. The threads each worker's maths libraries may use is another, one by default (ticket #122). The composition root reads the core count and the environment. If a forecast fails, `ForecastService` still ends the run. If the host process dies first, the run’s files are left behind, and removing such leftovers is not designed yet.

Stage 1 keeps its output in the compute hexagon’s store and returns only an acknowledgement, because the stage 1 results are too big to send back. Stage 2 loads from the same store only what it totals: stage 1 keeps its output as one stored item for each view and report period (chosen by the owner on 2026-12-30, ticket #121), and a stage 2 unit loads the one item of each stage 1 result that holds its period and view, never the whole result.

## The stages of one forecast

Steps 3 to 12 of the data flow run once for each stage.

1. **Resolve.** `ForecastService` fills in defaults, as today, and begins a run.
2. **Stage 0, size the grids.** One work unit describes every asset and the inflation distribution. Its result describes the grids in plain numbers.
3. **Break down the work.** The work breakdown decides the work units for stage 1, and which stage 1 units each report date needs.
4. **Stage 1, price the assets.** Each work unit covers a bundle of assets at one inflation point. The compute hexagon keeps the results under the run id.
5. **Stage 2, total each report date.** The work breakdown builds each stage 2 unit from the stage 1 acknowledgements, so the unit names its stage 1 results by their keys. Each work unit covers one report date and view. The compute hexagon loads, from each stage 1 result it names, the one stored item of its period and view, and returns plain percentile tables.
6. **Assemble.** The forecast domain builds the `ReserveForecast` from the work unit results.
7. **End the run.** `ForecastService` ends the run. The adapter passes that on as a discard, and the compute hexagon removes what it kept.

## Rules that follow

- A hexagon imports no other hexagon, no adapter, no packet and no composition root. Outside itself and the language’s own utilities it imports only the shared base, and NumPy in the compute domain.
- No domain module imports the application layer.
- Port names, port types and port errors name no technology.
- An adapter touches a hexagon only at a port and at the published values that port names. On the forecast side those are the forecast inputs with their events, settings and enums, the forecast result, the work units and their results, and the presets with their figures. On the compute side they are the compute requests and results.
- A published value is immutable. It imports only the shared base’s values and distribution interface and a short list of standard-library modules, and it holds no grid and no array. Events, settings, presets and figures may also import each other and the enums.
- An adapter converts and carries. It decides nothing, holds no business rule and does no wiring. The conversions of units, such as a duration to days, are done by the shared base’s values themselves.
- A forecast-side adapter never imports the compute hexagon, and a compute-side adapter never imports the forecast hexagon. They meet only at the packets.
- No adapter imports another adapter. The two packet mappings are library code that the adapters of one side share, and those adapters may import them.
- Only a composition root builds and connects. Each process has its own. The forecast side’s roots never import the compute side, so a forecast host never loads NumPy.
- Every driven port has a test double.

## Against zero violations

The owner wants zero hexagonal violations. These are the points a reader is most likely to question, with what the sources say about each.

- **NumPy in the compute domain and the numerics plugin halves.** Decided by the owner: it stays. The pattern keeps out what ties the application to the outside world, such as databases, files, networks and frameworks. Cockburn’s aim is that the application runs and is tested without its real devices and databases. Garrido de Paz writes that the hexagon has “no references to any technology, framework or real world device” and depends on nothing but “utilities of the programming lenguage”. He gives the aim as: “the hexagon is not allowed to touch real world technologies (files, databases, network, servers, ...)”. NumPy touches none of those. It does arithmetic in memory, so the compute domain still runs and is tested on its own. Cosmic Python says the same of a domain model: depending on a helper library is fine, and depending on an ORM or a web framework is not. An interface for the calculation is added when a GPU engine is actually built.
- **The shared base.** Chosen by the owner. It holds business values and rules and no technology. Garrido de Paz writes that the pattern says nothing about the structure of the inside of the hexagon, and Evans names a shared kernel as a legitimate relationship between two contexts. The sources leave it open.

* **Domain values in port signatures.** A port publishes its operations and the data types they manage. Here those are domain values, and no DTO reaches a service. An adapter may build them, because the code of each rule stays in the type itself. Cosmic Python’s web entry point builds a domain object and passes it to the service in the same way. The book names the cost: the service’s interface is then tied to the domain’s types, so a change to one of them reaches the adapters.
* **The work port follows the compute side’s stages.** A driven port deals in the information sent to and received from its actor.
* **Each packet mapping is library code shared by the adapters of one side.** It is not an adapter, and no adapter reaches another adapter.
* **Adapters import the shared base’s values, distribution interface and lookup**, and never a family module. Only the three forecast driver adapters, the YAML preset adapter and the two packet mappings import any of it, and of those only the request adapter, the YAML adapter and the compute-side mapping import the lookup.
* **Plugin halves sit in `distributions/`, beside the hexagon packages.** That is packaging. Each half is part of its hexagon, and it is the only code of a hexagon that imports a family module, and only its own family.
* **The request and response dataclasses sit outside the forecast hexagon.** They are DTOs of the inbound adapter, so they live in their own small package that imports nothing of the engine, and inside the engine only the three forecast driver adapters import it. A host imports that package and receives the adapters from the factory. Garrido de Paz defines a driver adapter as “converting a specific technology request into a technology agnostic request to a driver port”, and in his own example the port takes the plain DTO and the conversion happens inside the hexagon. Here the owner’s step 2 puts the conversion in an adapter, so that no service ever sees a DTO. The specific way of calling that this adapter serves is a Python call with plain dataclasses. No dependency rule is touched either way: the hexagon depends on nothing, and the adapter depends on the hexagon. The host’s API handler is part of the driver actor, not a second adapter, so no adapter calls another.
* **The in-process dispatcher used in tests** imports both sides, and the test builds both hexagons. Garrido de Paz leaves it open: such an adapter is driven by a port of one hexagon and drives a port of another, and he notes that it then has two responsibilities. It is the one exception to the rules that the two sides meet only at the packets and that a host never builds the compute hexagon.
* **The worker entry point is started by its name**, as text. The sources are silent on it.

## What changes in docs/architecture.md

- The engine is described as two hexagons. Today it is one.
- Driver ports are declared. Today the document says there is no separate inbound port.
- “Adapters never call services” is replaced by the rules above.
- The numerics stops importing the forecast domain. The value types and distribution definitions that both sides need move into the shared base. SciPy in kernels, which today’s document allows and no code uses, is no longer allowed.
- Registrations splits into one list for each hexagon.

## Decisions

Decided by the owner:

- The two services never use each other’s domain, in either direction, enforced by import-linter.
- A shared base package holds what both sides need. NumPy stays in the compute domain, and the shared base stays (see “Against zero violations”).
- The forecast call waits for the answer. The engine holds no job state.
- “n-1 work packets” is the number of packets running at once, set on the local dispatcher.
- The 14-step data flow above. Adapters build the domain values the ports name, as step 2 says. This flow replaces the owner’s earlier wording that the service produces the packets: the service produces work units, and the outbound adapter turns them into packets. One work unit becomes exactly one packet, so the adapter never groups work.
- One adapter on each side for each way of running, wired by a composition root.
- Version 1 uses the compute service only. A separate simulation service may come later.
- The byte form of a packet is JSON. No gRPC.
- The engine ships the forecast inbound adapter. Its request and response DTOs are simple dataclasses, and a host such as capex-service turns its JSON POST into the request dataclass. The request adapter may import only its dataclasses, the driver port for forecasting, the request type, the events, settings, enums and forecast result, and the shared base’s values, kinds, distribution interface and lookup. In capex-service the API handler imports only the dataclasses, the main program imports the factory, and the AWS adapters import what their twins in the engine import. The preset adapter may import only the dataclasses, the driver port for browsing presets, the forecast inputs, the presets, events, enums and figures, and the shared base’s values, kinds and distribution interface. The distribution adapter may import only the dataclasses, the driver port for describing distributions, the figures, and the same three parts of the shared base. The preset port names the forecast inputs because, as today, it can turn a preset into an event for a forecast. Neither adapter imports the lookup: the preset adapter only reads presets out, and the distribution adapter asks its port to build. The same goes for the AWS adapters in capex-service: each may import what its twin in the engine imports. The host’s repository needs an import rule that says so.
- Adding a distribution family edits the shared base: a new family adds its definition to the shared base, one line to the lookup, and its two plugin halves.
- capex-service builds no distribution. It names a family and its numbers in the request dataclass, and the engine’s request adapter gets the distribution from the shared base’s lookup, as the YAML preset adapter and the compute-side mapping do. The driver port for describing distributions keeps all its operations.
- The run id comes from `begin()`.
- The new import rules replace all of today’s contracts.

## Open points

1. **Process pool.** Settled by ticket #106: the dispatcher starts each worker itself (see "Choices made by ticket #106").
2. **Simulation.** The driven port for getting work units computed is shaped around this method’s three stages. A simulation service would most likely get its own driven port next to it.

## Module layout

This renames today’s `domain.model` to `forecast.domain` and today’s `domain.numerics` to `compute.domain`. These are the agreed names.

| Package | What it holds |
| --- | --- |
| `capex_engine.base` | The shared base: value types, parameter kinds, the distribution interface, one definition file for each family, and the fixed lookup |
| `capex_engine.forecast.domain` | The forecast domain, with `work_units` and `work_breakdown` |
| `capex_engine.forecast.application` | `ports.driver` (forecasting, presets, distributions), `ports.driven` (work computing, preset source), `services`, `inputs` |
| `capex_engine.compute.domain` | The compute domain, with `requests` and `results` |
| `capex_engine.compute.application` | `ports.driver` (stage computing), `ports.driven` (stage results), `services` |
| `capex_engine.distributions.<family>` | Two files: `forecast.py` and `numerics.py`, the two plugin halves |
| `capex_engine.packets` | `dto`, the packet and result DTOs, and `wire`, their byte form. Beside it, capex\_engine.api holds dto, the request and response dataclasses of the three forecast driver adapters, with their error types |
| `capex_engine.adapters.forecast` | `driven` (YAML preset source, worker-process dispatcher), driver (the request adapter, the preset adapter and the distribution adapter) and `packet_mapping` |
| `capex_engine.adapters.compute` | `driver` (packet worker), `driven` (folder stage results store) and `packet_mapping` |
| `capex_engine.composition` | `forecast_registrations`, `forecast_factory`, `compute_registrations`, `compute_factory`, `worker_main`, `preset_packs` |
| `capex_engine.packs` | Preset data, as today |

The in-process dispatcher and the test doubles live under `tests/` and are not linted.

## Import rules

There are 92 import-linter contracts (91 tested ones and the worker-main contract of ticket #105). The full file is `import-contracts.toml` in `docs/parallel-design/`. They replace all of today’s contracts, because today’s are written for one hexagon. The owner approved that replacement on 2026-12-27.

| Group | What the contracts enforce |
| --- | --- |
| Hexagons, shared base and packets | The two hexagons never import each other. Neither imports the packets, an adapter, a plugin half or a composition root. The shared base and the packets import only a written list of standard-library modules. Each hexagon imports only itself, the shared base and a written list of standard-library modules, plus NumPy in the compute domain. SciPy is nowhere. No file or process modules in the shared base, a hexagon or the packets |
| Inside each hexagon | A domain never imports its application layer. Services come above ports, and a new module fails until it is given a place. Driver ports and driven ports never import each other, and every ports package is closed to new modules. Each forecast port, and the forecast inputs module, names only a written list of domain modules. The work port names only the work units. Nothing in the two hexagon packages names a distribution family. A plugin half imports only its own family, and a composition root imports none. In the forecast hexagon only the distribution catalog imports the lookup, and nothing in the compute hexagon does. Events, settings, presets and figures import only each other, the enums and the shared base. The compute driver port names only the compute requests and results. The store port names no domain or shared-base type. Work units, forecast results, compute requests and compute results import only shared-base values, the distribution interface and plain standard-library types, so none can hold a grid or an array |
| Adapters | An adapter reaches a hexagon only at its ports and the published values those ports name. Only the dispatcher and the forecast-side packet mapping import the work units, and only the packet worker and the compute-side packet mapping import the compute requests and results. The YAML preset adapter imports the presets, events, enums and figures, and not the fitting logic. The request adapter imports only its dataclasses, the driver port for forecasting, the request type, the events, settings, enums and forecast result, and the shared base. The preset adapter and the distribution adapter are held the same way, each to its own driver port and the values that port names, and neither imports the lookup. No driver adapter uses another’s port, and the driver package is closed to new modules. Among the ports only the forecasting port and the preset browsing port name the forecast inputs. The request and response dataclasses import only plain standard-library modules, and inside the engine only these three adapters import them. Forecast-side adapters never import the compute hexagon, and compute-side adapters never import the forecast hexagon. Among forecast-side driven adapters only the dispatcher touches the packets or the mapping. The store imports only its driven port. No adapter imports another adapter, including adapters added later. The mappings import only the DTOs and not the byte form. Only the YAML preset adapter imports YAML. No adapter imports a plugin half or a pack. Among adapters only the three forecast driver adapters, the YAML preset adapter and the two packet mappings import the shared base, and never a family module. Outside the hexagons only the request adapter, the YAML preset adapter and the compute-side packet mapping import the lookup. Registrations and the pack list import no adapter. Adapters, composition roots and packs import only a written list of outside modules, so no library can bring NumPy into a forecast host |
| Plugins and packs | A family folder holds exactly two halves, and they never import each other. A forecast half imports only the shared base and the forecast domain. A numerics half imports only the shared base, the compute domain and NumPy. Families never import each other, and packs never import each other. Packs import nothing of the engine |
| Composition roots and package files | Every top-level package and every composition root is named, so a new one fails until it is given a place. Package files import nothing and are imported by nothing, so none can re-export. Nothing but a composition root imports one. The compute side’s roots never import the forecast side, and the forecast side’s roots never import the compute side |

How they were checked. A skeleton package was built with one stub file for each planned module and only its import lines. All 91 contracts pass on it together, on import-linter 2.18. Then 134 forbidden imports were added one at a time, and each broke the contract meant to catch it. Then 222 further probes were run: imports placed in package files, new modules and packages that no rule names, other libraries, and chains through a new module. All 222 fail. Last, 19 cases of imports the design needs were checked to pass. This checks the rules, not real code, since the rest is not built yet. The scripts are in `docs/parallel-design/`; see its README.

What import rules cannot check, and review must: that a port name or type names no technology, that an adapter holds no business rule, that a mapping decides nothing, that the builtin `open` is not used in a hexagon, that package files are empty, that only a composition root builds objects, that no hexagon reads the clock, that nothing but the local dispatcher names a module as text at run time, and that no module passes on a name it imported from another. The tests, the host’s API handler and the AWS adapters in capex-service are not linted by these rules.

## Standard-library imports added by ticket #104

The import lists in `docs/parallel-design/import-contracts.toml` gained these, each a helper that does no network or environment work (a domain may use helper libraries; code tied to the outside world stays out): in `compute.domain`, `hashlib` (the stage 1 key, a hash of the request's content), `decimal` (money and rate values the requests carry), `calendar` (month ends for report periods) and `numbers` (a NumPy whole number is a whole number). In the compute adapters, `shutil` (remove a run's folder) and `uuid` (a file name for each writer) in `FolderStageStore`. The compute requests also import the compute results (`requests -> results`): a stage 1 request carries the grids stage 0 found, as ticket #104 states; it is the one allowed import between the two published-value modules. The owner said yes to these additions on 2026-12-28.

## Standard-library imports added by ticket #105

`packets.wire` imports nothing outside the list in `helpers-allow-list` (`json`, `dataclasses`, `typing`). The compute packet mapping also imports `decimal` (already on that list). The packet worker reads and writes streams it is given (`typing.BinaryIO` and `TextIO`) and imports no file or process module; the worker entry point (`composition.worker_main`) imports `sys` to name the process's standard input and output, and no `pathlib`: it passes the folder to the folder store as text. `adapters-and-roots-allow-list` in `pyproject.toml` now covers the compute adapters and the composition roots with these lists.

## Choices made by ticket #106

- A work unit does not name its run: `compute(run, units)` takes the run beside the units, and the mapping writes it into each packet. Results carry `error`, as the compute results do, so a failed calculation and a packet that was found invalid both come back as a result of the unit's own kind with `error` set; a refusal and a worker that died are the port's `WorkComputingError`.
- The work port is `application.ports.work_computing` (the `ports/driven/` folder arrives with the rename of ticket #107), and its `compute` is generic in the result, tied to the unit by `WorkUnit[R]`.
- The dispatcher waits for its workers in the order it started them. At most `workers` run at once; a finished worker's place is taken when the oldest one is collected.
- One change to the design's standard-library lists: the dispatcher gets `threading` in place of `concurrent`. Otherwise nothing is added: the forecast mapping imports `datetime` and `collections` (both in `helpers-allow-list`), the dispatcher `subprocess`, `uuid`, `typing`, `collections` and `threading`, and the forecast factory `os` and `sys`. The dispatcher runs one plain thread for each running worker (a thread pool refuses new work once the main thread has finished, which breaks a forecast run in a background thread), and `threading` takes the place of `concurrent` on the dispatcher's line in `import-contracts.toml`, so the list has the same number of entries as before. The owner said yes to this swap on 2026-12-28 ("ok threads is fine then", after being told a forecast run on a background thread fails with a pool once the main thread has finished). The factory finds the system's temporary folder from `TMPDIR`, `TEMP` or `TMP` with `os`, so that it needs no `tempfile`.
- The dispatcher starts each worker itself with `subprocess.Popen` and keeps a rolling window of at most `workers`; a process pool would hold workers between batches, which the design rules out (no process lives on between batches), and the standard library's `subprocess` is enough. This closes the open point on the process pool.
- The default results folder is `capex-engine-<user id>` under the temporary folder (just `capex-engine` where the platform has no user id), so two users on one machine do not share a folder they cannot both write.
- Stage 1 makes one unit for each inflation point and each bundle of assets (default 25); stage 2 convolves the bundles of a point before it blends the points.
- `DiscardPacketResult` (the answer to the discard message) is now named in the table of the data types that travel, beside the stage results, `FailedPacketResult` and `Refusal`.
- The old import contracts that named the temporary runner were changed as `docs/architecture.md` lists, the forecast side's contracts were added under the packages that exist today (`domain`, `application`), and `hexagons-independent` is a `forbidden` contract from the forecast side to the compute side, because the forecast side has no package of its own yet; the compute side's direction is `compute-hexagon-closed`.

## Choices made by ticket #107

- The final layout is built as the module layout above, with these differences from `gen.py`'s first list. The figures module holds `Quantiles`, `Fit` and `FittedFrom` (the figures a preset was fitted from), and `Fit` is there so that the distributions port can return it without importing the fitting logic; the preset origin (`PresetOrigin`, `Source`, `ASSUMPTIONS`) is in `events`, because an event carries its origin and presets import events and not the other way round; `events` imports `figures` for `FittedFrom` (one `ignore_imports` line in `published-forecast-values-closed`). The forecasting driver port also imports `forecast.domain.settings`, since `forecast()` takes the settings. The shared base gained `ValueSpec` (`base.distribution`), a `VALUES` tuple in each family file and `lookup.family_values(family)`, so that the distributions port can list the values each family needs; no family name, parameter name or kind changed, so the packet version and fingerprint did not.
- `Forecasting`, `Presets` and `Distributions` are the three driver ports; `ForecastService`, `PresetCatalog` and the new `DistributionCatalog` implement them, and the forecast factory returns the port types. `UnknownPresetError` moved to the presets port module. The forecast factory has `build_preset_catalog()` and `build_distribution_catalog()` (ticket #108 removed `build_families()` and `FamilyRegistry`); the old top-level `factory.py` and `registrations.py` are gone (`composition.forecast_factory`, `composition.forecast_registrations`).
- Public API: package files are empty, so callers import from the modules. The paths a user must change: `capex_engine.factory` is `capex_engine.composition.forecast_factory`; `capex_engine.registrations` is `capex_engine.composition.forecast_registrations`; `capex_engine.domain.model` is gone, and each name comes from its module (`capex_engine.base.values` for `Money`, `Duration`, `Rate`, `Currency`, `CategoryId`, `capex_engine.base.distribution` for `Distribution` and `Param`, `capex_engine.forecast.domain.{enums,events,inflation,portfolio,settings,forecast,presets,figures,fitting}` for the rest); `capex_engine.application.inputs` is `capex_engine.forecast.application.inputs`; `capex_engine.application.services` names are in `forecast.application.services.{forecast_service,preset_catalog}`, `capex_engine.application.ports` names in `forecast.application.ports.driven.*`; `capex_engine.adapters.outbound.yaml_preset_source` is `capex_engine.adapters.forecast.driven.yaml_preset_source`, and `PresetPacks` is `capex_engine.composition.preset_packs`.
- `docs/parallel-design/import-contracts.toml` changed: `ignored_imports` and `unmatched_ignored_imports_alerting` are spelled as import-linter 2.17 expects (`ignore_imports`, `unmatched_ignore_imports_alerting`); the `packet_worker -> sys` line is gone (the worker reads streams it is given); the contract `worker-main-builds-the-compute-side` from ticket #105 is in the file (92 contracts), and `base-only-where-ports-name-it` is the design's wider version, which covers the compute and forecast adapters. The contract that kept the old `factory.py` from importing the compute side has no work left, since the file is gone. `hexagons-independent` is the design's `independence` contract, and `compute-hexagon-closed` stays beside it. `gen.py` lists the modules as built.
- Left for ticket #108 in `pyproject.toml` (added by it): the contracts `api-plain`, `api-shape`, `api-only-at-request-adapter`, `request-adapter-narrow`, `api-only-at-request-adapter-driver-side`, `request-adapter-own-port-only`, `preset-adapter-own-port-only`, `distribution-adapter-own-port-only` and `driver-adapters-named`, and every list entry that names `capex_engine.api` or `capex_engine.adapters.forecast.driver` (and the `api` and `driver` layers of `top-level-closed` and `forecast-adapters-shape`). Ticket #108 added them, and `tests/test_import_contracts.py` now requires the two files to be equal.
- Standard-library imports added to the allow-lists (the code already used them): in the forecast result (`forecast.domain.forecast`) `bisect` (the quantile lookup), `decimal` (interpolation) and `types` (a read-only copy of the drivers); in the YAML preset adapter `datetime`, `decimal` and `re` (dates, numbers and unit text from the pack files); in `composition.preset_packs` `types` (a pack is a module). None touches files, network, environment or clock. The owner's yes to these is asked in the pull request.

## Choices made by ticket #108

- `capex_engine.api.dto` holds the request and response dataclasses and the two errors. A value is a `ValueDto` of a kind (`number`, `duration`, `money`, `rate`) with `number`, `text` (a duration's days, or money's amount in the smallest unit) and `currency`; a distribution is a `DistributionDto` of a family name and `NamedValueDto`s. The request is `ForecastRequest(events: tuple[EventEntry, ...], settings: SettingsEntry, inflation: InflationEntry | None)`; `SettingsEntry` takes the horizon as `horizon_days`, a duration's days as text. Every field the service or `ForecastSettings` can default is `None` for "not given"; the adapter leaves such a field out of what it builds, so the default is the hexagon's and is written once. The response is `ForecastResponse(per_period, cumulative)` of `PeriodDto`s with the currency once and every amount in the smallest unit as decimal text.
- `EventEntry` does not carry a preset's origin. The request adapter may import `inputs`, `events`, `settings`, `enums` and the forecast result, not `figures`, and a `PresetOrigin` holds `Quantiles`; the origin changes no number and the response does not echo it. The preset adapter's `PresetDto` does carry the origin (sources, estimates, the figures a preset was fitted from), so a front end can show them, and its `event_entry(preset_id)` gives an `EventEntry` without it. If the owner wants the origin to travel, the request adapter needs `figures` on its list.
- The three adapters share no module, since the driver package is closed to a fourth module, so each writes the few conversions it needs (the request adapter: value dataclass to value; the preset adapter: value to dataclass; the distribution adapter: both).
- Errors. The port for forecasting declares `InputsRejectedError` (a `ValueError`; what the domain rejects: a repeated id, no events, a cost in another currency, a lifetime of zero or less; all checked before a run begins, so none of them reaches a work unit) and `ForecastFailedError` (a work unit failed, such as a grid too big, a `tail_trim` too large or a `dated_money_points` too small, or work units could not be delivered or answered). A horizon whose last day is past the last date is refused even earlier, when `ForecastSettings` is built, as a plain `ValueError`; the request adapter reports it as `InvalidRequestError` on `settings.horizon_days`. `ForecastService` maps the driven port's `WorkComputingError` to the second. The request adapter maps them to `InvalidRequestError` (field `request`) and `api.dto.ForecastFailedError`, as step 2 of the data flow says. A value its own type rejects while the adapter builds it, a distribution of the wrong kind for its field (a lifetime in money) or a field of the wrong plain type is `InvalidRequestError` with the path of the field. The preset port documents `LookupError` for an unknown pack; the driven port for presets does too, and `PresetCatalog` checks the name.
- `FamilyRegistry`, `forecast_registrations.families()`, `forecast_factory.build_families()` and the `from_params` of the three forecast halves are gone. `DistributionCatalog(fitters)` fits by family name through the forecast halves it is given (`forecast_registrations.fitters()` lists them, because the catalog still needs the forecast halves from a composition root; `forecast_registrations.defaults()` builds its dirac defaults through the catalog). Tests build distributions with `base.lookup.build_distribution` and fit through the catalog.
- `build_forecast_hexagon(workers, bundle_size, folder, work)` (since #122 also `threads_per_worker`) builds the forecast hexagon with the three adapters and hands back a `ForecastHexagon` of the three adapters and the three ports. `build_forecaster` and it take an optional `work: WorkComputing` (the left-over of ticket #106); `workers`, `folder` and, since #122, `threads_per_worker` belong to the local dispatcher, so giving either with a `work` is a `ValueError`.
- A Weibull or lognormal built from an integer too large for a float raises `ValueError` ("too large"), as the distributions port promises.
- No standard-library module is added to any allow-list: the adapters use only modules already allowed for them (`typing`, `collections`, `datetime`, `decimal`), and `api.dto` imports `dataclasses` and `datetime`.

## Choices made by ticket #121

- The owner chose on 2026-12-30 that a stage 1 result is kept as one stored item for each view and report period (the finer storage layout; the other option was a partial read on the port, which he did not choose). A stage 2 unit loads only the item it totals from each stage 1 result.
- The acknowledgement still carries the stage 1 key alone, and no packet changes. The compute domain derives each item's key from the stage 1 key, the view and the period end (`item_key`), and `stage2_item` says which item a stage 2 request reads. The driven port for keeping stage results is unchanged, so no import contract changes and no standard-library module is added.
- An item is a stage 1 output with one window: the bundle's quantities, the mean spend of each asset and the window of its view and period end, in the same plain form as before. The numbers a forecast returns do not change.
- A per-period report date that has no period end of its own spends nothing and reads no item, so a stage 2 unit for it does not notice a stage 1 key that was never kept (before, loading the whole result gave an error; no whole forecast is affected).

## Choices made by ticket #122

- The workers start with `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS` and `MKL_NUM_THREADS` set to 1 unless the caller raises it (`threads_per_worker` on `build_forecaster` and `build_forecast_hexagon`, default `DEFAULT_THREADS_PER_WORKER`). The variables replace any value in the caller's environment. Reason: workers already share the machine's cores, and the thread pool in each only competes (measured in architecture.md, "Measured: parallel compute"). The answer does not change.
- The dispatcher takes an optional `environment` for the processes it starts (the caller's own if `None`); the composition root builds it, so the dispatcher stays free of `os`. No port, packet or contract changes, and no standard-library module is added to any allow-list.
- The owner approved one thread per worker as the default in the project chat on 2026-12-30.

## Choices made by ticket #100

- `ForecastSettings`, the work settings and `StageSettings` gain `dated_money_points` (default 262,144; the private money grid of the by-date pricing) and `dated_bin_days` (default a quarter; the widest time bin, rounded down to whole time steps and at least one step). Both are carried like `tail_trim` in every stage's settings. Reason: the owner's rule that anything that reduces accuracy or precision is a setting, not a constant (2026-12-30). The default grid is four times the old fixed 65,536 points, to close the gap measured for long horizons at high rates (architecture.md, "What pricing by date still leaves out").
- The settings are two new fields of `SettingsDto`, so `PACKET_VERSION` is 3: a worker of version 2 refuses at the version check, not on a missing field in the body.

## Choices made by ticket #136

- Only `ForecastSettings` keeps defaults for `dated_money_points` and `dated_bin_days`. The work settings (`WorkSettings`) and `StageSettings` require both, so a mapping that drops one fails to build instead of silently using a default. Reason: the defaults were written three times (review of #100). No packet changes.
- `dated_money_points` must be from 2 to 4,194,304 (2^22, the size of the portfolio's own money grid, `MAX_MONEY_POINTS`), in both `ForecastSettings` and `StageSettings`; a test keeps the three constants equal. Reason: an absurd value such as `10**400` failed with an unclear message. A too-small private grid raises `PrivateGridTooSmallError` in the compute domain, which the pipeline turns into an error naming `dated_money_points`.
