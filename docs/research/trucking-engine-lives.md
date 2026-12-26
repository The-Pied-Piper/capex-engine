# Research: engine B10/B50 lives (trucking pack)

Ticket: #32. Feeds #34 (trucking pack presets) and follows #30 (lifetimes are time only) and #53 (how published figures become lifetimes).
Retrieved: 2026-12-26, unless a row says otherwise.

## Answer in short

- Newer figures exist from four makers (Paccar, International, Detroit, Volvo). Paccar's 2020 and 2021 brochures and 2021 MX-13 spec sheet print a B10 design life of 1 million miles (MX-13 and MX-11), limited to linehaul use. International's S13 page (dated 2024-12-02) prints a B10 design life of 1.2 million miles. Paccar's 2024 spec sheets no longer print a B10 (they say "multimillion-mile endurance testing"), and the 2022 DD15 Gen 5 and 2026 Cummins X15 pages we could read print no B-life.
- Other makers: Detroit's own brochures print a B50 of 1.0 million miles for the DD13 (©2020) and 1.2 million for the DD15 (©2017); Volvo's D13TC page (undated) prints a B50 of 1.2 million, and a 2016 article quotes the same for the D11 and D13. Paccar (2011 to 2021, 1.0 million), International (2017 and 2024, 1.2 million) and Detroit (2011 to 2020) each repeat their own figure, unchanged.
- No heavy-duty tractor engine has both a P10 and a P50: each maker states one of the two. (The one same-engine pair is a medium-duty Cummins 6.7 L, see the CARB bullet below.) So nothing for a tractor fixes a Weibull on its own (form (c) in architecture.md, "Published figures become lifetimes"). Pairing makers needs an assumption, and the figures conflict (see "What the pack can do with these").
- No fleet-measured B-life was found. Every heavy-duty B10 and B50 figure is a manufacturer claim. The Cummins 6.7 L pair is not: CARB took it from Cummins Hub and Diesel Hub, and Diesel Hub gives no source for it. One survey-based statement exists: CARB's June 2020 Omnibus staff report (pp. ES-6 to ES-7) cites MacKay 2019 that Class 8 trucks "frequently operate upwards of 850,000 miles before engine rebuilds" (read through a reviewer's summary; the PDF's Figure ES-4 and Table I-8 were not read). It is a rebuild mileage with no percentile, so it is not read as a P-anything.
- CARB's 2018 warranty staff report, Table II-4 (PDF page 49, printed II-13; read 2026-12-26 in Umar's Chrome with pdf.js, [PDF](https://ww2.arb.ca.gov/sites/default/files/barcu/regact/2018/hdwarranty18/isor.pdf)), collects maker figures from product sheets of 2009 to 2018. For Class 8 it lists Detroit DD13 B50 1,000,000, Detroit B50 1,200,000 (DD15, 2009 source), International (12.4 L) B10 1,200,000 and Paccar (12.9 L) B10 1,000,000: the same figures as above, so it adds no Class 8 engine with both a B10 and a B50. Its one engine with both is a medium-duty one: Cummins 6.7 L, Class 4 and 5, B10 250,000 and B50 350,000 miles (sources: Cummins Hub and Diesel Hub, 2018). Other medium-duty rows: Ford 6.7 L B10 500,000; International 9.3 L B50 550,000; Detroit 5.1 L B10 400,000; Isuzu 5.2 L B10 375,000. The 2018 CARB text says B-lives run "from 250,000 to over 1.2 million miles". This is the only P10 and P50 pair for one engine found, and it is not a tractor engine; the pack's annual-miles figure for a medium-duty truck is a separate question (see the Isuzu note).
- A lifetime converted from miles is an estimate: its `estimate` note states the source miles and the annual-miles assumption.

## How to read this note

- **Sourced** is a number printed in the source. **Derived** is computed here from sourced numbers (the formula is shown). **Assumption** is our choice and is labelled.
- Most pages were read through a web-fetch tool that returns a text summary of the page (some from a stored copy, with the date it was stored). The quotes below are what that tool returned. **Before a preset is built from a figure, open the page and check it.** The newest page for each maker (Paccar 2021, International 2024, Detroit 2020, Volvo undated) is the one a preset would rest on.
- Definition (dieselhub.com, no date): B10 life is the miles of operation before 10% of engines need a major repair, overhaul or replacement; B50 is the same for 50%. "Major" means work that needs the cylinder heads off or the oil pan down. So these are overhaul-or-replacement lives, which matches the engine event the pack models (see #31 for overhaul versus replacement cost).

## Published figures

All in miles, roughly newest first. "Class" is the engine class as the source states it. The conversion uses the annual-miles assumption in the next section.

| Date of source | Engine and class | Figure | Miles | Years at the assumption | Source |
|---|---|---|---|---|---|
| 2024-12-02 | International S13 (12.7 L, heavy-duty) | B10 design life | 1,200,000 | 19.26 | [International Used Truck Centers, S13 specs](https://www.internationalusedtrucks.com/s13-integrated-powertrain-specs/) (a dealer site, © International Motors); a Rush Truck Centers [S13 page](https://www.rushtruckcenters.com/s13-integrated-powertrain) (undated dealer page) prints the same |
| 2017-02 | International A26 (12.4 L, heavy-duty) | B10 design life; International defines it as 90% of engines enduring 1.2 million miles before the first major repair | 1,200,000 | 19.26 | [A26 brochure, 02/2017](https://www.waterstruck.com/assets/A26-Brochure-0717.pdf); also [Trucking Info, 2017-06-19](https://www.truckinginfo.com/157492/the-latest-fuel-sipping-engines) |
| 2020 | Detroit DD13 (heavy-duty) | B50 ("B50 life of one million miles") | 1,000,000 | 16.05 | [Detroit DD13 brochure, ©2020](https://njtruck.com/wp-content/uploads/2020/11/Detroit_DD13.pdf) |
| 2017 | Detroit DD15 (heavy-duty) | B50 | 1,200,000 | 19.26 | [Detroit DD15 brochure, ©2017](https://njtruck.com/wp-content/uploads/2020/11/Detroit_DD15.pdf) |
| undated | Volvo D13TC (heavy-duty) | B50 ("1.2 million mile B50 life") | 1,200,000 | 19.26 | [Volvo Trucks D13TC page](https://www.volvotrucks.us/trucks/powertrain/d13tc/) |
| 2017-03-13 | Isuzu 4HK1-TC (5.2 L, medium-duty, Class 6 FTR) | B10, raised from 310,000 | 375,000 | 30.45 at 12,317 miles a year (see below) | [Trucking Info, "Isuzu's diesel engine durability upped to 375,000 miles"](https://www.truckinginfo.com/news/isuzus-diesel-engine-durability-upped-to-375-000-miles) |
| 2021 | Paccar MX-13, heavy-duty, linehaul only (the Kenworth brochure says so) | B10 design life | 1,000,000 | 16.05 | [Peterbilt MX-13 spec sheet, ©2021](https://www.peterbilt.com/static-assets/documents/resources/pac56_mx13specsheet_2021_final_digitalhires.pdf) ("over one million miles"); [Kenworth MX-13 brochure, ©2021](https://kenworth.com/media/1lnlgbqv/mx13-engine-brochure-2021.pdf) ("PACCAR Engine B10 life applies to linehaul applications") |
| 2020 | Paccar MX-13 and MX-11, linehaul only | B10 design life | 1,000,000 | 16.05 | [Peterbilt MX engine brochure, ©2020](https://www.peterbilt.com/static-assets/documents/resources/mx_engine_brochure.pdf) |
| 2017-01-16 | Paccar (engine not named in the passage; Kenworth's chief engineer) | B10 "is maintained" | 1,000,000 | 16.05 | [Fleet Equipment, "2017 model year engines"](https://www.fleetequipmentmag.com/2017-heavy-duty-truck-diesel-engines/) |
| 2016-06-17 | Volvo D13 (heavy-duty) | B50 | 1,200,000 | 19.26 | [Transport Topics, "Gauging an engine's life expectancy starts with B-life rating"](https://ttnews.com/articles/gauging-engines-life-expectancy-starts-b-life-rating) |
| 2016-06-17 | Volvo D11 (heavy-duty) | B50 | 1,200,000 | 19.26 | same article |
| 2011-07-11 | Paccar MX (12.9 L) | B10 | 1,000,000 | 16.05 | Trucking Info, ["All you need to know about B numbers"](https://www.truckinginfo.com/151205/all-you-need-to-know-about-b-numbers) |
| 2011-07-11 | Detroit DD13 | B50 | 1,000,000 | 16.05 | same article |
| 2011-07-11 | Detroit DD15 and DD16 | B50 | 1,200,000 | 19.26 | same article |
| 2011-04-08 | Paccar MX13 | B10 | 1,000,000 | 16.05 | [Trucking Info, "Got a million mile engine?"](https://www.truckinginfo.com/blogposts/got-a-million-mile-engine) |
| 2011-04-08 | Detroit (engine not named) | B50 | 1,200,000 | 19.26 | same article |
| 2011-04-08 | Navistar MaxxForce 13 | "projected life", not labelled B10 or B50 | 1,400,000 | 22.46 | same article |

Notes on the rows:

- The 2016 Transport Topics article quotes a Cummins spokesperson in general terms ("a B-10 life of 1 million") with no engine and no rating, so no Cummins row is recorded and Cummins is not counted as a source below.
- The figures do not split cleanly into "B10 about 1.0 million, B50 about 1.2 million". Detroit's DD13 B50 is 1.0 million (2011 and 2020), the same number as Paccar's B10, and International's A26 and S13 B10 is 1.2 million (2017, 2024), the same number as Volvo's and Detroit's B50.
- The Navistar MaxxForce 13 figure of 1.4 million (2011) is a projection with no percentile; it is not read as a P-anything and is not used.
- The Isuzu row is a medium-duty engine; it is a different class from the heavy-duty tractor engines and is shown only so the pack does not mix the two. The only annual-miles figure we have for a medium-duty truck is FHWA's average for all single-unit trucks with six or more tires, 12,317 miles a year in 2021, which gives 30 years (375,000) and 25 years (310,000, the old figure). That is the average over every such truck (many are low-use) and says little about a Class 6 truck in a small fleet, so treat the conversion as indicative; the owner converts with their own miles. Both figures are recorded here for completeness.
- Pages that were read and print no B-life: Paccar's 2024 [EPA MX-13 sheet](https://www.peterbilt.com/static-assets/documents/resources/EPA-MX-13-Spec-Sheet_2024_English.pdf) ("multimillion-mile endurance testing"; the CARB MX-13 and MX-11 sheets of 2024 are reported the same by a reviewer and were not opened by us), the 2022 [DD15 Gen 5 article](https://saemobilus.sae.org/articles/detroit-dd15-gen-5-showcases-durability-new-diesel-tech-22tofhp02_07) (only a billion field miles), the [Cummins X15 article of 2026-05-18](https://www.cummins.com/en-eu/news/2026/05/18/broader-view-efficiency-drives-cummins-x15), and dieselhub's examples (7.3 L Power Stroke B10 200,000 miles and 5.9 L Cummins B50 350,000 miles, both undated and light-duty or older engines, so not used). The Cummins X15 and Detroit DD15 Gen 5 product pages were found by search but not read; if either prints a B-life it would be the first heavy-duty Cummins B-life we have.

## Annual-miles assumption (for converting to time)

years = miles / miles per year (the rule decided in #30).

- **Assumption used in this note: 62,321 miles per year per heavy-duty tractor.** Source: FHWA, Highway Statistics 2021, Table VM-1, combination trucks: 195,389 million vehicle-miles over 3,135,181 registered vehicles, 62,321 miles per vehicle ([FHWA VM-1, 2021](https://www.fhwa.dot.gov/policyinformation/statistics/2021/vm1.cfm), read through the fetch tool from a stored copy; the division checks: 195,389 / 3,135.181 = 62.32 thousand). The US Department of Energy's [Fact of the Week #1294](https://www.energy.gov/cmei/vehicles/articles/fotw-1294-june-12-2023-2021-combination-trucks-were-driven-more-62000-miles) quotes the same table as 62,229, a 0.15% difference we did not resolve; neither changes a lifetime by more than a month.
- This is an average over every combination truck, including long-haul fleets that run more and trucks that run little. A small fleet's own miles will differ, and the lifetime scales with it. For the 1.0 million figure: 10.0 years at 100,000 miles a year, 16.05 at 62,321, 20.0 at 50,000. For the 1.2 million figure: 12.0, 19.26 and 24.0 years.
- The assumption goes in the `estimate` note of each converted lifetime (with the source miles and the FHWA source of the annual-miles figure), so the caller sees it. The engine has no miles input (#30): a user who knows their own miles per year converts outside the engine and enters the lifetime in years, replacing the preset's lifetime.
- The engine lives are the engine's, not the truck's: a tractor may be sold before its engine reaches them (#35 covers tractor retirement).

## What the pack can do with these

This note does not decide; #34 does. The options, against the rules in architecture.md:

1. **Two figures from one engine (form (c)).** Not available for a heavy-duty tractor engine. The Cummins 6.7 L (B10 250,000, B50 350,000 miles, CARB 2018, third-party sources) has both and would still be an estimate once converted from miles, but it is a Class 4 and 5 engine, so it would serve a medium-duty truck preset, not a tractor.
2. **A heavy-duty class pair as an estimate.** Take a B10 of 1.0 million (Paccar, 2011 to 2021; International's B10 is 1.2 million) as P10 and a B50 of 1.2 million (Detroit DD15, 2011 to 2017; Volvo D13, 2016 and an undated page) as P50. Fitting a Weibull to just those two (derived: shape = ln(L2/L1) / ln(t2/t1) with L = -ln(1-p), giving shape 10.3) gives P10 16.05 years, P50 19.26 and P90 about 21.6. That curve is very tight, and the data does not support that shape: it comes from which makers were picked. With the two conflicting figures above (Detroit DD13 B50 of 1.0 million, International A26 and S13 B10 of 1.2 million) the B10 and B50 ranges are the same, 1.0 to 1.2 million. The pair mixes makers, engine sizes and years. Form (c) does not cover a pair from different makers, so #34 would need a table row for it in the same PR; it is an estimate, and its `estimate` note must say all of this. architecture.md's warning about a very tight curve is written for opinion-chart ranges; here the two ends are stated percentiles, but they come from different makers.
3. **One anchor and a borrowed shape.** Use a single figure (Paccar's B10 of 1.0 million, repeated 2011 to 2021, or International's 1.2 million, 2017 and 2024; Paccar's is not on its 2024 sheets) with a shape borrowed from a sourced Weibull of a similar mechanical item. This fits none of the forms in "Published figures become lifetimes" (form (d) is for an average), so #34 would need a table row for it, in the same PR. It is an estimate.
4. **Ship no engine preset.** The note cites the newest statement of each maker, says the 2011 figures were not overturned, and says Paccar's 2021 figure is no longer on its 2024 sheets. No engine preset ships under this option, and the note keeps the citations for the caller; `Preset.lifetime` stays required.

The converted heavy-duty figures for #34, at 62,321 miles a year (the DD13 B50 conflicts with the 1.2 million B50):

| Figure | Miles | Years |
|---|---|---|
| Paccar B10, linehaul (2011 to 2021) | 1,000,000 | 16.05 |
| International B10 (2017, 2024) | 1,200,000 | 19.26 |
| Detroit DD15 B50 (2011 to 2017) and Volvo B50 (2016, and an undated page) | 1,200,000 | 19.26 |
| Detroit DD13 B50 (2011, 2020) | 1,000,000 | 16.05 |

Medium-duty figures (CARB 2018 Table II-4), converted only as an indication at FHWA's 12,317 miles a year for all single-unit trucks with six or more tires (2021; the caveat about the Isuzu row applies, and the owner converts with their own miles). Diesel Hub's page prints the Cummins numbers without saying which trucks they apply to.

| Figure | Miles | Years at 12,317 |
|---|---|---|
| Cummins 6.7 L, Class 4 and 5: B10 | 250,000 | 20.30 |
| Cummins 6.7 L, Class 4 and 5: B50 | 350,000 | 28.42 |
| Ford 6.7 L, Class 6 and 7: B10 | 500,000 | 40.59 |
| International 9.3 L, Class 4 to 6: B50 | 550,000 | 44.65 |
| Detroit 5.1 L, Class 5 and 6: B10 | 400,000 | 32.48 |

The medium-duty miles per year is a poor fit for these classes, so these years are context only. A lifetime built from the Cummins pair would still be an estimate: the conversion from miles makes it one, even though two figures fix a Weibull.

## What could not be found

- A B-life published after 2024-12 for any heavy-duty engine, or any Cummins heavy-duty B-life (the only Cummins figure is the medium-duty 6.7 L pair).
- Any B10 and B50 for the same heavy-duty (Class 8) engine. The only same-engine pair is the Cummins 6.7 L (Class 4 and 5, B10 250,000 and B50 350,000 miles).
- Fleet-measured engine lives (for example from ATRI, a fleet's own records, or a warranty database). If Umar can reach a fleet's overhaul records, that would be the first data that is not a maker claim.
- How each maker measures its B-life. Paccar and International call theirs a "design life"; the Isuzu article says the rating "has been increased", so a B-life moves with an engineering change, which suggests a design target, not a fleet measurement.
- Which engine the Paccar passage of 2017 means; it names none (the MX series is the likely one).
- Transmission, aftertreatment and trailer lives (not in this ticket).
