# Research: water heater and appliance lifetimes and installed costs (rental and homeowner pack)

Ticket: #50. Feeds #38 (the rental pack presets) and the decision in #53 (how published lifetime figures become P10/P50/P90). Sister note: [rental-hvac.md](rental-hvac.md).
Retrieved: read on 2026-12-15 through a fetch tool that serves stored copies of each page. The stored-copy dates the tool reported are in the Sources list (an unknown date is marked).

This note records what the sources publish, with what each figure *means*. It does not decide how a figure becomes a P10, P50 or P90. Where this note turns a published range into percentiles, it says so and calls it an assumption.

## How to read this note

- **Sourced** means a number printed in the source. **Derived** means we computed it from sourced numbers (the formula is shown). **Estimate** means a judgment with no source behind it. No estimates were made for this note.
- **How the sources were read (important).** As in the HVAC note, the hosts of the DOE, EIA and LBNL documents (eia.gov, energy.gov, www1.eere.energy.gov, govinfo.gov, osti.gov, regulations.gov) could not be downloaded from the research environment. Every figure below was read through a web-fetch tool that returns a text summary of the page, from a stored copy of the page (dates in the notes below). That tool only returns the first 120,000 characters of a document. This had two consequences: (1) the DOE final rules and technical support documents (TSDs) could be read only up to their summary sections, so the lifetime sections (IV.F.6 and chapter 8 appendices) were out of reach; (2) the EIA report was readable only to about page 94 (the cut-off fell inside the electric range table), so its **dishwasher, clothes washer and clothes dryer pages (about pp. 97 to 105 per the contents list) were not read**. We also tried the EIA appendices, the EIA Annual Energy Outlook (AEO) assumptions documents and the DOE rulemaking pages; none put the missing pages within reach. Direct downloads and regulations.gov were blocked by the network policy.
- A figure marked **verify** was read at lower confidence (for example a table column that came out jumbled). Open the page named and check it before a preset is built on it.
- The EIA Weibull footnotes are printed as "(scale, shape, delay)", the order EIA states in its heat pump footnote (see [rental-hvac.md](rental-hvac.md)). A check below confirms that order for most rows.

## Summary table

