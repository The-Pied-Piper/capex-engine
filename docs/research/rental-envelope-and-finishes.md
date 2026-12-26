# Research: windows, siding, flooring, paint, plumbing, electrical, decks and paving (rental and homeowner pack)

Ticket: #52. Feeds #38 (the rental pack presets) and follows the rules in [architecture.md, "Published figures become lifetimes"](../architecture.md#published-figures-become-lifetimes) (#53). Sister notes: [rental-hvac.md](rental-hvac.md), [rental-appliances.md](rental-appliances.md).
Retrieved: 2026-12-26, through a web-fetch tool that returns a text summary of a stored copy of each page (the stored-copy date is given in the Sources list where the tool reported one, otherwise "unknown").

This note records what the sources publish, and what kind of figure each one is. It does not build presets. Where it turns a published range into percentiles it says so and calls it an assumption.

## How to read this note

- **Sourced** means a number printed in the source. **Derived** means computed from sourced numbers (formula shown). **Estimate** means the item has only opinion figures, so any preset built from them must carry an `estimate` note (architecture.md, "Estimates").
- **The NAHB 2007 study was not opened as a PDF.** The ticket's link (standards.nsf.org) is refused by the research environment's proxy, and the fetch tool refuses it too (robots). The study's table was read in a reproduction that a port authority included as its Appendix C-1 (the Port of Seattle's SEA-SIPP technical report), through the same fetch tool, which sometimes paraphrased instead of quoting. Treat every NAHB figure here as **verify**: check it against the original PDF before a preset uses it. InterNACHI's chart (nachi.org) was read directly and its rows are as printed.
- The sources are mostly **not independent**. The InterNACHI chart names no studies, and several of its rows equal NAHB's. Agreement between them is not corroboration. Fannie Mae's and the DCA Office of Affordable Housing's tables are planning tables for multifamily property inspections; they are the only sources aimed at rentals.
- The only **measured** figures in this group are the Swiss study's windows and facade (Kaplan-Meier survival from a household survey, self-reported ages). Everything else is opinion or a planning convention.
- Every kept item is **estimate (opinion source)** unless it says "sourced" in the verdict column.

## Kinds of figure used by the sources

| Source | What its figure is |
| --- | --- |
| InterNACHI chart | A single number or a range of years "determined through research and testing", under maintenance and normal wear, "guidelines only, and not relied upon as guarantees or warranties". It does not say whether a range is min/max, typical spread or a percentile pair. Opinion. |
| NAHB / Bank of America Home Equity, Feb 2007 | The table is a "synopsis of the survey results" of a summer 2006 telephone survey "of manufacturers, trade associations and researchers". Single figures and ranges, "based on first-owner use", "a general guideline only". "Lifetime" has no numeric value and is not defined. Opinion. |
| Fannie Mae Form 4099.F, Aug 2019 | "Standardized average estimated useful life" (EUL) for multifamily, seniors and student housing. An average by convention, not a measured one. Planning table. |
| DCA Office of Affordable Housing, 2011 Expected Useful Life Table | Years for family and elderly construction, with an action (replace, paint, refinish). "50+" means long-lived. Planning table. |
| Swiss working paper (Volland et al., 2019) | 25th, 50th and 75th percentiles of survival time (Kaplan-Meier; never-replaced elements are censored), from slightly more than 2,000 owner-occupied homes in the Swiss Household Energy Demand Survey, waves of 2017 and 2018. The end of life is "any observed replacement or a major renovation" (the paper cannot tell them apart). Ages are self-reported, 10 to 15% are interval midpoints. Sourced (measured), but Swiss. |
| Cost vs. Value 2025 (JLC) | National average job cost of a defined remodeling project, 2025. |
| Angi cost guides | Contractor-marketplace averages and ranges of customer prices; the pages do not say how the range is defined (a range, not a percentile pair). Costs only. |

## Summary table

One row per item. "Verdict" is what this note recommends to #38 and is explained below the table. Lives are in years. A bare single figure is read as an average (form (d) in architecture.md), which is our assumption for the opinion sources (see "Why these verdicts"); two figures are a published range.

