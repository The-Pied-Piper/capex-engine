# Research: home components the rental pack has never covered

Ticket: #127. Follows [architecture.md, "Published figures become lifetimes"](../architecture.md#published-figures-become-lifetimes). Sister notes: [rental-appliances.md](rental-appliances.md), [rental-hvac.md](rental-hvac.md), [rental-roofs.md](rental-roofs.md), [rental-envelope-and-finishes.md](rental-envelope-and-finishes.md).
Retrieved: 2026-12-30, through a web-search and web-fetch tool that returns a text summary of a stored copy of each page. The government PDF hosts (eia.gov, energy.gov, govinfo.gov, osti.gov) cannot be downloaded from the research sandbox, so **no figure below was read from a primary PDF**; each is "as the fetch tool reported it" and must be opened before a preset uses it. This note covers part of the ticket's list (items 1 to 6 and parts of 7, below). The rest is listed as not done.

**Kinds of figure.** Sourced = printed in the source. Opinion = a trade-association or contractor chart that names no data. Estimate = anything we would have to assume. Nothing below is read as a percentile; no source here gives a spread.

## Result in one table

| Item | Life found | Cost found | A preset can be made? | Confidence |
|---|---|---|---|---|
| Sewer or drain line (main) | Opinion only (InterNACHI: ABS and PVC 50 to 80, cast iron below ground 50 to 60, concrete 100+) | None found | No: no cost, no measured life | Low |
| Septic system | EPA: concrete tank "may last 50 years or more"; pumps and controls 10 to 20; drainfield warns at 25 to 30 | EPA: "$5,000 and $15,000 for a conventional system" (repair or replace) | Not yet: EPA gives no average or spread, and the whole system is several parts. Range of costs only | Medium for the cost range, low for the life |
| Gutters and downspouts | Opinion only (InterNACHI: aluminum 20 to 40+, galvanized steel 20, vinyl 25+, copper 50+) | None found | No | Low |
| Garage door | Opinion only (InterNACHI: 20 to 25) | Cost vs. Value 2025 national average job cost 4,672 (16 by 7 ft insulated steel door and tracks, existing opener reused) | Not yet: life is opinion, one range; usable as an estimate-labelled preset only if Umar accepts opinion lives (as the pack does for paint and carpet) | Low for life, medium for cost |
| Garage door opener | Opinion only (InterNACHI: 10 to 15) | None found | No | Low |
| Solar panels | Opinion (InterNACHI 20 to 30). NREL gives degradation (median 0.5 percent a year, 2011 review; 0.5 percent from the 2016 study), not a lifetime | DOE benchmark below | No: degradation is not failure | Low |
| Solar system (cost) | none | DOE solar cost benchmark, 2026Q1, 2025 dollars: 2.87 per watt (MSP) and 3.10 (MMP) for an 8 kW system with microinverters, so about 22,960 and 24,800 (our multiplication). Excludes subsidies | Cost only | Medium |
| Solar inverter | Not found in a sourced figure | None found (O&M price 44 per kW-year includes component replacement; no schedule) | No | None |
| Microwave oven | DOE: average 10.78 years (final rule 2023-06-20, section IV.F as quoted in the Federal Register text) | None found in the part read | Not yet: life is sourced but only as an average, and the cost was not found | Medium for life |
| Garbage disposal | Opinion only (InterNACHI 12) | None found | No | Low |
| Sump pump, well pump, water softener | Opinion only (InterNACHI 7, 15, 20) | None found | No | Low |
| Kitchen cabinets, countertops | Opinion only (InterNACHI 50; countertops by material 10+ to 100+) | None found (Cost vs. Value has a whole-kitchen remodel at 28,458, not a component) | No | Low |
| Fences | Opinion only (InterNACHI wood 20, vinyl 100+) | None found | No | Low |
| Foundation repair, insulation, pools | Not searched | Not searched | Unknown | None |

Verdict: **no item here yet has both a sourced life and a sourced cost.** The closest are the garage door (cost sourced, life opinion), the septic system (cost range sourced, life descriptive) and the microwave (life sourced, cost missing).

## What each source publishes