One row per product. Costs are 2022 dollars for the unit shown, from [EIA, Mar 2023](https://www.eia.gov/analysis/studies/buildings/equipcosts/pdf/full.pdf), unless the cell says otherwise. "Not read" means the source has it but we could not open that page; "not found" means we found no published figure.

| Product | Unit costed | Installed cost, 2022 $ | DOE average life | EIA average life | Published Weibull (scale, shape, delay) |
|---|---|---|---|---|---|
| Gas storage water heater | 40 gal | verify: 740 (2022 current standard) to 1,240 (2015 installed base) in one row; 1,690 to 2,880 in the other (see below) | about 15 years (storage heaters, 2024 final rule) | 14.5 (13 for the 2015 and 2020 installed base) | EIA: (15.1, 1.76, 1). LBNL: scale 11.64, shape 1.307, delay 3.196 |
| Electric storage water heater | 36 gal | verify: 500 (2022 current standard); 1,310 in the second row | about 15 years (storage heaters) | 15.1 (13 for installed base) | EIA: (15.7, 1.57, 1). LBNL: scale 13.19, shape 1.174, delay 0 |
| Heat pump water heater | 36 gal | verify: 870 (2022 current standard); 2,230 in the second row | not found separately | 15.1 (same as electric resistance) | none (EIA says same lifetime as electric resistance) |
| Gas tankless water heater | 199 kBtu/h | verify: 920 to 1,090 in one row; 2,860 to 3,230 in the other | about 20 years (instantaneous heaters) | 20 (19 for installed base) | EIA: (21.3, 1.76, 1) |
| Dishwasher | standard size | **not read** (EIA). DOE 2022 TSD: 441 (baseline, 2020 $) | 15.2 years (2024 rule); 15.4 years (2012 rule) | **not read** | not found. Fragment quoted in the National Academies review, see below |
| Clothes washer | not found | **not found** | 13.4 years (2024 rule) | **not read** | not found |
| Clothes dryer | not found | **not found** | 14 years (2024 rule) | **not read** | not found |
| Refrigerator-freezer | top-mount 19 ft3 / side-mount 25 ft3 | about 750 (top-mount); about 1,130 (side-mount) | not found | 15 | EIA: (10.26, 1.28, 5.13). LBNL: scale 11.75, shape 1.272, delay 8.874 |
| Chest / upright freezer | not stated | 590 to 680 / 830 to 880 retail (installed not stated) | not found | 21 | EIA chest: (21.96, 1.83, 1). LBNL: scale 17.92, shape 1.885, delay 6.459 |
| Gas range, oven, cooktop | see below | 920 oven, 460 cooktop (2020 base and later) | not found | 15 | EIA: (14.56, 5.73). Mean mismatch, see check |
| Electric range, oven, cooktop | see below | 770 oven, 620 cooktop (base) | not found | 17 | EIA: (16.88, 6.99). Mean mismatch, see check |

The ticket named gas storage water heaters at "$750 (top-mount) to $1,130 (side-mount)". Those two numbers are the **refrigerator** top-mount and side-mount costs (EIA pp. 77 and 78: 750 and 1,130), not a water heater. They match the refrigerator pages (the gas storage row also contains 740 and 1,130, but the columns could not be aligned), so the ticket text most likely mixed them up; the water heater costs are in the section below.

## Water heaters

**Cost.** EIA pp. 56, 62, 65, 71 and 74, 2022 dollars. Each table prints two rows labelled only "Total Installed Cost (2022$)" and the fetch tool could not tell which column belongs to which year, nor what separates the two rows (the likely reading is equipment-cost columns and installed-cost columns, or one row per sub-type such as standard and high-efficiency). The raw rows are given so someone can read them against the PDF. **Verify every cost in this section.**

| Equipment (EIA page, unit) | Row 1 as read | Row 2 as read |
|---|---|---|
| Gas storage (p. 56, 40 gal) | 1,240; 1,650; 740; 740; 800; 1,140; 1,130; 740; 1,140 | 1,240; 2,880; 1,690; 1,690; 1,850; 3,130; 3,160 |
| Electric resistance storage (p. 62, 36 gal) | 590; 710; 500; 500; 550; 500; 550 | 940; 1,290; 1,310; 1,310; 1,430; 1,310; 1,430 |
| Heat pump storage (p. 65, 36 gal) | 1,710; 1,880; 870; 870; 980; 870; 980 | 2,940; 3,000; 2,230; 2,230; 2,450; 2,120; 2,330 |
| Gas tankless (p. 71, 199 kBtu/h) | 2,590; 1,760; 920; 1,070; 950; 1,090 | 3,820; 3,350; 2,860; 3,160; 3,140; 3,230 |
| Electric tankless (p. 74, 3.5 kW) | 520 in every column | not read |

A second, clearer cost source is EIA's AEO assumptions table: [AEO2022 Residential Demand Module assumptions, Table 2](https://www.eia.gov/outlooks/AEO/assumptions/pdf/residential.pdf) (the document is dated March 2022; this table says "2017 average installed cost (2017$)"): electric water heater $775 (minimum, typical storage unit) and $2,475 (best, heat pump water heater). The AEO2026 edition of the same table (document dated April 2026) lists the electric water heater at $905 minimum and $1,715 high, in 2022 dollars. These are the *minimum-efficiency* and *best* units, not an average purchase.

**Lifetime, DOE averages.** Section I.A of each rule, each pointing to a lifetime section (IV.F) we could not open.
- Storage water heaters: "about 15 years", [DOE final rule, Federal Register 2024-05-06, 2024-09209](https://www.govinfo.gov/content/pkg/FR-2024-05-06/html/2024-09209.htm). The DOE proposed rule says "15 years for storage and 20 years for instantaneous water heaters" ([DOE proposed rule PDF, 2023-07](https://www.energy.gov/sites/default/files/2023-07/DOE%20EERE_ECS%20Consumer%20Water%20Heaters_NOPR_0.pdf), section I.A). Kind: average. DOE does not give separate averages by fuel in the part we read.
- No DOE Weibull parameters, minimum, median or maximum for water heaters were found (section IV.F.6 not reachable).

**Lifetime, EIA.** Average life on the cost pages, kind: average.
- Gas storage: 13 years for the 2015 and 2020 installed base, 14.5 years for new units. Weibull footnote **(15.1, 1.76, 1)**.
- Electric resistance storage: 13 years installed base, 15.1 years new. Weibull footnote **(15.7, 1.57, 1)**.
- Heat pump storage: 13 and 15.1 years. Footnote: same lifetime as electric resistance water heaters. No separate parameters.
- Gas tankless: 19 years installed base, 20 years new. Weibull footnote **(21.3, 1.76, 1)**.
- Electric tankless: 20 years, assumed equal to gas tankless.
- The EIA pages print no range row for these tables. EIA does not say whose fit the footnotes are; the AEO documentation says retirement Weibull parameters are "generally sourced from DOE Technical Support Documents" ([EIA RDM Assumptions](https://www.eia.gov/outlooks/aeo/assumptions/pdf/RDM_Assumptions.pdf), pp. 7 and 8), so they are probably DOE's, but that is a statement about "generally".

**Lifetime, LBNL fit.** [Lutz et al., LBNL, Oct 2011](https://www.osti.gov/servlets/purl/1182737), fitted Weibulls to RECS and American Housing Survey age data, 29 observations each. Table 6, gas storage: median 11.99, shape 1.307, delay 3.196, scale 11.64, mean 13.93. Table 7, electric storage: median 9.65, shape 1.174, delay 0, scale 13.19, mean 12.48. The data run to about 2007 (the fetch tool did not show which years went into which table). The electric fit has a shape near 1 (a nearly constant failure rate) and implies a P10 under 2 years (derived), which looks like a poor description of a tank that wears out. The paper's Table 14 compares its fits with an Appliance Magazine benchmark; we saw that it exists but not its numbers.

## Dishwashers

- **DOE average: 15.2 years.** DOE's 2024 dishwasher final rule, section I.A ([Federal Register 2024-04-24, 2024-08212](https://www.govinfo.gov/content/pkg/FR-2024-04-24/html/2024-08212.htm), also [DOE PDF](https://www.energy.gov/sites/default/files/2024-04/dw_dfr_km1.pdf)): "the average lifetime of dishwashers, which is estimated to be 15.2 years" (section IV.F.6, not reachable). The 2022 TSD says the same ([dw-tsd.pdf](https://www.energy.gov/sites/default/files/2022-01/dw-tsd.pdf), executive summary). Kind: average.
- **DOE 2012 rule: 15.4 years.** [TSD chapter 8, section 8.2.3](https://www1.eere.energy.gov/buildings/appliance_standards/pdfs/dw_dfr_tsd_ch8_rev.pdf): "calculated the average lifetime for both product classes at 15.4 years" (Figure 8.2.3 is labelled mean 15.43 years). This section gives the Weibull formula and points to Appendix 8D for the values; **we could not reach Appendix 8D**. Data gathered 2010.
- **A fragment of DOE's distribution** appears in the National Academies review: DOE's table lists "Weibul distribution with shape parameter 16.25, and location parameter 2.18" and "average=15.4 years, minimum=5 years and maximum=50 years", with the maximum taken as the 99th percentile ([chapter 7, Table 4A.2, p. 96](https://www.nationalacademies.org/read/25992/chapter/7); the committee's comment on Appendix 8.D.3 is at about p. 96 to 97, page read from a text copy). **Do not use "16.25" and "2.18" as shape and delay without checking.** A shifted Weibull with delay 2.18 and mean 15.4 needs scale times Gamma(1+1/shape) = 13.22, and Gamma(1+1/shape) cannot go below about 0.886, so a scale of 16.25 is impossible (checked, derived). The review's text probably mislabels the parameters (for example, 16.25 may be a scale, with a different shape). If 16.25 is a scale and 2.18 a shape with delay 0, the mean would be about 14.4 and the P99 about 33 (derived), which fits neither the stated 15.4 nor 50, so the table does not look self-consistent as quoted. The only reliable parts are the average (15.4), the minimum (5), the maximum (50) and that the maximum is a P99.
- **Cost (2010 dollars, 2012 rule).** TSD chapter 8, Table 8.2.6, standard baseline unit: product price $327.45, installation $303.00, total installed cost $630.45 (compact: $621.43). **Cost (2020 dollars, 2022 TSD).** Table ES.3.6.1, standard-size average installed cost: baseline $441, rising to $617 at the highest efficiency level (EL4); compact baseline $485. These are costs DOE used for its savings model, in different dollar years that disagree with each other ($630 in 2010 dollars against $441 in 2020 dollars is a large drop; we could not see why, for example a change of what the installation figure covers). Neither is EIA's number.
- EIA's dishwasher page: **not read.**

## Clothes washers

- **DOE average: 13.4 years.** [DOE clothes washer final rule, Mar 2024](https://www.energy.gov/sites/default/files/2024-02/clothes-washer-ecs-dfr.pdf), section I.A: the payback is "less than the average lifetime of RCWs, which is estimated to be 13.4 years (see section IV.F.6 of this document)". Kind: average. Section IV.F.6 not reachable. No Weibull, minimum, median or maximum, and no installed cost found.
- EIA's clothes washer page and LBNL's clothes washer fit: **not read / not in the part of the paper that could be read.**

## Clothes dryers

- **DOE average: 14 years.** [DOE clothes dryer final rule, Federal Register 2024-03-12, 2024-04765](https://regulations.justia.com/regulations/fedreg/2024/03/12/2024-04765.html), section I.A: "the average lifetime of consumer clothes dryers, which is estimated to be 14 years (see section IV.F of this document)". Kind: average. Section IV.F not reachable. No Weibull, minimum, median, maximum or installed cost found. The rule's table footnote says costs "include incremental equipment costs as well as installation costs", but the per-unit cost is not in the part we read.
- EIA's clothes dryer pages (about pp. 97 and 98): **not read.**

## Refrigerators and freezers

- **EIA, p. 77 (top-mount, 19 ft3) and p. 78 (side-mount, 25 ft3).** Average life 15 years in every column, no range. Weibull footnote (scale, shape, delay) **(10.26, 1.28, 5.13)**; the fetch tool found no source named for it. Total installed cost 2022 dollars: top-mount "670 750 740 750 760 760 750 760" and side-mount "1,400 1,130 1,130 1,130 1,160 1,470" (columns not aligned, verify). A third read of the refrigerator table (a later page with columns 2015 base, 2020 base, 2022 standard, ENERGY STAR) gave retail costs of 1,190 (2015 base) and 920 (2020 base) and said installed cost equals retail cost; this appears to be a different refrigerator type (probably bottom-mount, p. 79 area), and we could not tell which. Verify.
- **EIA freezers.** Chest (p. 83 or 84, verify): life 21 years, retail 510 (2015 base), 590 (2020 base), 680 later; Weibull (21.96, 1.83, 1). Upright (next page): life 21 years, retail 690, 880, 830; "assume same lifetime as chest freezers". Retail costs, not installed.
- **AEO2022 Table 2** (2017 dollars): top-mount 19 ft3 refrigerator $700 minimum and $880 best.
- **LBNL fit** (Lutz 2011): refrigerators, Table 11, 20 observations (RECS data only): median 17.68, shape 1.272, delay 8.874, scale 11.75, mean 19.77. Freezers, Table 12: median 21.21, shape 1.885, delay 6.459, scale 17.92, mean 22.36. These are *longer* than EIA's 15 years for refrigerators. The paper also treats second refrigerators separately (Table 13: scale 53.449, shape 1.827; no usable range).
- No DOE refrigerator average was gathered (not in the ticket's sources).

## Cooking products

EIA pp. 87 to 94, 2022 dollars (retail and installed as printed; installed cost for electric ranges is "around $140 more than retail equipment cost" per EIA's footnote, p. 94). Average life is kind: average.

| Product | EIA page | Average life | Installed cost (base to later) | Weibull as read |
|---|---|---|---|---|
| Gas cooktop | 87 | 15 | 420 (2015 base), 460 later | (14.56, 5.73) |
| Gas oven | 88 | 15 | 870 (2015 base), 920 later | (14.56, 5.73) |
| Gas range | 89 | 15 | 2,900 (2015 base), 920 later (verify: the 2,900 is probably a misread; a second read suggested about 900 in 2015) | not shown separately |
| Electric cooktop | 92 | 17 | 620 base, 1,230 high efficiency | (16.88, 6.99) |
| Electric oven | 93 | 17 | 770 base, 870 high efficiency | (16.88, 6.99) |
| Electric range | 94 | not read | not read (table cut off) | not read |

These Weibulls were printed with only two numbers. The shape values (5.73 and 6.99) are much higher than the water heater and refrigerator shapes (1.3 to 1.8), meaning EIA's cooking lifetimes are tightly clustered around the average (see the derived table), which is unusual and may reflect a minimum and maximum life assumption rather than a fit to data.

## Opinion sources and the ranges they disagree with

- **AEO2022 minimum and maximum life expectancies** ([EIA AEO2022 Residential Demand Module assumptions, Table 5, p. 7](https://www.eia.gov/outlooks/AEO/assumptions/pdf/residential.pdf), dated March 2022): clothes washers 6 to 17 years; dishwashers 10 to 19; clothes dryers 8 to 18; refrigerators 12 to 22; water heaters (gas, electric, oil, propane) 6 to 20 each; gas ranges, cooktops and ovens 9 to 15; electric 10 to 20. The document says that, because of the Weibull shape, some equipment retires before its listed minimum and some survives past its maximum. So these are **inputs to EIA's stock model, not percentiles**, and they are not tied to a stated quantile. They are the only published range found for dishwashers, clothes washers and clothes dryers. Source for the table per EIA's note is its own TSD ("Updated Buildings Sector Appliance and Equipment Costs and Efficiency"); we could not see its full note.
- **InterNACHI** ([life expectancy chart](https://nachi.org/life-expectancy)), from the ticket and the project's earlier data check, not re-read for this note: tank water heater 6 to 12 and refrigerator 9 to 13 years. A trade-association guideline with no named data. Disagrees with DOE and EIA; use only as a pessimistic scenario, if at all.
- Consumer Reports and AHAM figures were not checked.

## What the figures mean (for the decision in #53)

- **DOE's high end is not a P90.** For the dishwasher, DOE's fit used an average of 15.4, a minimum of 5 and a maximum of 50, with the maximum read as the 99th percentile (National Academies review, see above). We did not confirm that the water heater, washer or dryer distributions were built the same way.
- **EIA's min/max life table (AEO) is not a percentile pair.** It is the span the model uses before the Weibull shape spreads units outside it.
- **Weibull parameters are the most direct input.** Three parameters mean a shifted Weibull: lifetime = delay + Weibull(shape, scale). Two parameters (the cooking rows) are read here as delay 0, which is an assumption.
- **Published fits disagree with each other.** For gas storage heaters LBNL's mean is 13.9 and EIA's fit mean is 14.4; for refrigerators LBNL's mean is 19.8 and EIA's is 15. For electric storage heaters LBNL's median is 9.7 against EIA's 13.4 (derived).

## Derived figures (computed here, not published)

quantile = delay + scale x (-ln(1-p))^(1/shape). Years. The "mean check" compares the mean of the parameters with the average printed beside them; a good match is evidence that the parameters were read correctly and in this order.

| Fit | Parameters (scale, shape, delay) | P10 | P50 | P90 | Mean from parameters | Printed average |
|---|---|---|---|---|---|---|
| EIA gas storage | 15.1, 1.76, 1 | 5.2 | 13.3 | 25.3 | 14.44 | 14.5 (match) |
| EIA electric storage | 15.7, 1.57, 1 | 4.7 | 13.4 | 27.7 | 15.10 | 15.1 (match) |
| EIA gas tankless | 21.3, 1.76, 1 | 6.9 | 18.3 | 35.2 | 19.96 | 20 (match) |
| EIA refrigerator | 10.26, 1.28, 5.13 | 6.9 | 12.8 | 24.8 | 14.64 | 15 (0.4 years under; unexplained) |
| EIA chest freezer | 21.96, 1.83, 1 | 7.4 | 19.0 | 35.6 | 20.51 | 21 (0.5 years under; unexplained) |
| EIA gas cooking, delay 0 | 14.56, 5.73, 0 | 9.8 | 13.7 | 16.8 | 13.47 | 15 (**does not match**) |
| EIA electric cooking, delay 0 | 16.88, 6.99, 0 | 12.2 | 16.0 | 19.0 | 15.79 | 17 (**does not match**) |
| LBNL gas storage | 11.64, 1.307, 3.196 | 5.3 | 12.0 | 25.2 | 13.93 | median 11.99, mean 13.93 (match) |
| LBNL electric storage | 13.19, 1.174, 0 | 1.9 | 9.7 | 26.8 | 12.48 | median 9.65, mean 12.48 (match) |
| LBNL refrigerator | 11.75, 1.272, 8.874 | 10.9 | 17.7 | 31.5 | 19.78 | median 17.68, mean 19.77 (match) |
| LBNL freezer | 17.92, 1.885, 6.459 | 11.9 | 21.2 | 34.4 | 22.36 | median 21.21, mean 22.36 (match) |

Notes: the match for the EIA water heaters and the LBNL fits confirms the parameter order. The cooking rows miss by about 1.5 years; adding a delay of 1 year gives means of 14.5 and 16.8, so one possible explanation (a guess, not confirmed) is that the printed averages come from three parameters and the fetch tool dropped the delay. **Verify the cooking Weibulls against the PDF before use.** The long upper tails (P90 of 25 to 35 years) are what a two- or three-parameter Weibull gives, not evidence that units last that long.

## Assumptions and estimates

No estimates were made to fill gaps. Anything below is an assumption a later ticket would have to make explicitly:

1. **Reading a range's two ends as P10 and P90.** The AEO minimum/maximum life table does not say what its ends are. Treating them as P10 and P90 is an assumption (see #53).
2. **Which cost is "the" cost.** EIA gives costs for the installed base, current-standard, ENERGY STAR and high-efficiency units. A preset has to pick one.
3. **Dollar year.** EIA costs are 2022 dollars; DOE dishwasher costs are 2010 and 2020 dollars; the older AEO table is 2017 dollars. None has been moved to a common year. Inflation is the caller's job in this engine.
4. **Cooking Weibull delay.** Two-number parameters read as delay 0.

## What could not be found (gaps)

1. **DOE's own lifetime distribution** (Weibull parameters, or minimum, median and maximum) for water heaters, dishwashers, clothes washers and clothes dryers. Only averages were reached. The lifetime section (IV.F.6) of each rule and the TSD chapter 8 lifetime appendix (Appendix 8D for the 2012 dishwasher TSD) are past the 120,000-character limit of the reading tool, or not hosted anywhere reachable. For the dishwasher only the average, minimum, maximum and P99 note exist (second-hand, via the National Academies review). **Follow-up for someone with browser access:** open [TSD chapter 8 (dishwasher)](https://www1.eere.energy.gov/buildings/appliance_standards/pdfs/dw_dfr_tsd_ch8_rev.pdf) and its Appendix 8D, and the lifetime sections of the 2024 water heater, clothes washer and clothes dryer final rules and TSDs.
2. **EIA's dishwasher, clothes washer and clothes dryer pages** (about pp. 97 to 105 of the full report): not read, so no EIA cost, EIA average life or EIA Weibull for the three products the ticket requires. This leaves **no installed cost for clothes washers or clothes dryers** from DOE or EIA. The ticket requires the row to say so: it does, and no estimate is offered. The EIA appendix PDFs are lighting and commercial equipment and do not hold these pages.
3. **LBNL fits for dishwashers, clothes washers and clothes dryers.** The paper's text for those tables was beyond the part the tool returned (Tables 8 to 10 were not seen), or the paper does not fit them. Not determined.
4. **Water heater cost columns** (see the table: two unlabelled rows each). Verify against the PDF.
5. **DOE lifetime or cost for refrigerators and cooking products**: not gathered.
6. **EIA electric range page (p. 94) and bottom-mount refrigerator page (p. 79)**: cut off.
7. **RECS 2020 microdata** ([EIA](https://www.eia.gov/consumption/residential/data/2020/index.php?view=microdata)): not downloaded (host blocked). A fit from raw data is possible later but out of scope.
8. **Costs for repairing rather than replacing** (for example a water heater anode or element). Not in these sources; relevant to #31.
9. **Geography and rental use.** All sources are United States averages. None separates rentals from owner-occupied homes.
10. **Age of the data.** The LBNL fits use data to about 2007; DOE's 2012 dishwasher distribution used 2010 data.

## Sources

1. EIA, Updated buildings sector appliance and equipment costs and efficiencies, Mar 2023: https://www.eia.gov/analysis/studies/buildings/equipcosts/pdf/full.pdf (read up to about p. 94; stored copy dated 2026-12-14)
2. EIA, AEO2022 Residential Demand Module assumptions, Mar 2022: https://www.eia.gov/outlooks/AEO/assumptions/pdf/residential.pdf (stored copy 2026-12-03); EIA AEO RDM assumptions: https://www.eia.gov/outlooks/aeo/assumptions/pdf/RDM_Assumptions.pdf (stored copy 2026-12-08)
3. DOE, Energy Conservation Standards for Consumer Water Heaters, final rule 2024-05-06: https://www.govinfo.gov/content/pkg/FR-2024-05-06/html/2024-09209.htm (stored copy 2026-12-09); proposed rule: https://www.energy.gov/sites/default/files/2023-07/DOE%20EERE_ECS%20Consumer%20Water%20Heaters_NOPR_0.pdf
4. DOE, Energy Conservation Standards for Dishwashers, direct final rule 2024-04-24: https://www.govinfo.gov/content/pkg/FR-2024-04-24/html/2024-08212.htm ; 2022 TSD: https://www.energy.gov/sites/default/files/2022-01/dw-tsd.pdf ; 2012 TSD chapter 8: https://www1.eere.energy.gov/buildings/appliance_standards/pdfs/dw_dfr_tsd_ch8_rev.pdf
5. DOE, Energy Conservation Standards for Residential Clothes Washers, final rule, Mar 2024: https://www.energy.gov/sites/default/files/2024-02/clothes-washer-ecs-dfr.pdf (stored copy 2026-11-20)
6. DOE, Energy Conservation Standards for Consumer Clothes Dryers, final rule 2024-03-12: https://regulations.justia.com/regulations/fedreg/2024/03/12/2024-04765.html (Federal Register 2024-04765; stored copy date unknown)
7. Lutz et al., Using National Survey Data to Estimate Lifetimes of Residential Appliances, LBNL, Oct 2011: https://www.osti.gov/servlets/purl/1182737
8. National Academies, review of DOE's lifetime method, chapter 7: https://www.nationalacademies.org/read/25992/chapter/7
9. InterNACHI life expectancy chart (opinion): https://nachi.org/life-expectancy