| Item | Published lives (source: figure) | Kind | Verdict |
| --- | --- | --- | --- |
| Windows (Swiss figure does not name the frame material; opinion rows are vinyl or fiberglass) | Swiss: P25 26, P50 35, P75 48. NACHI vinyl/fiberglass 20 to 40, double-pane 8 to 20; Fannie 30 (vinyl or aluminum); DCA 20 (family) and 30 (elderly) | Swiss measured quartiles; others opinion | **Keep, sourced** from the Swiss quartiles (form (c)), with the caveat that they cover windows of any frame material; opinion figures as cross-check only |
| Windows, aluminum and aluminum-clad | NACHI 15 to 20; NAHB 15 to 20 | Opinion range (not independent) | Life kept as estimate; no preset until a cost is sourced |
| Windows, wood | NACHI 30+; NAHB 30+ ("some parts may have to be replaced") | Open-ended figure | Leave out (no upper figure) |
| Siding, vinyl | NACHI 60; NAHB lifetime; Fannie 25; DCA 10 (family) and 15 (elderly) | Opinion, from 10 to "lifetime" | **Leave out** |
| Siding, aluminum | NACHI 25 to 40+; Fannie 40 | Opinion; NACHI's range is open-ended and is not used | Life kept as estimate (form (d), Fannie 40); no preset until a cost is sourced |
| Siding, fiber cement | NACHI 100+; NAHB lifetime; Fannie 45 | Opinion | Leave out (beyond any horizon, or 45 on one source) |
| Carpet | NACHI 8 to 10; NAHB 8 to 10; Fannie 7 (multifamily), 10 (seniors), "3+" (students); DCA 7 and 10; Angi "five to 15" and "10 to 20" | Opinion range (NACHI and NAHB the same) | Keep, estimate |
| Vinyl and resilient flooring | NACHI 25; NAHB 50; Fannie 10 / 15 / 7; DCA 10 and 15 | Opinion, 7 to 50 | Life kept as estimate (form (d), 10 from Fannie multifamily and DCA family); no preset until a cost is sourced |
| Laminate | NACHI 15 to 25; NAHB 15 to 25 | Opinion range (same) | Life kept as estimate; no preset until a cost is sourced |
| Hardwood, tile, stone and other hard surfaces | NACHI wood 100+, tile 75 to 100; NAHB lifetime to 100+; Fannie wood 15 (multifamily), tile 20; DCA wood 15 and 20, tile 20 and 30 | Opinion; the planning tables count refinishing and relaying | Leave out (replacement is not a cap-ex event the sources agree on) |
| Exterior paint | NACHI 7 to 10; NAHB 15+; Fannie 5 to 10; DCA wood siding or shingles 10 (family) and 15 (elderly), "prep and paint/stain" | Opinion range | Keep, estimate, on Fannie Mae's 5 to 10 (NACHI's 7 to 10 sits inside it) |
| Interior paint | NACHI 10 to 15; NAHB 15+ ("depends on whether it is washable paint"); DCA repaint at 5 to 8 | Opinion range | Keep, estimate, on NACHI's 10 to 15 |
| Supply pipes, copper | NACHI 50 (another entry 70); Fannie 50 (hot and cold distribution), 30 (hot water supply and return); DCA 50 (hot and cold water distribution; its 30 and 40 rows are site-system lines and are not used). The Fannie Mae and DCA rows name no pipe material, so they are cross-checks only | Opinion, single figures | Keep, estimate (form (d)), at 50 with the spread flagged |
| Supply pipes, PEX | NACHI 40 | Opinion, single figure | Keep, estimate (form (d)); one source |
| Faucets and fixtures | NACHI faucets 15 to 20, hose bibs 20 to 30; NAHB kitchen faucet 15, lavatory and tub faucets 20+, toilet-supply faucets 10; Fannie bathroom fixtures and faucets 15 to 20 (20+ for seniors); DCA bath fixtures 15 and 20 | Opinion range | Life kept as estimate (15 to 20); no preset until a cost is sourced |
| Toilets, cast iron tubs, showerheads | NACHI 100+; NAHB lifetime | Open-ended | Leave out |
| Electrical service panel | NACHI 60; Fannie 50+; DCA 50+ (its separate "Electric Panel 20" row is not used; the table does not say what it covers); Angi: "panels older than 25 years likely require replacement" | Opinion; "50+" is open-ended | Life kept as estimate (form (d), NACHI's 60; spread flagged); no preset until a dated cost is sourced |
| Electrical wiring | NACHI copper 100+; NAHB lifetime; Fannie and DCA "unit wiring" 30 | Conflict between 30 and "lifetime" | **Leave out** |
| Wood deck | NACHI structural 10 to 30, planks 15; NAHB 20 (dry areas 20 to 25, South 10 to 15, North 20 to 30), planks 25; Fannie and DCA 20 | Opinion range | Life kept as estimate (10 to 30); no preset until a replacement cost is sourced (the only deck cost is a new deck addition) |
| Composite deck | NACHI 8 to 25 | Opinion range | Leave out (one source, spans 3x, and no replacement cost; the deck addition cost of 25,096 is not one) |
| Asphalt driveway | NACHI 15 to 20; NAHB 15 to 20; Fannie and DCA 25 | Opinion range | Life kept as estimate (15 to 20); no preset until a cost is sourced |
| Concrete walks and patios | NACHI walks 40 to 50, patios 15 to 25; Fannie concrete pavement 50; DCA 30 | Opinion | Leave out (replacement rare and no cost found) |

### Why these verdicts

- **Windows are the one item with data.** The Swiss quartiles (26, 35, 48) are measured, so they become a sourced preset under form (c): the 25th and 75th percentiles fix a two-parameter Weibull. Derived with the closed form in architecture.md (L = -ln(1-p)): shape = ln(1.3863 / 0.2877) / ln(48 / 26) = 2.565, scale = 26 / 0.2877^(1/2.565) = 42.3 years. Check: its median is 36.6 years against the published 35 (the paper's 95% interval for the median is 33 to 35), about 5% high, and its P10 is 17.6 and P90 58.5 years. The author of the preset should record that mismatch in the YAML comment. Caveats: Swiss homes, frame material not separated, self-reported ages, so it is not purely a replacement or failure age: the paper counts a replacement or a major renovation as the end of life and says it cannot tell them apart (our reading). The opinion figures for vinyl (20 to 40 and below) sit near the lower half of the measured spread, so the opinion charts look conservative against the measurement.
- **Siding, vinyl: left out.** The four sources run from 10 (DCA family) to "lifetime", and none says why. Reading 25 to 60 as P10 and P90 would mean choosing which sources to believe; the data does not say. The Swiss facade quartiles (29, 42, 74) cover facades of Swiss homes (construction not stated), not US siding, so they are not a substitute. A caller who knows their siding can enter their own.
- **Wiring: left out.** Fannie Mae and the DCA say 30 for unit wiring; NACHI and NAHB say a lifetime for copper. These are different things (whole-house rewiring as an event versus never). No cost for either was found, and no source says when a rental owner rewires.
- **Hard flooring: left out.** The long-life sources (100+) mean it is never replaced; the planning tables (15 to 30) assume refinishing or relaying within turnover. A preset would only copy one side of that disagreement.
- **Aluminum siding:** NACHI's "25 to 40+" is open-ended, so it is not read as a range. Only Fannie Mae's single 40 is usable (form (d)), and it has no cost, so no preset yet. #38 may drop it for being uncommon.
- **Single-figure items** (PEX, copper pipe, electrical panel, aluminum siding, vinyl and resilient flooring) are form (d): the shape is borrowed from a published Weibull of a similar product and the scale set so the mean equals the figure. For these this note names the figure only; the borrowed shape is #38's choice, and it must name it. InterNACHI's single figures and Fannie Mae's EULs are read as averages; that is our assumption (InterNACHI does not say what its single figures are), and the preset's `estimate` note must say so. There may be no similar product with a published Weibull to borrow a shape from; if there is none, #38 leaves the item out.
- **Ranges read as P10 and P90 are an assumption.** For every item whose verdict says "estimate" and whose figure is a range (aluminum windows, carpet, laminate, paints, faucets, wood deck, asphalt driveway), no source says what the ends of its range mean. Reading the low end as P10, the high end as P90 and the midpoint as P50 is our assumption (see #53). A narrow range (carpet's 8 to 10) gives a very tight curve and is a sign the range is not a spread.
- **Fannie Mae's three columns** (multifamily, seniors, students) are three conventions for different tenants. Only the multifamily column is quoted as the rental figure except where a row says otherwise.

## Costs

Replacement costs found. Each is the price of a defined job, in the dollars of the year the source labels. None is for a single component in isolation unless the unit says so. The engine inflates from the stated cost date (`cost_as_of`, architecture.md), so presets must not pre-inflate these. The job definitions behind the Cost vs. Value rows come from its project-descriptions page, which appears to be dated October 2006, so the 2025 job may be defined differently; the 2025 window rows link to "upscale" project pages, so the two window costs are for the upscale job (low-E, simulated-divided-light windows) and may overstate a basic rental replacement; the page behind them could not be opened here, so their definitions below come from the 2006-dated description.

| Item | Cost | Unit | Dollar year | Kind | Source |
| --- | --- | --- | --- | --- | --- |
| Windows, vinyl, upscale | 22,073 | 10 double-hung windows, 3 by 5 ft each, insulated low-E, simulated-divided-light vinyl with a simulated woodgrain interior and custom-color exterior, exterior trim to match (2006-dated upscale description; see above) | 2025 | National average job cost | Cost vs. Value 2025 |
| Windows, wood, upscale | 26,781 | the same 10 windows, insulated low-E, simulated-divided-light wood with stained hardwood interior and custom-color aluminum cladding (2006-dated upscale description; see above) | 2025 | National average job cost | Cost vs. Value 2025 |
| Siding, vinyl | 17,950 | 1,250 sq ft replaced, including all trim | 2025 | National average job cost (the national table lists "Vinyl" without saying mid-range or upscale; verify) | Cost vs. Value 2025 |
| Siding, fiber cement | 21,485 | 1,250 sq ft replaced, factory pre-primed and pre-painted, fiber-cement or cellular PVC trim | 2025 | National average job cost | Cost vs. Value 2025 |
| Deck, wood | 18,263 | a new deck addition (the page does not give its size or say it covers replacing an old deck) | 2025 | National average job cost | Cost vs. Value 2025 |
| Deck, composite | 25,096 | a new deck addition, as above | 2025 | National average job cost | Cost vs. Value 2025 |
| Carpet, installed | 3 to 11 per sq ft (a 330 sq ft living room averages 1,780, about 5.40 per sq ft, our division; a later read of the page, headed 2026 and updated 9 Sep 2026, shows an average of 1,776 with no area stated, so treat the average as approximate) | per square foot | 2025 | Range of customer prices; the page gives no average per sq ft | Angi |
| Interior paint | 2 to 6 per sq ft (4,000 to 12,000 for a 2,000 sq ft home; Angi does not define the area its rate applies to) | professional, whole interior | 2025 | Range | Angi |
| Exterior paint | 1.50 to 4 per sq ft (3,000 to 8,000 for a 2,000 sq ft home; area basis undefined) | professional, whole exterior | 2025 | Range | Angi |
| Supply pipes, whole-house repipe | average 7,500; range 1,500 to 15,000 (a mobile home 1,500 to 4,000). Materials per linear foot: PEX 0.40 to 2, CPVC 0.50 to 1, copper 2 to 8 | whole house; the page gives no house size | page headed 2026 | Average and range of customer prices; names no pipe material, so serving both copper and PEX is our assumption | Angi |
| Electrical service panel | average 1,344; range 518 to 2,190 (a later read of the page, headed 2026 and updated 22 Oct 2026, shows a range of 518 to 2,194 and no single average, so the average is unconfirmed), up to 4,500 with moving the panel or raising the amperage | one panel replacement | the first read gave no year; a later read shows 2026 and no price year | Average and range | Angi |


Paint costs are only a range, so #38 must pick one value for the `Dirac` and say so in an `estimate` note. Carpet (1,780 for 330 sq ft) and the repipe (7,500) have a published average, which the `Dirac` can use; using the repipe average for copper or PEX is our assumption, so that cost needs its own `estimate` note.
Costs the sources do not give for a component: a per-window price (the Cost vs. Value job is ten windows; dividing by ten gives 2,207 for the vinyl and 2,678 for the wood, our division; both are for the upscale job and may overstate a basic window), a cost for aluminum windows, and the other items under "No usable source".

## No usable source

These have no figure a preset could use, so none is to be invented.

- **Costs:** none found for aluminum windows, aluminum siding, laminate and vinyl flooring, faucets, wood deck replacement, asphalt driveway, or the electrical panel with a dollar year. These have a life kept as an estimate but **no preset until a cost is sourced**. Also none for hardwood and tile flooring, composite deck replacement, concrete paving, wood windows (only the Cost vs. Value job above) and wiring; those items are left out anyway.
- **Lives:** wood windows (30+ only); vinyl siding (sources contradict); wiring (sources contradict); plumbing drain, waste and vent (not a supply item and not assessed here; InterNACHI lists ABS and PVC waste pipe at 50 to 80 and cast iron at 50 to 60, NAHB cast iron and concrete 100); water supply pipes in galvanized steel or CPVC (not in any source read; InterNACHI also lists plastic water lines at 75 and 50, not used because the row does not name the plastic). Bathroom fixtures other than faucets (NAHB and Fannie Mae bathroom fixtures are quoted in the table, but no cost was found).
- **Spreads:** no source in the opinion group gives a distribution, a percentile or a standard deviation. The Swiss quartiles are the only spread. No opinion source publishes a "typical" figure for its ranges either: the midpoint taken as P50 is our assumption.
- **Warranty effects:** none of these items was checked for warranty terms; warranties are decided in architecture.md, "Warranties".
- **Verification:** the NAHB figures are not checked against the original PDF; the Swiss figures were read from the working paper's Table 2 (version December 2019), not the later journal version; Cost vs. Value's project definitions were read from its project-descriptions page (window and siding projects only; the deck description was not on it), which appears to be dated 2006.

## Sources

All retrieved 2026-12-26 through a fetch tool unless stated. "Stored copy: unknown" means the tool did not report the stored copy's date.

- InterNACHI, [Standard Estimated Life Expectancy Chart for Homes](https://nachi.org/life-expectancy). Stored copy: unknown. Read directly from the chart; rows as printed.
- NAHB / Bank of America Home Equity, Study of Life Expectancy of Home Components, February 2007, original at [standards.nsf.org](https://standards.nsf.org/higherlogic/ws/public/download/348/NAHB%202007%20StudyUseful%20Life%20of%20Home%20Components.pdf) (could not be opened here). Read in its reproduction as Appendix C-1 of the [Port of Seattle SEA-SIPP technical report, 2025-02](https://www.portseattle.org/sites/default/files/2025-02/SEA-SIPP%20Technical%20Report%20Appendix%20C%20Life%20Expectancy%20of%20Building%20Materials.pdf). Stored copy: unknown. Verify.
- Fannie Mae, [Form 4099.F, Appendix F, Estimated Useful Life Tables](https://multifamily.fanniemae.com/media/document/pdf/appendix-f-estimated-useful-life-tables), August 2019. Stored copy: 2026-12-25. Also reproduced as C-3 in the Port of Seattle report.
- DCA Office of Affordable Housing (the report does not say which state), 2011 Expected Useful Life Table (2011 Architectural Manual), read as Appendix C-2 of the Port of Seattle report. Verify.
- Volland, Farsi, Lasvaux and Padey, [Service life of building elements: An empirical investigation](https://arodes.hes-so.ch/record/6431/files/published%20version.pdf?version=1), IRENE Working Paper 20-02, University of Neuchatel, December 2019, Table 2 (owner-occupied homes). Stored copy: unknown. The ticket's ResearchGate link was refused by the proxy.
- JLC, [Cost vs. Value 2025, national](https://www.jlconline.com/cost-vs-value/2025/national/), stored copy 2026-12-25 and [project descriptions](https://www.jlconline.com/cost-vs-value/project-descriptions?o=3). The page does not say whether the dollars are nominal.
- Angi: [repipe](https://www.angi.com/articles/cost-to-repipe-a-house.htm), [electrical panel](https://www.angi.com/articles/cost-replace-circuit-breaker-box.htm), [carpet](https://www.angi.com/articles/carpet-installation-cost-and-advantages.htm), [painting](https://www.angi.com/articles/cost-paint-interior-and-exterior.htm). Stored copies: unknown. Contractor-marketplace guides; costs only, not lives (Angi's carpet page also says "five to 15" and "10 to 20" years, quoted above as opinion).