- **InterNACHI, [Standard Estimated Life Expectancy Chart for Homes](https://nachi.org/life-expectancy)** (read 2026-12-30 through the fetch tool). Opinion: the chart names no studies, and the earlier notes found several rows equal to NAHB's, so agreement with NAHB is not corroboration. Rows used above are quoted in the table. Septic tank, drain field and inverters are not on the chart.
- **EPA septic page** ([epa.gov/node/91727](https://www.epa.gov/node/91727), stored copy 2026-12-29). Gives the three lifetime statements and the cost range above, in the page's own words. It states no dollar year, no average and no spread. Kind: descriptive guidance and a range of customer costs, not a distribution.
- **Cost vs. Value 2025** ([DASMA copy of the report](https://www.dasma.com/wp-content/uploads/2025/12/CostvsValueReport2025_Winter2025.pdf), stored copy 2026-12-30). National average job cost for garage door replacement, 4,672, 2025 dollars: remove and dispose of an existing 16 by 7 ft door and tracks, install a new four-section insulated steel door (R-12) on new galvanized tracks, reuse the existing motorized opener. Kind: national average job cost, a defined job. The same report has no roofing or window jobs in the part read, so it adds nothing to the existing roof and window figures.
- **DOE solar benchmarks** ([energy.gov](https://www.energy.gov/eere/solar/solar-photovoltaic-system-cost-benchmarks), stored copy 2026-12-30). 2026Q1 in 2025 dollars: 2.87 per Wdc (MSP) and 3.10 per Wdc (MMP) for an 8 kWdc rooftop system, twenty 400 W modules and a 350 W microinverter on each; O&M 44 per kWdc-year; no service life stated; subsidies excluded. The totals above are our multiplication, not printed.
- **NREL, [PV lifetime page](https://www.nrel.gov/pv/lifetime.html)** (fetch tool, stored copy date unknown). Gives degradation: median 0.5 percent a year with a long tail raising the mean to 0.8 percent a year (2011 review), and 0.5 percent a year in a 2016 study of over 11,000 data points. No service life, failure rate or inverter life. A degradation rate says how fast output falls, not when a replacement happens, so it cannot become a lifetime without an assumption about the replacement trigger.
- **DOE microwave oven final rule** ([Federal Register 2023-06-20, 2023-12958](https://regulations.justia.com/regulations/fedreg/2023/06/20/2023-12958.html), stored copy 2026-10-21; only the first 100,000 of 120,000 characters were read). "Average lifetime of microwave ovens, which is estimated to be 10.78 years" (section IV.F). No minimum, median, maximum or Weibull was seen; no unit price (only aggregate savings in 2021 dollars). The 20,000 characters not read may hold them. Kind: average.
- **Water service line failure study** ([Research Square rs-8187953](https://www.researchsquare.com/article/rs-8187953/v1), preprint, fetch tool). Measured: about 76,000 valid US repair and replacement records (2006 to 2025) from HomeServe USA, from 3.8 million rows. Weibull parameters by material (scale 4.64 lead, 4.26 steel, 4.07 copper, 3.67 PEX; shape 1.46 lead, 0.82 copper, 0.53 PEX), **units not stated in the part read**, and failure rates "increased significantly around 25 to 50 years after installation". It is about the pipe from the municipal main to a building, **not sewer laterals and not in-house supply pipes**, so it is neither a sewer-line source nor a pipe source for the pack. It is listed here because it is a measured source and bears on the pipes decision (Umar's, not made here). Preprint; not peer reviewed as far as the page shows.

## Searched, nothing usable

- **Sewer laterals:** the search returned a Delft statistical study of lateral house-connection failures, a San Luis Obispo city page and contractor blogs; none was opened, so no measured life or cost for a US lateral is recorded. Not done: open the Delft study and a US utility's lateral program for cost.
- **Solar inverter life and replacement cost:** the search returned only pv-magazine articles and NREL reports (fy13 to fy23); none was opened. No inverter figure is recorded.
- **Gutters, garage door opener, disposal, softener, pumps, cabinets, fences:** no government or measured source was looked for beyond the opinion chart. Not done.

## Gaps and follow-ups (nothing filled in)

1. Open the DOE microwave final rule's section IV.F and the TSD (needs a browser; the host is blocked here): look for a distribution and a unit cost. This is the only item where a sourced life may exist.
2. Septic: EPA's cost range has no dollar year and the life is three separate statements. A preset would need Umar's decision on whether a system is one event.
3. Garage door: cost is sourced; an opinion life (20 to 25) would need the same labelling as paint and carpet, in architecture.md "Estimates".
4. Solar: decide what event is replaced. Panels degrade rather than fail, and inverter life was not found.
5. Not searched: foundation repair, insulation, pools, countertop costs.
6. Pipes, wiring and the electrical panel stay with Umar's decision on borrowing a spread; the water service line study is a measured lead for that decision only.
7. Verification: every figure here comes from a fetch tool's summary of a stored copy. Before a preset, open the cited page.
