# Research: water heater and appliance lifetimes and installed costs (rental and homeowner pack)

Ticket: #50. Feeds #38 (the rental pack presets) and the decision in #53 (how published lifetime figures become P10/P50/P90). Sister note: [rental-hvac.md](rental-hvac.md).
Retrieved: read on 2026-12-15 through a fetch tool that serves stored copies of each page. The stored-copy dates the tool reported are in the Sources list (an unknown date is marked).

This note records what the sources publish, with what each figure *means*. It does not decide how a figure becomes a P10, P50 or P90. Where this note turns a published range into percentiles, it says so and calls it an assumption.

## How to read this note

- **Sourced** means a number printed in the source. **Derived** means we computed it from sourced numbers (the formula is shown). **Estimate** means a judgment with no source behind it. No estimates were made for this note.
- **How the sources were read (important).** As in the HVAC note, the hosts of the DOE, EIA and LBNL documents (eia.gov, energy.gov, www1.eere.energy.gov, govinfo.gov, osti.gov, regulations.gov) could not be downloaded from the research environment. Most figures were read through a web-fetch tool that returns a text summary of a stored copy of the page (dates in the Sources list). That tool only returns the first 120,000 characters of a document, so the DOE final rules and technical support documents (TSDs) could be read only up to their summary sections; their lifetime sections (IV.F.6 and chapter 8 appendices) were out of reach. **The EIA dishwasher, clothes washer, clothes dryer and water heater cost tables were read directly from the EIA PDF on 2026-12-15, in Umar's Chrome browser** (with his approval, the open-source pdf.js library was loaded into the tab to extract the PDF's text; page numbers below are the printed page numbers, which are 4 less than the PDF page index). Text extraction gives numbers in table order without column positions, so column labels for the later columns (2022 ENERGY STAR and the 2030 to 2050 projections) were not mapped; only the first columns (2015 installed base, 2020 installed base, 2022 current standard, 2022 typical) are reported.
- A figure marked **verify** was read at lower confidence (for example a table column that came out jumbled in the fetch tool). Open the page named and check it before a preset is built on it. Figures read from the PDF in the browser are not marked verify unless stated.
- The EIA Weibull footnotes are printed as "(scale, shape, delay)", the order EIA states in its heat pump footnote (see [rental-hvac.md](rental-hvac.md)). A check below confirms that order for most rows.

## Summary table

