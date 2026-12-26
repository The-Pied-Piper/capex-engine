# Research: engine B10/B50 lives (trucking pack)

Ticket: #32. Feeds #34 (trucking pack presets) and follows #30 (lifetimes are time only) and #53 (how published figures become lifetimes).
Retrieved: 2026-12-26, unless a row says otherwise.

## Answer in short

- Newer manufacturer figures exist, but they are not new measurements. Between 2011 and 2017 the makers repeated the same claims: about 1.0 million miles B10 (Paccar, Cummins) and 1.2 million miles B50 (Detroit, Volvo) for heavy-duty tractor engines. Nothing from 2018 to 2026 was found: the 2022 DD15 Gen 5 and 2026 Cummins X15 pages we could read print no B-life.
- No source gives both a P10 and a P50 for the same engine. Each maker states one of the two. So no engine has a pair that fixes a Weibull (form (c) in architecture.md, "Published figures become lifetimes"), and a P10 and a P50 from different makers is at best an estimate (see "What the pack can do with these").
- No fleet data (measured B-lives from real trucks) was found. Every figure is a manufacturer claim.
- The 2011 figures are therefore not replaced by better data, but they are confirmed by 2016 and 2017 statements from the same makers. The preset keeps the newest statement of each figure and says so.

## How to read this note

