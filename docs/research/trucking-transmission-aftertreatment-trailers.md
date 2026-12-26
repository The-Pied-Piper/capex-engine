# Research: transmission, aftertreatment and trailer lifetimes (trucking pack)

Ticket: #33. Feeds #34 (the trucking pack presets). Sister notes: [rental-appliances.md](rental-appliances.md), [rental-hvac.md](rental-hvac.md).
Retrieved: all pages below were read on 2026-12-26 through a web-fetch tool that returns a text summary of the page; the PDFs (CARB, NREL) were only read up to the first 100,000 characters.

## Result in one paragraph

**No source found publishes a lifetime distribution, or any P10, P50 or P90, for a heavy-truck transmission, an aftertreatment system (DPF, SCR, DOC) or a semi-trailer.** What exists is warranty terms, cleaning intervals, regulatory "useful life" miles and trade-press opinion. Per the rules in architecture.md ("Published figures become lifetimes"), every lifetime for these three items is therefore an **estimate**, built from the anchors below and labelled as one in the preset (`estimate` note). Nothing here is presented as sourced percentiles.

## How to read this note

- **Sourced** is a number printed in the source. **Estimate** is a judgment; the anchor figures it rests on are listed with it.
- Per architecture.md ("Lifetimes are time only", #30) the engine takes time only. The sources give truck lives in miles; the tables below show miles and a conversion at three assumed annual mileages. The conversion is ours, not a source's, and the pack should state the miles per year it used (#34).
- The sources were not checked against the original documents beyond what the fetch tool returned; figures marked **verify** should be opened before a preset ships.

## Aftertreatment (DPF, DOC, SCR)

| Figure | Value | Kind | Source |
|---|---|---|---|
| DPF cleaning interval, over-the-road truck at about 6 mpg | 350,000 to 400,000 miles (Bruce Stockton, fleet maintenance consultant) | opinion of one consultant; a cleaning, not a replacement | 1 |
| Cummins X15 DPF cleaning interval, by fuel economy | 250,000 to 400,000 (5.5 mpg); 400,000 to 600,000 (5.5 to 6.5 mpg); 600,000 to 800,000 (above 6.5 mpg) | manufacturer guidance; cleaning | 1 |
| Aftertreatment warranties | "500,000 miles or more" (Stockton) | warranty | 1 |
| Average miles before an aftertreatment breakdown | about 213,967, with one fleet at about 1.4 million (Jim Buell, FleetNet America) | fleet-service-data average of any emission repair (code VRMS 043, average cost about $513), not a replacement | 2 |
| Regulatory full useful life, heavy heavy-duty diesel | 435,000 miles or 10 years or 22,000 hours (current); 1,000,000 miles or 15 years proposed in 2020. EPA's December 2026 final rule keeps durability certification at 435,000 miles and delays the longer useful life (650,000) to model year 2031 (source 10, 2026-12-18) | regulation (current) and proposal; a minimum the maker must demonstrate, not a typical life | 3 |
| Engine life (not aftertreatment) | NREL p. 2: engines "currently operate upwards of 800,000 miles to over a million" | statement, not data | 3 |
| Warranty repair cost, 2017 dollars, average per claim | DPF $2,600; DOC $3,800; SCR $5,371 | claims average (MY2012 five-year warranty claims, 10,292 claims across all components) | 4 |

**Gaps.** No replacement (as opposed to cleaning) interval for a DPF, DOC or SCR catalyst; no failure-by-mileage curve (CARB's table 4.A.1 gives claim shares and costs, not mileage; the later tables were not read); no cost to replace a DPF or SCR as a new part (NREL p. 5 only says it assumed an aftertreatment package replacement once mileage passes the maximum useful life, which it calls conservative, and its tables give upfront costs). The EPA final rule was read through a trade-press article, not the rule (**verify**).

**Estimate for #34 (labelled).** This is the "no published life, assumed wide range" row of architecture.md. Anchor: 435,000 miles, the durability a maker must certify to today and under the December 2026 final rule, taken as P10 (few units are expected to fail before it; this is our reading, a minimum is not a stated percentile). The upper end, 1,000,000 miles, is **our width assumption**, informed by NREL's statement that engines run 800,000 to over a million miles; the 2020 proposal that matched it was not adopted in the federal rule. P50 is the midpoint, 717,500. The `estimate` note must say the P10 is a reading of a minimum and the P90 an assumption.

## Transmission

| Figure | Value | Kind | Source |
|---|---|---|---|
| Eaton Cummins Endurant on-road linehaul transmission warranty | 5 years / 750,000 miles standard; extended coverage 6/750,000, 7/750,000 or 7/850,000 for a fee | manufacturer warranty (July 2024 brochure), not a life | 5 |
| Eaton on-road clutch warranty (brochure line "ALL Clutch") | 3 years / 350,000 miles standard | warranty | 5 |
| Lubricant change interval, synthetic | 500,000 miles (Eaton Fuller and Meritor) | maintenance interval (2001 article) | 6 |

**Gaps.** No published transmission life, overhaul interval or percentile from Eaton, Meritor, Allison or an independent study. No sourced rebuild or replacement cost: the only cost chatter found was forum posts, which are not used. (Engine rebuild costs appear in [Overdrive, 2008-12-12](https://www.overdriveonline.com/business/article/14872855/haul-then-haul) but are engine figures, not transmission, and are not used.)

**Estimate for #34 (labelled).** Same architecture.md row. Anchor: 750,000 miles, Eaton's standard on-road linehaul transmission warranty distance (5 years is also a limit, so the figure applies to a truck that reaches 750,000 miles within 5 years; other Eaton on-road linehaul transmissions range from 3 years / 300,000 miles (RT-13/18, UltraShift PLUS VXP) to 5 years / 750,000 miles, per the brochure; 750,000 miles within 5 years is 150,000 miles a year, so at 100,000 miles a year the warranty covers only 500,000 miles), taken as P10. There is no source for the spread: P90 is **our assumption** of twice that, 1,500,000 miles (reason: with no data on spread, a factor of 2 between P10 and P90 is the least that still gives a visibly wide curve rather than false precision), and P50 the midpoint, 1,125,000. The `estimate` note must say all three.

## Trailer

| Figure | Value | Kind | Source |
|---|---|---|---|
| Dry-van life expectancy | "often fall into a 10 to 15-year operational range"; many "well over two decades" if well managed | leasing company's blog (Nov 2025), general estimate | 7 |
| Trailer ages in service | 2.2 years (a for-hire fleet's reefers, flats, tankers) to 17.9 (a construction fleet's dumps and flatbeds); 7 years (LTL vans), 10 (casket maker's vans), 13 (dry-bulk tankers) | a 2011 survey of 50 fleets: **ages of trailers in use, not lives** | 8 |
| Replacement cycle | "no single replacement interval that applies across the industry"; trailers often outlast tractors | ACT Research, no number | 9 |

**Gaps.** No published retirement-age distribution. No trailer replacement cost was gathered (a trailer is a purchase, not a repair; #34 should source the price). All US only.

**Estimate for #34 (labelled).** Reading the 10 to 15 years as P10 and P90 gives P50 12.5 and a very tight curve (shape about 8), which architecture.md calls a sign the range is not a spread. The survey above shows fleets differ much more, so use the "assumed wide range" row: **P10 8 years, P50 13, P90 20.** The 10 to 15 range is the anchor; 8, 13 and 20 are all chosen by us as a width around the anchor (P50 near its midpoint), the reason being the survey's spread; the narrow-range case is covered by the architecture.md row, which takes precedence over the loose-range row here and the `estimate` note must say so.

## Converting miles to years (for the pack)

Illustration only. The engine takes time, so #34 needs a stated annual mileage; these are the estimates above divided by that mileage (years, P10 / P50 / P90). Annual mileage is not from a source in this note.

| Item (P10 / P50 / P90 in miles) | 60,000 mi/yr | 100,000 mi/yr | 120,000 mi/yr |
|---|---|---|---|
| Aftertreatment (435,000 / 717,500 / 1,000,000) | 7.2 / 12.0 / 16.7 | 4.4 / 7.2 / 10.0 | 3.6 / 6.0 / 8.3 |
| Transmission (750,000 / 1,125,000 / 1,500,000) | 12.5 / 18.8 / 25.0 | 7.5 / 11.2 / 15.0 | 6.2 / 9.4 / 12.5 |

Both items are mileage-driven, so a truck running more miles per year reaches them sooner; the trailer is stated in years and does not convert.

## What this means for other tickets

- #34 should ship these three as labelled estimates, not as sourced presets, with the anchors and the miles-per-year assumption in each preset's `estimate` note (`PresetOrigin` has one source and no field for anchors).
- If a better source turns up (an Eaton or Allison durability study, a fleet's own history, EPA's 2027 final rule support documents), replace the estimate and drop the label; a fleet enters its own numbers by editing the `EventDraft` that `PresetCatalog.event_from()` returns.

## Sources

1. Jim Park, "What you should know about aftertreatment system maintenance", Heavy Duty Trucking, 2018-02-13: https://www.truckinginfo.com/articles/what-you-should-know-about-aftertreatment-system-maintenance (retrieved 2026-12-26)
2. "Can emissions repair costs be contained?", Heavy Duty Trucking, 2019-03-13: https://www.truckinginfo.com/articles/can-emissions-repair-costs-be-contained (retrieved 2026-12-26)
3. NREL, On-Road Heavy-Duty Low-NOx Technology Cost Study, NREL/TP-5400-76571, May 2020: https://www.nrel.gov/docs/fy20osti/76571.pdf (Table 1 p. 5, p. 2; retrieved 2026-12-26, first 100,000 characters)
4. CARB, Heavy-Duty Warranty Cost Study Report, Dec 2021, Table IV.A.1 p. 20: https://ww2.arb.ca.gov/sites/default/files/2022-01/warranty_cost_study_final_report.pdf (retrieved 2026-12-26, first 100,000 characters)
5. Eaton, Transmission guide brochure RRSL0001, July 2024, pp. 6 to 8: https://www.eaton.com/content/dam/eaton/products/transmissions/vehicle-transmissions/eaton-transmission-guide-brochure-rrsl0001.pdf (retrieved 2026-12-26)
6. "Geared for Power", Overdrive, 2001-10-03: https://www.overdriveonline.com/business/article/14878163/geared-for-power (retrieved 2026-12-26)
7. TEN Leasing, "What is the life expectancy of a dry van trailer", 2025-11-14: https://tenleasing.com/en/blog/what-is-the-life-expectancy-of-a-dry-van-trailer (retrieved 2026-12-26)
8. Tom Berg, "Aging trailers, healthy freight business push fleets into buying new equipment", Heavy Duty Trucking, 2011-09-20 (survey by Chris Kemmer): https://www.truckinginfo.com/158577/aging-trailers-healthy-freight-business-push-fleets-into-buying-new-equipment (retrieved 2026-12-26)
9. ACT Research, "What is the truck trailer replacement cycle": https://www.actresearch.net/resources/knowledge-center/what-is-the-truck-trailer-replacement-cycle (retrieved 2026-12-26; page has no publication date)
10. Josh Fisher, final EPA 2027 truck rule, FleetOwner, 2026-12-18:  https://www.fleetowner.com/emissions-efficiency/news/55426213/epa-2027-truck-nox-rule-finalized-warranties-def-ncps-and-extended-life (retrieved 2026-12-26)
