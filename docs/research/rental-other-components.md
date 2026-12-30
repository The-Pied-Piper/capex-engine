# Research: home components the rental pack has never covered

Ticket: #127. Follows [architecture.md, "Published figures become lifetimes"](../architecture.md#published-figures-become-lifetimes). Sister notes: [rental-appliances.md](rental-appliances.md), [rental-hvac.md](rental-hvac.md), [rental-roofs.md](rental-roofs.md), [rental-envelope-and-finishes.md](rental-envelope-and-finishes.md).
Retrieved: 2026-12-30, through a web-search and web-fetch tool that returns a text summary of a stored copy of each page. The government PDF hosts (eia.gov, energy.gov, govinfo.gov, osti.gov) cannot be downloaded from the research sandbox, so **no figure below was read from a primary PDF**; each is "as the fetch tool reported it" and must be opened before a preset uses it. This note covers the ticket's list; costs were not searched for most items (see the table and "Gaps"). The rest is listed as not done.

**Kinds of figure.** Sourced = printed in the source. Opinion = a trade-association or contractor chart that names no data. Estimate = anything we would have to assume. Nothing below is read as a percentile. No source for an item in the table gives a spread; the one source that publishes Weibull parameters (the water service line study below) is not for any item in the table.

## Result in one table

One row per item. "Preset?" applies the rules in architecture.md: a loose opinion range is read as P10 to P90 with the midpoint as P50 and labelled an estimate (as `rental.carpet` does); an average alone is form (d) and needs a similar product's sourced Weibull to borrow a shape from; a range of costs takes its midpoint with an estimate note. A preset needs both a life and a cost.