- **Sourced** is a number printed in the source. **Derived** is computed here from sourced numbers (the formula is shown). **Assumption** is our choice and is labelled.
- Most pages were read through a web-fetch tool that returns a text summary of the page (some from a stored copy, with the date it was stored). The quotes below are what that tool returned. **Before a preset is built from a figure, open the page and check it.** The 2016 and 2017 pages are the ones a preset would rest on.
- Definition (dieselhub.com, no date): B10 life is the miles of operation before 10% of engines need a major repair, overhaul or replacement; B50 is the same for 50%. "Major" means work that needs the cylinder heads off or the oil pan down. So these are overhaul-or-replacement lives, which matches the engine event the pack models (see #31 for overhaul versus replacement cost).

## Published figures, newest first

All in miles. "Class" is the engine class as the source states it. The conversion uses the annual-miles assumption in the next section.

| Date of source | Engine and class | Figure | Miles | Years at the assumption | Source |
|---|---|---|---|---|---|
| 2017-06-19 | International A26 (13 L, heavy-duty, Navistar) | B10 design life | 1,200,000 | 19.26 | [Trucking Info, "The latest fuel-sipping engines"](https://www.truckinginfo.com/157492/the-latest-fuel-sipping-engines) |
| 2017-03-13 | Isuzu 4HK1-TC (5.2 L, medium-duty, Class 6 FTR) | B10, raised from 310,000 | 375,000 | not converted (see below) | [Trucking Info, "Isuzu's diesel engine durability upped to 375,000 miles"](https://www.truckinginfo.com/news/isuzus-diesel-engine-durability-upped-to-375-000-miles) |
| 2017-01-16 | Paccar (engine not named in the passage; Kenworth's chief engineer) | B10 "is maintained" | 1,000,000 | 16.05 | [Fleet Equipment, "2017 model year engines"](https://www.fleetequipmentmag.com/2017-heavy-duty-truck-diesel-engines/) |
| 2016-06-17 | Volvo D13 (heavy-duty) | B50 | 1,200,000 | 19.26 | [Transport Topics, "Gauging an engine's life expectancy starts with B-life rating"](https://ttnews.com/articles/gauging-engines-life-expectancy-starts-b-life-rating) |
| 2016-06-17 | Volvo D11 (heavy-duty) | B50 | 1,200,000 | 19.26 | same article |
| 2016-06-17 | Cummins (engine not named) | B10 | 1,000,000 | 16.05 | same article |
| 2011-07-11 | Paccar MX (12.9 L) | B10 | 1,000,000 | 16.05 | Trucking Info, ["All you need to know about B numbers"](https://www.truckinginfo.com/151205/all-you-need-to-know-about-b-numbers) |
| 2011-07-11 | Detroit DD13 | B50 | 1,000,000 | 16.05 | same article |
| 2011-07-11 | Detroit DD15 and DD16 | B50 | 1,200,000 | 19.26 | same article |
| 2011-04-08 | Paccar MX13 | B10 | 1,000,000 | 16.05 | [Trucking Info, "Got a million mile engine?"](https://www.truckinginfo.com/blogposts/got-a-million-mile-engine) |
| 2011-04-08 | Detroit (engine not named) | B50 | 1,200,000 | 19.26 | same article |
| 2011-04-08 | Navistar MaxxForce 13 | "projected life", not labelled B10 or B50 | 1,400,000 | 22.46 | same article |

Notes on the rows:

- The three 2016 and 2017 heavy-duty statements agree with 2011: Paccar and Cummins quote a B10 of 1.0 million, Volvo and Detroit a B50 of 1.2 million. The Navistar 1.4 million is a projection with no percentile; it is not read as a P-anything and is not used. Navistar's later A26 (2017) states a B10 of 1.2 million, which is higher than Paccar's and Cummins's B10 and is a design figure.
- The Isuzu row is a medium-duty engine; it is a different class from the heavy-duty tractor engines and is shown only so the pack does not mix the two. It was not converted, because the only annual-miles figure we have for a medium-duty truck is FHWA's average for all single-unit trucks with six or more tires, 12,317 miles a year in 2021, which gives 30 years (375,000) and 25 years (310,000, the old figure). That is the average over every such truck (many are low-use) and says little about a Class 6 truck in a small fleet, so the pack should ask for the owner's miles. Both figures are recorded here for completeness.
- Pages that were read and print no B-life: the 2022 [DD15 Gen 5 article](https://saemobilus.sae.org/articles/detroit-dd15-gen-5-showcases-durability-new-diesel-tech-22tofhp02_07) (only a billion field miles), the [Cummins X15 article of 2026-05-18](https://www.cummins.com/en-eu/news/2026/05/18/broader-view-efficiency-drives-cummins-x15), and dieselhub's examples (7.3 L Power Stroke B10 200,000 miles and 5.9 L Cummins B50 350,000 miles, both undated and light-duty or older engines, so not used). The Cummins X15 and Detroit DD15 Gen 5 product pages were found by search but not read; if either prints a B-life it would be the first one newer than 2017.

## Annual-miles assumption (for converting to time)

years = miles / miles per year (the rule recorded by #30).

- **Assumption used in this note: 62,321 miles per year per heavy-duty tractor.** Source: FHWA, Highway Statistics 2021, Table VM-1, combination trucks: 195,389 million vehicle-miles over 3,135,181 registered vehicles, 62,321 miles per vehicle ([FHWA VM-1, 2021](https://www.fhwa.dot.gov/policyinformation/statistics/2021/vm1.cfm), read through the fetch tool from a stored copy; the division checks: 195,389 / 3,135.181 = 62.32 thousand). The US Department of Energy's [Fact of the Week #1294](https://www.energy.gov/cmei/vehicles/articles/fotw-1294-june-12-2023-2021-combination-trucks-were-driven-more-62000-miles) quotes the same table as 62,229, a 0.15% difference we did not resolve; neither changes a lifetime by more than a month.
- This is an average over every combination truck, including long-haul fleets that run more and trucks that run little. A small fleet's own miles will differ, and the lifetime scales with it. For the 1.0 million figure: 10.0 years at 100,000 miles a year, 16.05 at 62,321, 20.0 at 50,000. For the 1.2 million figure: 12.0, 19.26 and 24.0 years.
- The assumption is recorded next to each preset lifetime, so the caller sees it and can replace it with their own.
- The engine lives are the engine's, not the truck's: a tractor may be sold before its engine reaches them (#35 covers tractor retirement).

## What the pack can do with these

This note does not decide; #34 does. The options, against the rules in architecture.md:

1. **Two figures from one engine (form (c)).** Not available: no engine has both a B10 and a B50.
2. **A heavy-duty class pair as an estimate.** B10 of 1.0 million (Paccar, Cummins, repeated 2011 to 2017) and B50 of 1.2 million (Detroit, Volvo, repeated 2011 to 2016) read as P10 and P50 of one "heavy-duty tractor engine". Fitting a Weibull to just those two (derived: shape = ln(L2/L1) / ln(t2/t1) with L = -ln(1-p), giving shape 10.3) makes a very tight curve: P10 16.05 years and P50 19.26 years, with P90 about 21.6 years. architecture.md says such a tight curve is a sign the range is not a spread. It mixes makers and a definition (B10 and B50 are both overhaul-or-replacement, so they do share a meaning), so it must carry an `estimate` note. A wider shape set by the caller or borrowed from a sourced Weibull of a similar mechanical item is the alternative; it is a judgment, and #34 should name it.
3. **Keep the 2011 figure as the single anchor.** Nothing newer overturns it, so the preset should say "no newer data found; 2016 and 2017 statements repeat the 2011 figures" and cite the newest statement.
4. **Let the caller override.** The 62,321 figure and the converted years are defaults; an owner with their own miles or overhaul history replaces them.

Heavy-duty class lives, converted at 62,321 miles a year, for #34:

| Figure | Miles | Years |
|---|---|---|
| Heavy-duty B10 (Paccar, Cummins) | 1,000,000 | 16.05 |
| Heavy-duty B50 (Detroit, Volvo) | 1,200,000 | 19.26 |

## What could not be found

- A B-life published after 2017 for any heavy-duty engine.
- Any B10 and B50 for the same engine.
- Fleet-measured engine lives (for example from ATRI, a fleet's own records, or a warranty database). If Umar can reach a fleet's overhaul records, that would be the first data that is not a maker claim.
- How each maker measures its B-life (test cell, field data, or a design target). The Isuzu article says the rating "has been increased", so a B-life moves with an engineering change, which suggests a design figure.
- Whether the Paccar passage of 2017 means the MX-13 or MX-11; the passage names no engine.
- Transmission, aftertreatment and trailer lives (not in this ticket).