One row per product. Costs are 2022 dollars for the unit shown, from [EIA, Mar 2023](https://www.eia.gov/analysis/studies/buildings/equipcosts/pdf/full.pdf), unless the cell says otherwise. "Not read" means the source has it but we could not open that page; "not found" means we found no published figure.

| Product | Unit costed | Installed cost, 2022 $ | DOE average life | EIA average life | Published Weibull (scale, shape, delay) |
|---|---|---|---|---|---|
| Gas storage water heater | 40 gal | 740 low to 1,690 high (2022 current standard); EIA says the two ends are the "span of typical values" | about 15 years (storage heaters, 2024 final rule) | 14.5 (13 for the 2015 and 2020 installed base) | EIA: (15.1, 1.76, 1). LBNL: scale 11.64, shape 1.307, delay 3.196 |
| Electric storage water heater | 36 gal | 500 low to 1,310 high (2022 current standard) | about 15 years (storage heaters) | 15.1 (13 for installed base) | EIA: (15.7, 1.57, 1). LBNL: scale 13.19, shape 1.174, delay 0 |
| Heat pump water heater | 36 gal | 870 low to 2,230 high (2022 typical; this table has no current-standard column) | not found separately | 15.1 (same as electric resistance) | none (EIA says same lifetime as electric resistance) |
| Gas tankless water heater | 199 kBtu/h | 920 low to 2,860 high (2022 current standard) | about 20 years (instantaneous heaters) | 20 (19 for installed base) | EIA: (21.3, 1.76, 1) |
| Dishwasher | standard size, 215 cycles/year | 490 (2022 current standard), 520 (2022 typical); retail 310 and 340 (EIA p. 105). DOE 2022 TSD: 441 (baseline, 2020 $) | 15.2 years (2024 rule); 15.4 years (2012 rule) | 15 | EIA: (15.9, 1.8, 1). DOE's own: not found (fragment quoted in the National Academies review, see below) |
| Clothes washer | front-load 3.4 to 4.5 ft3; top-load 3.3 to 3.5 ft3 (capacity in the columns reported) | front-load 880 (2022 current standard), 1,130 (2022 typical); top-load 715 and 715; retail 705 / 930 and 520 / 520 (EIA pp. 101 and 102) | 13.4 years (2024 rule) | no average printed; range 6 to 17 ("span of typical values") | none published |
| Clothes dryer | electric and gas, 7.4 ft3 | electric 710 (2022, standard and typical), 1,110 for the 4.5 ft3 high-efficiency unit; gas 860 to 870; retail 580 and 660 to 670 (EIA pp. 97 and 98) | 14 years (2024 rule) | no average printed; range 8 to 18 ("span of typical values") | none published |
| Refrigerator-freezer | top-mount 19 ft3 / side-mount 25 to 26 ft3 / bottom-mount 19 ft3 | 740 / 1,130 / 920 (2022 current standard); retail equals installed | not found | 15 | EIA: (10.26, 1.28, 5.13). LBNL: scale 11.75, shape 1.272, delay 8.874 |
| Chest / upright freezer | chest 15 to 16 ft3 (EIA p. 83, capacity row, read 2026-12-30); upright 18 ft3 (EIA p. 84, product class 9) | chest 680 (2022), installed equals retail; upright 830 (installed equals retail, read 2026-12-30) | not found | 21 | EIA chest: (21.96, 1.83, 1). LBNL: scale 17.92, shape 1.885, delay 6.459 |
| Gas range, oven, cooktop | cooktop 9 and 23 kBtu/h, oven 16 and 18 kBtu/h and 4.0 or 5.0 ft3 (EIA lists two capacities; see below) | range 920, oven 920, cooktop 460 (2020 base and 2022 typical) | not found | 15 | EIA: (14.56, 5.73), two parameters. Mean mismatch, see check |
| Electric range, oven, cooktop | cooktop 1,200 and 3,700 W, oven 2,000 and 3,400 W and 4.0 or 5.0 ft3; range is a 30-inch unit (see below) | range 770, oven 770, cooktop 620 (2022) | not found | 17 | EIA: (16.88, 6.99), two parameters. Mean mismatch, see check |

The ticket quoted "$750 (top-mount) to $1,130 (side-mount)" next to the gas storage water heater. Those two numbers are the 2020 installed-base **refrigerator** costs (EIA pp. 77 and 78), not water heater costs (confirmed against the PDF). The water heater costs are in the section below.

## Water heaters

**Cost.** EIA pp. 56, 62, 65, 71 and 74, 2022 dollars, read from the PDF. Each table prints two rows labelled "Total Installed Cost (2022$)". The table's note says "Ranges represent the span of typical values", so the first row is the low end and the second row the high end of that span (the numbers support this: the second row is always the larger). EIA does not say what the ends are (minimum and maximum, a percentile pair, or something else). Kind: a range of installed cost, not an average.

| Equipment (EIA page, unit) | 2015 installed base, low to high | 2020 installed base, low to high | 2022 current standard, low to high (heat pump: 2022 typical) |
|---|---|---|---|
| Gas storage (p. 56, 40 gal) | 1,240 to 1,240 (both rows print 1,240) | 1,650 to 2,880 | 740 to 1,690 |
| Electric resistance storage (p. 62, 36 gal) | 590 to 940 | 710 to 1,290 | 500 to 1,310 |
| Heat pump storage (p. 65, 36 gal) | 1,710 to 2,940 | 1,880 to 3,000 | 870 to 2,230 |
| Gas tankless (p. 71, 199 kBtu/h) | 2,590 to 3,820 | 1,760 to 3,350 | 920 to 2,860 |
| Electric tankless (p. 74, 3.5 kW) | 520 in every column | 520 | 520 |

For the gas storage heater the retail equipment cost range is 420 to 990 in 2022 (current standard), so installation adds roughly 320 to 700. EIA footnotes that the analysis averages medium and high draw patterns and that annual maintenance of 20 dollars assumes the tank is drained and flushed (done in 10 percent of households). The later columns (2022 ENERGY STAR and the 2030 to 2050 projections) are in the PDF and were not mapped.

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
- The EIA water heater pages print no range row for average life. EIA does not say whose fit the footnotes are; the AEO documentation says retirement Weibull parameters are "generally sourced from DOE Technical Support Documents" ([EIA RDM Assumptions](https://www.eia.gov/outlooks/aeo/assumptions/pdf/RDM_Assumptions.pdf), pp. 7 and 8), so they are probably DOE's, but that is a statement about "generally".

**Lifetime, LBNL fit.** [Lutz et al., LBNL, Oct 2011](https://www.osti.gov/servlets/purl/1182737), fitted Weibulls to RECS and American Housing Survey age data, 29 observations each. Table 6, gas storage: median 11.99, shape 1.307, delay 3.196, scale 11.64, mean 13.93. Table 7, electric storage: median 9.65, shape 1.174, delay 0, scale 13.19, mean 12.48. The data run to about 2007 (the fetch tool did not show which years went into which table). The electric fit has a shape near 1 (a nearly constant failure rate) and implies a P10 under 2 years (derived), which looks like a poor description of a tank that wears out. The paper's Table 14 compares its fits with an Appliance Magazine benchmark; we saw that it exists but not its numbers.

## Dishwashers

- **DOE average: 15.2 years.** DOE's 2024 dishwasher final rule, section I.A ([Federal Register 2024-04-24, 2024-08212](https://www.govinfo.gov/content/pkg/FR-2024-04-24/html/2024-08212.htm), also [DOE PDF](https://www.energy.gov/sites/default/files/2024-04/dw_dfr_km1.pdf)): "the average lifetime of dishwashers, which is estimated to be 15.2 years" (section IV.F.6, not reachable). The 2022 TSD says the same ([dw-tsd.pdf](https://www.energy.gov/sites/default/files/2022-01/dw-tsd.pdf), executive summary). Kind: average.
- **DOE 2012 rule: 15.4 years.** [TSD chapter 8, section 8.2.3](https://www1.eere.energy.gov/buildings/appliance_standards/pdfs/dw_dfr_tsd_ch8_rev.pdf): "calculated the average lifetime for both product classes at 15.4 years" (Figure 8.2.3 is labelled mean 15.43 years). This section gives the Weibull formula and points to Appendix 8D for the values; **we could not reach Appendix 8D**. Data gathered 2010.
- **A fragment of DOE's distribution** appears in the National Academies review: DOE's table lists "Weibul distribution with shape parameter 16.25, and location parameter 2.18" and "average=15.4 years, minimum=5 years and maximum=50 years", with the maximum taken as the 99th percentile ([chapter 7, Table 4A.2, p. 96](https://www.nationalacademies.org/read/25992/chapter/7); the committee's comment on Appendix 8.D.3 is at about p. 96 to 97, page read from a text copy). **Do not use "16.25" and "2.18" as shape and delay without checking.** A shifted Weibull with delay 2.18 and mean 15.4 needs scale times Gamma(1+1/shape) = 13.22, and Gamma(1+1/shape) cannot go below about 0.886, so a scale of 16.25 is impossible (checked, derived). The review's text probably mislabels the parameters (for example, 16.25 may be a scale, with a different shape). If 16.25 is a scale and 2.18 a shape with delay 0, the mean would be about 14.4 and the P99 about 33 (derived), which fits neither the stated 15.4 nor 50, so the table does not look self-consistent as quoted. The only reliable parts are the average (15.4), the minimum (5), the maximum (50) and that the maximum is a P99.
- **Cost (2010 dollars, 2012 rule).** TSD chapter 8, Table 8.2.6, standard baseline unit: product price $327.45, installation $303.00, total installed cost $630.45 (compact: $621.43). **Cost (2020 dollars, 2022 TSD).** Table ES.3.6.1, standard-size average installed cost: baseline $441, rising to $617 at the highest efficiency level (EL4); compact baseline $485. These are costs DOE used for its savings model, in different dollar years that disagree with each other ($630 in 2010 dollars against $441 in 2020 dollars is a large drop; we could not see why, for example a change of what the installation figure covers). Neither is EIA's number.
- **EIA, p. 105** (read from the PDF). Average life 15 years in every column. Weibull footnote **(15.9, 1.8, 1)** (scale, shape, delay; parameter order as for the water heaters). Mean from the parameters 15.14, P10 5.6, P50 14.0, P90 26.3 (derived). Retail equipment cost (2022 dollars): 440 (2015 installed base), 380 (2020 installed base), 310 (2022 current standard), 340 (2022 typical). **Total installed cost (2022 dollars): 840, 570, 490 and 520** in the same four columns; high-efficiency units 610 to 690. All values assume 215 cycles a year (10 CFR 430 Appendix C1); maintenance costs negligible. The footnote does not say whose fit the Weibull is, but it is close to DOE's own average (15.2 to 15.4). This is the closest thing to a published distribution for the dishwasher.

## Clothes washers

- **DOE average: 13.4 years.** [DOE clothes washer final rule, Mar 2024](https://www.energy.gov/sites/default/files/2024-02/clothes-washer-ecs-dfr.pdf), section I.A: the payback is "less than the average lifetime of RCWs, which is estimated to be 13.4 years (see section IV.F.6 of this document)". Kind: average. Section IV.F.6 not reachable. No Weibull, minimum, median or maximum, and no installed cost found.
- **EIA, pp. 101 (front-load) and 102 (top-load)** (read from the PDF). Life: two rows, **6 and 17 years**, the same in every column. No average and no Weibull footnote are printed; the note says "The range for average life represents the span of typical values." Front-load (3.4 to 4.5 ft3 across the reported columns): retail 735 (2015 installed base), 1,000 (2020), 705 (2022 current standard), 930 (2022 typical); **total installed cost 915, 1,175, 880 and 1,130** (2022 dollars). Top-load (3.3 to 3.5 ft3 across the reported columns; the ENERGY STAR column is 4.4 ft3): retail 590, 590, 520, 520; **total installed 765, 765, 715, 715**. Annual maintenance 15 dollars. The current standard took effect in January 2018. The 6 to 17 range matches the AEO min/max table below.
- LBNL's clothes washer fit: not in the part of the paper that could be read.

## Clothes dryers

- **DOE average: 14 years.** [DOE clothes dryer final rule, Federal Register 2024-03-12, 2024-04765](https://regulations.justia.com/regulations/fedreg/2024/03/12/2024-04765.html), section I.A: "the average lifetime of consumer clothes dryers, which is estimated to be 14 years (see section IV.F of this document)". Kind: average. Section IV.F not reachable. No Weibull, minimum, median, maximum or installed cost found in the rule. The rule's table footnote says costs "include incremental equipment costs as well as installation costs", but the per-unit cost is not in the part we read.
- **EIA, pp. 97 (electric) and 98 (gas)** (read from the PDF). Life: two rows, **8 and 18 years**, in every column; no average and no Weibull printed ("the range for average life represents the span of typical values"). Electric, 7.4 ft3: retail 580, total installed cost **710** (2022 dollars) in the installed-base, current-standard and typical columns; the 4.5 ft3 ENERGY STAR high-efficiency unit 980 retail and **1,110** installed. Gas, 7.4 ft3: retail 660 to 670, **installed 860 to 870**. Maintenance negligible (EIA cites DOE: 2.7 percent of electric and 3.3 percent of gas dryers are repaired each year). Current standard in effect since January 2015.

## Refrigerators and freezers

- **EIA pp. 77 (top-mount, 19 ft3), 78 (side-mount, 25 to 26 ft3) and 79 (bottom-mount, 19 ft3)** (read from the PDF). Average life 15 years in every column, no range. Weibull footnote (scale, shape, delay) **(10.26, 1.28, 5.13)** on all three; no source named. Retail and total installed cost are identical (2022 dollars), in the columns 2015 installed base, 2020 installed base, 2022 current standard, 2022 typical: top-mount **670, 750, 740, 750**; side-mount **1,400, 1,130, 1,130, 1,130**; bottom-mount **1,190, 920, 920, 920**. This is where the ticket's "750 to 1,130" comes from: the 2020 installed-base top-mount and side-mount units.
- **EIA freezers** (read from the PDF). Chest (p. 83): life 21 years, Weibull (21.96, 1.83, 1), retail and installed cost both 510 (2015 installed base), 590 (2020), 680 (2022). Upright (p. 84): life 21 years, retail and installed 690, 880, 830; "assume same lifetime as chest freezers".
- **AEO2022 Table 2** (2017 dollars): top-mount 19 ft3 refrigerator $700 minimum and $880 best.
- **LBNL fit** (Lutz 2011): refrigerators, Table 11, 20 observations (RECS data only): median 17.68, shape 1.272, delay 8.874, scale 11.75, mean 19.77. Freezers, Table 12: median 21.21, shape 1.885, delay 6.459, scale 17.92, mean 22.36. These are *longer* than EIA's 15 years for refrigerators. The paper also treats second refrigerators separately (Table 13: scale 53.449, shape 1.827; no usable range).
- No DOE refrigerator average was gathered (not in the ticket's sources).

## Cooking products

EIA pp. 87 to 94 (read from the PDF), 2022 dollars. Costs are in the columns 2015 installed base, 2020 installed base, 2022 typical, 2022 high efficiency. Average life is kind: average, one row, no range. Unit sizes (EIA's typical capacities): gas cooktop 9 and 23 kBtu/h; gas oven 16 and 18 kBtu/h with 4.0 and 5.0 ft3 cavity; electric cooktop 1,200 and 3,700 W; electric oven 2,000 and 3,400 W with 4.0 and 5.0 ft3 cavity; ranges are standard 30-inch units. EIA footnotes for electric ranges: installed cost is "around $140 more than retail equipment cost" for a typical unit.

| Product | EIA page | Average life | Total installed cost, 2022 $ | Weibull (scale, shape) |
|---|---|---|---|---|
| Gas cooktop | 87 | 15 | 420, 460, 460, 480 | (14.56, 5.73) |
| Gas oven | 88 | 15 | 870, 920, 920, 950 | (14.56, 5.73) |
| Gas range | 89 | 15 | 900, 920, 920, 1,000 | (14.56, 5.73) (same footnote) |
| Electric cooktop | 92 | 17 | 620, 620, 620, 1,230 | (16.88, 6.99) |
| Electric oven | 93 | 17 | 770, 770, 770, 870 | (16.88, 6.99) |
| Electric range | 94 | 17 | 770, 770, 770, 1,050 (retail 630, 630, 630, 900) | (16.88, 6.99) (same footnote) |

EIA states these footnotes as **two** parameters, "scale (α) and shape (β)", with no delay, unlike the water heater, dishwasher and refrigerator footnotes, which say "scale, shape, and delay". So delay 0 is what EIA printed, not our assumption. The high shape values (5.73 and 6.99, against 1.3 to 1.8 for water heaters) mean lifetimes clustered tightly around the average, which looks like a minimum/maximum life assumption rather than a fit to data. The parameters do not reproduce EIA's own printed averages (see the derived table).

## Left out of the rental pack (#38), added by #126

The pack takes one preset per item with a sourced life and cost. #126 added the items that #38 left out, after reading EIA pp. 74, 84 and 98 again from the PDF on 2026-12-30 (Chrome and pdf.js): `rental.cooktop-gas`, `rental.oven-gas`, `rental.cooktop-electric`, `rental.oven-electric` (pp. 87, 88, 92, 93, as tabled above), `rental.freezer-upright` (p. 84), `rental.water-heater-electric-tankless` (p. 74) and `rental.clothes-dryer-gas` (p. 98). Nothing from this note is left out now.

Read on 2026-12-30 (2022 dollars):
- **Upright freezer (p. 84, 18 ft3, product class 9):** life 21 years in every column; total installed cost equals retail: 690 (2015 installed base), 880 (2020 installed base), 830 (2022 current standard and typical). The note says "assume same lifetime as chest freezers", so the chest Weibull (21.96, 1.83, 1) is used. The preset takes 830.
- **Electric tankless water heater (p. 74, 3.5 kW):** average life 20 years in every column; total installed cost 520 in every column (retail 260). The page says "assume same lifetime as gas-fired instantaneous water heaters", so the gas tankless Weibull (21.3, 1.76, 1) is used. EIA prints no range for this cost, so the preset has no cost estimate.
- **Gas clothes dryer (p. 98, 7.4 ft3):** life rows 8 and 18 (span of typical values), no average and no Weibull; total installed cost 860 (2015 installed base), then 870 in the 2020 installed-base, 2022 current-standard and 2022 typical columns. The preset takes 870 and the same borrowed-shape life as the electric dryer (DOE's 14 years is for all consumer dryers).

## Opinion sources and the ranges they disagree with

- **AEO2022 minimum and maximum life expectancies** ([EIA AEO2022 Residential Demand Module assumptions, Table 5, p. 7](https://www.eia.gov/outlooks/AEO/assumptions/pdf/residential.pdf), dated March 2022): clothes washers 6 to 17 years; dishwashers 10 to 19; clothes dryers 8 to 18; refrigerators 12 to 22; water heaters (gas, electric, oil, propane) 6 to 20 each; gas ranges, cooktops and ovens 9 to 15; electric 10 to 20. The document says that, because of the Weibull shape, some equipment retires before its listed minimum and some survives past its maximum. So these are **inputs to EIA's stock model, not percentiles**, and they are not tied to a stated quantile. The washer and dryer ranges are the same as the ranges printed on EIA's own cost pages (6 to 17 and 8 to 18); the dishwasher's AEO range (10 to 19) is different from the cost pages, which give 15 years with a Weibull. Source for the table per EIA's note is its own TSD ("Updated Buildings Sector Appliance and Equipment Costs and Efficiency"); we could not see its full note.
- **InterNACHI** ([life expectancy chart](https://nachi.org/life-expectancy)), from the ticket and the project's earlier data check, not re-read for this note: tank water heater 6 to 12 and refrigerator 9 to 13 years. A trade-association guideline with no named data. Disagrees with DOE and EIA; use only as a pessimistic scenario, if at all.
- Consumer Reports and AHAM figures were not checked.

## What the figures mean (for the decision in #53)

- **DOE's high end is not a P90.** For the dishwasher, DOE's fit used an average of 15.4, a minimum of 5 and a maximum of 50, with the maximum read as the 99th percentile (National Academies review, see above). We did not confirm that the water heater, washer or dryer distributions were built the same way.
- **EIA's min/max life table (AEO) is not a percentile pair.** It is the span the model uses before the Weibull shape spreads units outside it.
- **Weibull parameters are the most direct input.** Three parameters mean a shifted Weibull: lifetime = delay + Weibull(shape, scale). The design's `Weibull(shape, scale)` in docs/architecture.md has no delay, so a published delay cannot be entered as is: either the design changes or #38 refits (for example through `fitted_from`); that is for #38 and #53 to decide. The cooking rows are printed by EIA as two parameters (scale and shape, no delay), so delay 0 is what EIA printed.
- **Published fits disagree with each other.** For gas storage heaters LBNL's mean is 13.9 and EIA's fit mean is 14.4; for refrigerators LBNL's mean is 19.8 and EIA's is 15. For electric storage heaters LBNL's median is 9.7 against EIA's 13.4 (derived).

## Derived figures (computed here, not published)

quantile = delay + scale x (-ln(1-p))^(1/shape). Years. The "mean check" compares the mean of the parameters with the average printed beside them; a good match is evidence that the parameters were read correctly and in this order.

| Fit | Parameters (scale, shape, delay) | P10 | P50 | P90 | Mean from parameters | Printed average |
|---|---|---|---|---|---|---|
| EIA gas storage | 15.1, 1.76, 1 | 5.2 | 13.3 | 25.3 | 14.44 | 14.5 (match) |
| EIA electric storage | 15.7, 1.57, 1 | 4.7 | 13.4 | 27.7 | 15.10 | 15.1 (match) |
| EIA gas tankless | 21.3, 1.76, 1 | 6.9 | 18.3 | 35.2 | 19.96 | 20 (match) |
| EIA refrigerator | 10.26, 1.28, 5.13 | 6.9 | 12.8 | 24.8 | 14.64 | 15 (0.4 years under; unexplained, see the notes below the table) |
| EIA dishwasher | 15.9, 1.8, 1 | 5.6 | 14.0 | 26.3 | 15.14 | 15 (match) |
| EIA chest freezer | 21.96, 1.83, 1 | 7.4 | 19.0 | 35.6 | 20.51 | 21 (0.5 years under; unexplained) |
| EIA gas cooking, delay 0 | 14.56, 5.73, 0 | 9.8 | 13.7 | 16.8 | 13.47 | 15 (**does not match**) |
| EIA electric cooking, delay 0 | 16.88, 6.99, 0 | 12.2 | 16.0 | 19.0 | 15.79 | 17 (**does not match**) |
| LBNL gas storage | 11.64, 1.307, 3.196 | 5.3 | 12.0 | 25.2 | 13.93 | median 11.99, mean 13.93 (match) |
| LBNL electric storage | 13.19, 1.174, 0 | 1.9 | 9.7 | 26.8 | 12.48 | median 9.65, mean 12.48 (match) |
| LBNL refrigerator | 11.75, 1.272, 8.874 | 10.9 | 17.7 | 31.5 | 19.78 | median 17.68, mean 19.77 (match) |
| LBNL freezer | 17.92, 1.885, 6.459 | 11.9 | 21.2 | 34.4 | 22.36 | median 21.21, mean 22.36 (match) |

Notes: the match for the EIA water heaters, the dishwasher and the LBNL fits confirms the parameter order. The cooking rows miss by about 1.5 years; adding a delay of 1 year gives means of 14.5 and 16.8, so one possible explanation (a guess, not confirmed) is that EIA computed the averages with a delay it did not print. The parameters were confirmed against the PDF, so the mismatch is in EIA's own table. **Do not take the cooking averages and Weibulls as a pair without resolving this.** The refrigerator and chest freezer means come out 0.4 to 0.5 years under their printed averages (14.64 against 15, 20.51 against 21); this is unexplained and may be EIA rounding. The long upper tails (P90 of 25 to 35 years) are what a two- or three-parameter Weibull gives, not evidence that units last that long.

## Assumptions and estimates

No estimates were made to fill gaps. Anything below is an assumption a later ticket would have to make explicitly:

1. **Reading a range's two ends as P10 and P90.** The AEO minimum/maximum life table does not say what its ends are. Treating them as P10 and P90 is an assumption (see #53).
2. **Which cost is "the" cost.** EIA gives costs for the installed base, current-standard, ENERGY STAR and high-efficiency units. A preset has to pick one.
3. **Dollar year.** EIA costs are 2022 dollars; DOE dishwasher costs are 2010 and 2020 dollars; the older AEO table is 2017 dollars. None has been moved to a common year, and none should be by the preset author: per docs/architecture.md, a preset sets `cost_as_of` to the cost's own date and the engine's inflation layers apply from there, so pre-inflating a figure would inflate it twice.
4. **Cooking Weibull delay.** EIA prints two parameters, so delay 0; the printed averages suggest EIA may have used about 1 year.

## What could not be found (gaps)

1. **DOE's own lifetime distribution** (Weibull parameters, or minimum, median and maximum) for water heaters, dishwashers, clothes washers and clothes dryers. Only averages were reached. The lifetime section (IV.F.6) of each rule and the TSD chapter 8 lifetime appendix (Appendix 8D for the 2012 dishwasher TSD) are past the 120,000-character limit of the reading tool, or not hosted anywhere reachable. For the dishwasher only the average, minimum, maximum and P99 note exist (second-hand, via the National Academies review). **Follow-up for someone with browser access:** open [TSD chapter 8 (dishwasher)](https://www1.eere.energy.gov/buildings/appliance_standards/pdfs/dw_dfr_tsd_ch8_rev.pdf) and its Appendix 8D, and the lifetime sections of the 2024 water heater, clothes washer and clothes dryer final rules and TSDs.
2. **No published distribution for clothes washers and clothes dryers.** EIA gives only a life range (6 to 17 and 8 to 18 years) for them and no Weibull; DOE's own distributions were out of reach. The ticket asked for the distribution or a statement that it could not be found; this is that statement. What a preset could use instead: the range (assumption in #53) and DOE's averages. Costs for both products are sourced from EIA (above); none is estimated.
3. **LBNL fits for dishwashers, clothes washers and clothes dryers.** The paper's text for those tables was beyond the part the tool returned (Tables 8 to 10 were not seen), or the paper does not fit them. Not determined.
4. **Later EIA cost columns** (2022 ENERGY STAR and the 2030 to 2050 projections) were not mapped to their column headers for any product; only the 2015, 2020 and 2022 columns are reported. Water heater costs are ranges (low to high) because that is how EIA prints them; EIA does not say what the ends are.
5. **DOE lifetime or cost for refrigerators and cooking products**: not gathered.
6. **EIA upright freezer installed cost** (p. 84): no longer a gap; read on 2026-12-30, 830 in the 2022 columns.
7. **RECS 2020 microdata** ([EIA](https://www.eia.gov/consumption/residential/data/2020/index.php?view=microdata)): not downloaded (host blocked). A fit from raw data is possible later but out of scope.
8. **Costs for repairing rather than replacing** (for example a water heater anode or element). Not in these sources; relevant to #31.
9. **Geography and rental use.** All sources are United States averages. None separates rentals from owner-occupied homes.
10. **Age of the data.** The LBNL fits use data to about 2007; DOE's 2012 dishwasher distribution used 2010 data.

## Sources

1. EIA, Updated buildings sector appliance and equipment costs and efficiencies, Mar 2023: https://www.eia.gov/analysis/studies/buildings/equipcosts/pdf/full.pdf (pp. 56 to 107 read directly from the PDF in Umar's Chrome browser on 2026-12-15, and pp. 74, 83, 84 and 98 again on 2026-12-30, text extracted with pdf.js; the fetch tool's stored copy dated 2026-12-14 also covered up to about p. 94)
2. EIA, AEO2022 Residential Demand Module assumptions, Mar 2022: https://www.eia.gov/outlooks/AEO/assumptions/pdf/residential.pdf (stored copy 2026-12-03); EIA AEO RDM assumptions: https://www.eia.gov/outlooks/aeo/assumptions/pdf/RDM_Assumptions.pdf (stored copy 2026-12-08)
3. DOE, Energy Conservation Standards for Consumer Water Heaters, final rule 2024-05-06: https://www.govinfo.gov/content/pkg/FR-2024-05-06/html/2024-09209.htm (stored copy 2026-12-09); proposed rule: https://www.energy.gov/sites/default/files/2023-07/DOE%20EERE_ECS%20Consumer%20Water%20Heaters_NOPR_0.pdf
4. DOE, Energy Conservation Standards for Dishwashers, direct final rule 2024-04-24: https://www.govinfo.gov/content/pkg/FR-2024-04-24/html/2024-08212.htm ; 2022 TSD: https://www.energy.gov/sites/default/files/2022-01/dw-tsd.pdf ; 2012 TSD chapter 8: https://www1.eere.energy.gov/buildings/appliance_standards/pdfs/dw_dfr_tsd_ch8_rev.pdf
5. DOE, Energy Conservation Standards for Residential Clothes Washers, final rule, Mar 2024: https://www.energy.gov/sites/default/files/2024-02/clothes-washer-ecs-dfr.pdf (stored copy 2026-11-20)
6. DOE, Energy Conservation Standards for Consumer Clothes Dryers, final rule 2024-03-12: https://regulations.justia.com/regulations/fedreg/2024/03/12/2024-04765.html (Federal Register 2024-04765; stored copy date unknown)
7. Lutz et al., Using National Survey Data to Estimate Lifetimes of Residential Appliances, LBNL, Oct 2011: https://www.osti.gov/servlets/purl/1182737 (read 2026-12-15 through the fetch tool, which did not report its stored-copy date)
8. National Academies, review of DOE's lifetime method, chapter 7: https://www.nationalacademies.org/read/25992/chapter/7 (stored copy 2026-12-06)
9. InterNACHI life expectancy chart (opinion): https://nachi.org/life-expectancy (read in the project's earlier data check, 2026-12-15; not re-read)