| Item | Life found (kind) | Cost found (kind) | Preset? | Confidence |
|---|---|---|---|---|
| Sewer or drain line (main) | InterNACHI: ABS and PVC waste pipe 50 to 80, cast iron below ground 50 to 60, concrete 100+ (opinion) | None found (searched, nothing opened) | No: no cost | Low |
| Septic system | EPA: a system over 25 to 30 years old is "likely" close to the end of its useful life; concrete tank "may last 50 years or more"; pumps and controls 10 to 20; drainfield biomat problems from 25 to 30 (descriptive guidance, no average or spread) | EPA: 5,000 to 15,000 to repair or replace a conventional system (range of customer costs, no dollar year) | Not yet: missing a dollar year, a single usable whole-system life, and a decision on whether a system is one event | Medium for the cost range, low for the life |
| Gutters and downspouts | InterNACHI: aluminum 20 to 40+, galvanized steel 20, vinyl 25+, copper gutters 50+ (opinion) | Not searched | No: no cost | Low |
| Garage door | InterNACHI: 20 to 25 (opinion) | Cost vs. Value 2025: 4,672 national average job cost, 2025 dollars (defined job, below) | **Yes, as an estimate-labelled preset**: loose opinion range for the life, sourced cost | Low for life, medium for cost |
| Garage door opener | InterNACHI: 10 to 15 (opinion) | Not searched | No: no cost | Low |
| Solar panels | InterNACHI: 20 to 30 (opinion). NREL gives degradation, not lifetime | DOE benchmark: 2.87 to 3.10 per watt, about 22,960 to 24,800 for 8 kW (below) | No: the replacement event is undefined (panels degrade, they do not fail) | Low |
| Solar inverter | None found | None found | No | None |
| Microwave oven | DOE: average 10.78 years (average); InterNACHI: 9 (opinion) | None found | No: no cost, and a form (d) life needs a sourced Weibull of a similar product to borrow a shape from | Medium for life |
| Garbage disposal | InterNACHI: 12 (opinion) | Not searched | No: no cost | Low |
| Sump pump | InterNACHI: 7 (opinion) | Not searched | No: no cost | Low |
| Well pump | InterNACHI: 15 (opinion) | Not searched | No: no cost | Low |
| Water softener | InterNACHI: 20 (opinion) | Not searched | No: no cost | Low |
| Kitchen cabinets | InterNACHI: 50 (opinion) | Not searched (Cost vs. Value's "Minor Kitchen Remodel, Midrange", 28,458, is a whole-job figure, not cabinets) | No: no cost | Low |
| Countertops | InterNACHI by material: concrete 50, cultured marble 20, natural stone 100+, laminate 20 to 30, resin 10+, tile 100+, wood 100+ (opinion) | Not searched | No: no cost | Low |
| Fences | InterNACHI: wood 20, vinyl 100+ (opinion) | Not searched | No: no cost | Low |
| Foundation | InterNACHI: poured concrete 100+, concrete block 100+, slab on grade 100, wood foundation 5 to 40, post and pier 20 to 65 (opinion; the life of the foundation, not of a repair) | Not searched | No: no cost, and a repair is not a replacement | Low |
| Insulation | InterNACHI: batts, fiberglass, cellulose, foamboard, loose-fill, rockwool 100+ (opinion; effectively never replaced) | Not searched | No | Low |
| Swimming pool | InterNACHI: concrete shell 25+, vinyl liner 10, filter and pump 10, pool water heater 8, cover 7, interior finish 10 to 35 (opinion) | Not searched | No: no cost | Low |

Verdict: only the **garage door** has both a life and a cost to make a preset from, and its life is opinion, so it would carry an `estimate`. Closest after it: septic (a cost range, no usable life), microwave (a sourced average life, no cost).

## What each source publishes

- **InterNACHI, [Standard Estimated Life Expectancy Chart for Homes](https://nachi.org/life-expectancy)** (read 2026-12-30 through the fetch tool). Opinion: the chart names no studies, and the earlier notes found several rows equal to NAHB's, so agreement with NAHB is not corroboration. Rows used above are quoted in the table. Septic tank, drain field and inverters are not on the chart.
- **EPA septic page** ([epa.gov/node/91727](https://www.epa.gov/node/91727), stored copy 2026-12-29). Gives the lifetime statements and the cost range above, paraphrased by the fetch tool: the whole system is "likely" near the end of its useful life after 25 to 30 years, the concrete tank may last 50 years or more, pumps and controls are replaced every 10 to 20 years, and the drainfield's biomat thickens after 25 to 30 years. The cost is quoted: "between $5,000 and $15,000 for a conventional system". It states no dollar year, no average and no spread. Kind: descriptive guidance and a range of customer costs, not a distribution.
- **Cost vs. Value 2025** ([DASMA's reprint of the report's top five projects, a short magazine article, not the full 28-project report](https://www.dasma.com/wp-content/uploads/2025/12/CostvsValueReport2025_Winter2025.pdf), stored copy 2026-12-30). National average job cost for garage door replacement, 4,672, 2025 dollars: remove and dispose of an existing 16 by 7 ft door and tracks, install a new four-section insulated steel door (R-12) on new galvanized tracks, reuse the existing motorized opener. Kind: national average job cost, a defined job.
- **DOE solar benchmarks** ([energy.gov](https://www.energy.gov/eere/solar/solar-photovoltaic-system-cost-benchmarks), stored copy 2026-12-30). 2026Q1 in 2025 dollars: 2.87 per Wdc (MSP) and 3.10 per Wdc (MMP) for an 8 kWdc rooftop system, twenty 400 W modules and a 350 W microinverter on each; O&M 44 per kWdc-year; no service life stated; subsidies excluded. The totals above are our multiplication, not printed.
- **NREL, [PV lifetime page](https://www.nrel.gov/pv/lifetime.html)** (fetch tool, stored copy date unknown). Gives degradation: median 0.5 percent a year with a long tail raising the mean to 0.8 percent a year (2011 review), and 0.5 percent a year in a 2016 study of over 11,000 data points (crystalline silicon modules, high-quality data only). No service life, failure rate or inverter life. A degradation rate says how fast output falls, not when a replacement happens, so it cannot become a lifetime without an assumption about the replacement trigger.
- **DOE microwave oven final rule** ([Federal Register 2023-06-20, 2023-12958](https://regulations.justia.com/regulations/fedreg/2023/06/20/2023-12958.html), stored copy 2026-10-21; the first 100,000 of 120,000 characters were read, and a reviewer read the rest, which ends in section IV.C and holds no distribution or price). "Average lifetime of microwave ovens, which is estimated to be 10.78 years" appears in section I.A, which points to IV.F. A stored copy of the [energy.gov PDF of the rule](https://www.energy.gov/sites/default/files/2023-04/mwo-ecs-fr_0.pdf) confirms 10.78 and says DOE used a lifetime distribution, but stops before giving it or an installed cost. No unit price was seen (only aggregate savings in 2021 dollars). Kind: average. The distribution is not found.
- **Water service line failure study** ([Research Square rs-8187953](https://www.researchsquare.com/article/rs-8187953/v1), preprint, fetch tool). Measured: about 76,000 valid US repair and replacement records (2006 to 2025) from HomeServe USA, from 3.8 million rows. Weibull parameters by material (scale 4.64 lead, 4.26 steel, 4.07 copper, 3.67 PEX; shape 1.46 lead, 0.82 copper, 0.53 PEX), **units not stated in the part read**, and failure rates "increased significantly around 25 to 50 years after installation". It is about the pipe from the municipal main to a building, **not sewer laterals and not in-house supply pipes**, so it is neither a sewer-line source nor a pipe source for the pack. It is listed here because it is a measured source and bears on the pipes decision (Umar's, not made here). Preprint; not peer reviewed as far as the page shows.

## Searched, nothing usable

- **Sewer laterals:** the search returned a Delft statistical study of lateral house-connection failures, a San Luis Obispo city page and contractor blogs; none was opened, so no measured life or cost for a US lateral is recorded. Not done: open the Delft study and a US utility's lateral program for cost.
- **Solar inverter life and replacement cost:** the search returned only pv-magazine articles and NREL reports (fy13 to fy23); none was opened. No inverter figure is recorded.
- **Gutters, garage door opener, disposal, softener, pumps, cabinets, countertops, fences, foundation, insulation, pools:** no government or measured source and no cost was looked for beyond the opinion chart. Not done.

## Gaps and follow-ups (nothing filled in)

1. Open the DOE microwave final rule's section IV.F (in the energy.gov PDF) and the TSD (needs a browser; the host is blocked here): look for the lifetime distribution and a unit cost. This is the only item with a sourced life.
2. Septic: EPA's cost range has no dollar year and the life is four separate statements (system, tank, pumps, drainfield). A preset would need Umar's decision on whether a system is one event.
3. Garage door: a preset can be built now. Read 20 to 25 as P10 to P90 with the midpoint P50, label the life an estimate (architecture.md, "Published figures become lifetimes" and "Estimates", as carpet does), and use 4,672 with `cost_as_of` 2025. The cost is for door and tracks with the existing opener reused, so the preset name must say so. That belongs in a pack ticket, not here.
4. Solar: decide what event is replaced. Panels degrade rather than fail, and inverter life was not found.
5. Costs were not searched for gutters, opener, disposal, pumps, softener, cabinets, countertops, fences, foundation, insulation or pools; only the InterNACHI lives were read.
6. Pipes, wiring and the electrical panel stay with Umar's decision on borrowing a spread; the water service line study is a measured lead for that decision only.
7. Verification: every figure here comes from a fetch tool's summary of a stored copy. Before a preset, open the cited page.
