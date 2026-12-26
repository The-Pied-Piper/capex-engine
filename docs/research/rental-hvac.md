# Research: HVAC lifetimes and installed costs (rental and homeowner pack)

Ticket: #37. Feeds #38 (the rental pack presets) and the decision in #53 (how published lifetime figures become P10/P50/P90).
Retrieved: 2026-12-15, unless a row says otherwise.

This note records what the sources publish, with what each figure *means*. It does not decide how a figure becomes a P10, P50 or P90. Where this note turns a published range into percentiles, it says so and calls it an assumption.

## How to read this note

- **Sourced** means a number printed in the source. **Derived** means we computed it from sourced numbers (the formula is shown). **Estimate** means a judgment with no source behind it. Sections keep these apart.
- **How the sources were read (important).** The sites hosting the DOE and EIA documents (eia.gov, energy.gov, federalregister.gov, govinfo.gov) could not be downloaded directly from the research environment. Every figure below was read through a web-fetch tool that returns a text summary of the page, sometimes from a stored copy dated 2026-12-06 to 2026-12-14. Table columns in the EIA PDF came out jumbled, so the column each cost belongs to was inferred from the header order. **Before a preset is built from a number marked "verify", open the PDF page named and check it.** The Lutz 2011 Weibull parameters were read the same way, but their mean and median match what the parameters imply (see the check below), which is good evidence they were read correctly.
- Nothing here is a lifetime *distribution* published by DOE for these three products. See "What could not be found".

## Summary table

One row per product. All costs are 2022 dollars for the unit shown.

| Product | Unit costed | Installed cost, 2022 $ | DOE average life | EIA average life or range | Published Weibull |
|---|---|---|---|---|---|
| Central air conditioner | 3-ton (36 kBtu/h) split system | 5,250 (North, 2022 current-standard) / 5,310 (South); 5,320 / 5,390 for a typical newer, more efficient unit | 21 years | range 11 to 25 | LBNL (Lutz 2011): shape 2.094, scale 21.49, delay 0 |
| Air-source heat pump | 3-ton (36 kBtu/h) split, blower-coil | 6,730 (2022 current-standard); 6,880 typical | 15 years | 15.3 (one value, no range) | EIA: scale 15.88, shape 2, delay 1. LBNL: shape 1.525, scale 18.62, delay 0 |
| Gas furnace | 80 kBtu/h input | 3,690 (2022 current-standard, 80% AFUE); 4,130 typical (90% AFUE) | 21.4 years | 22.5 (North), 21.5 (rest of country); ranges 17 to 26 and 16 to 25 | LBNL: shape 2.218, scale 26.68, delay 0. DOE's own: not found |

## Central air conditioner

**Lifetime.**
- DOE average: **21 years** for central air conditioners. Sourced; DOE direct final rule, 2017. [Federal Register 2017-01-06, 2016-29992](https://www.federalregister.gov/documents/2017/01/06/2016-29992/energy-conservation-program-energy-conservation-standards-for-residential-central-air-conditioners), summary section I.A (also on [govinfo](https://www.govinfo.gov/content/pkg/FR-2017-01-06/html/2016-29992.htm)). Kind of figure: average (mean). DOE says details are in its section IV.G, which could not be opened (see gaps).
- EIA range: **11 to 25 years** on the 3-ton split system tables, same values on both the North and South tables, and for every year column. Source: [EIA, Updated buildings sector appliance and equipment costs and efficiencies, Mar 2023](https://www.eia.gov/analysis/studies/buildings/equipcosts/pdf/full.pdf), pp. 27 and 28. EIA's note says ranges "represent the span of typical values". It does not say whether the ends are minimum and maximum, a percentile pair, or something else. EIA gives no average on these two pages.
- Published Weibull: LBNL fit to RECS and American Housing Survey age data, 29 observations. Median 18.04 years, shape 2.094, delay 0, scale 21.49, mean 19.03. Source: Lutz, Hopkins, Letschert, Franco and Sturges, [Using National Survey Data to Estimate Lifetimes of Residential Appliances](https://www.osti.gov/servlets/purl/1182737), LBNL, Oct 2011, Table 2. Kind of figure: fitted Weibull parameters, with the fit's mean and median. This is a Berkeley Lab research fit, not DOE's regulatory distribution; the 2011 data run to 2007. The 21-year DOE average is higher than this paper's 19.03 mean.

**Installed cost** (EIA pp. 27 and 28, 2022 dollars, 3-ton split system, coil-only, SEER 13.0 to 14.0 at the current standard). **Checked against the PDF on 2026-12-26** (printed p. 27 North and p. 28 South; columns 2015 and 2020 installed base, 2022 current standard, 2022 typical): installed 4,000, 4,300, 5,250, 5,320 (North) and 4,000, 4,390, 5,310, 5,390 (South); life 11 and 25 in every column.
- 2022 current-standard unit: **$5,250** (North), **$5,310** (South).
- 2022 typical unit (SEER 14.1 North, 14.6 South): $5,320 (North), $5,390 (South).
- High-efficiency (SEER 17): $5,980.
- Equipment alone (retail): about $2,580 to $2,700 for the standard and typical units. EIA gives no separate installation line; installed cost is the total.
- Maintenance: $20 a year, with a second line of $150 whose meaning the page does not label (verify).

## Air-source heat pump

**Lifetime.**
- DOE average: **15 years**. Sourced, same Federal Register notice as above, summary section I.A. Kind: average.
- EIA average: **15.3 years**, one value on p. 39, no range. EIA's note says the average "is determined using a Weibull distribution characterized by the following scale, shape and delay parameters: (15.88, 2, 1)". Kind: fitted Weibull parameters, scale 15.88, shape 2, delay (location) 1 year. EIA does not say whose fit this is; it is likely DOE's, but that is a guess.
- Check on that Weibull: a Weibull with delay 1, shape 2 and scale 15.88 has mean 1 + 15.88 × Γ(1.5) = 15.07 years (derived), slightly under the 15.3 EIA prints. The gap is small but unexplained; either the parameters were mis-transcribed by the fetch tool or EIA's average is rounded differently. Verify against p. 39.
- LBNL fit (Lutz 2011, Table 3): fitted to 2001 to 2007 data only, 12 observations, because no single curve fit all years. Median 14.64, shape 1.525, delay 0, scale 18.62, mean 16.77. Weak: 12 observations, and the paper itself says a single survival function did not fit.

**Installed cost** (EIA p. 39, 2022 dollars, 3-ton split, blower-coil). **Checked against the PDF on 2026-12-26** (printed p. 39; columns 2015 and 2020 installed base, 2022 current standard, 2022 typical): installed 5,790, 6,880, 6,730, 6,880; average life 15.3; the footnote says (scale, shape, delay) = (15.88, 2, 1).
- 2022 current-standard unit (SEER 14.0, HSPF 8.2): **$6,730**.
- 2022 typical unit: $6,880. ENERGY STAR level: $6,810. High-efficiency cold-climate unit: $8,620.
- Also on other pages (read at lower confidence, not checked in detail): ductless mini-split about $2,030 (p. 43), ground-source about $14,900 (p. 45).

## Gas furnace

**Lifetime.**
- DOE average: **21.4 years** for non-weatherized and mobile-home gas furnaces. Sourced; DOE notice of proposed rulemaking, 2022. [Federal Register 2022-07-07, 2022-13108](https://www.federalregister.gov/documents/2022/07/07/2022-13108/energy-conservation-program-energy-conservation-standards-for-consumer-furnaces), summary; same text in [DOE's PDF](https://www.energy.gov/sites/default/files/2022-06/res-furnaces-ecs-nopr.pdf). Kind: average. DOE says details are in its section IV.F, which could not be opened.
- EIA average: **22.5 years** (North, p. 10) and **21.5 years** (rest of country, p. 11). EIA's footnote: the average "is calculated for gas-fired furnaces", and "Lifetime range was calculated using the Weibull Distribution in the Residential Furnaces EERE 2022 NOPR". So EIA's furnace ranges come from DOE's Weibull, but neither EIA nor the pages we could read print the parameters.
- EIA range: **17 to 26 years** (North) and **16 to 25 years** (rest of country). EIA says only that the range is "the span of typical values". Because the footnote says the range came from the Weibull, the ends are some quantile pair of that Weibull, but which pair is not stated. Do not treat them as P10 and P90 without saying it is an assumption.
- Published Weibull: LBNL (Lutz 2011, Table 4), gas furnaces, 29 observations. Median 22.61, shape 2.218, delay 0, scale 26.68, mean 23.63. Fit mean is about two years above DOE's 21.4.

**Installed cost** (EIA pp. 10 and 11, 2022 dollars, 80 kBtu/h input). **Checked against the PDF on 2026-12-26** (printed p. 10 North and p. 11 rest of country; columns 2015 and 2020 installed base, 2022 current standard, 2022 typical, then ENERGY STAR and high): installed 2,880, 2,880, 3,690, 4,130, 4,150, 4,320 (North) and 2,380, 2,380, 3,690, 4,130, 4,130, 4,320 (rest of country); life 17 to 26 (North) and 16 to 25.
- 2022 current-standard unit (80% AFUE): **$3,690** (both regions). This is the figure quoted in the ticket.
- 2022 typical unit (90% AFUE): $4,130. ENERGY STAR (95% AFUE, North): $4,150. 99% AFUE: $4,320.
- Retail equipment alone: $1,080 for the current-standard unit.
- The older installed base was costed lower ($2,880 North, $2,380 elsewhere in the 2015 and 2020 columns). That reflects older, less efficient equipment, not inflation.
- Maintenance: $120 to $130 a year (2022 dollars).

## Other heating and cooling equipment EIA lists

The ticket allows these only if the same tables list them. EIA does. These values were read at lower confidence (a single pass, no column checking) and are given as pointers for #38, not as preset inputs. Verify before use.

| Equipment | EIA page | Life, years | Installed cost, 2022 $ |
|---|---|---|---|
| Gas-fired boiler | 17 | about 20 to 30 | not read |
| Oil-fired boiler | 20 | about 18 to 28 | about 5,500 |
| Electric resistance furnace | 23 | 15 to 30 | about 1,480 |
| Room air conditioner | 31 | 6 to 13 | about 490 |
| Ductless mini-split heat pump | 43 | about 15.3 | about 2,030 |
| Ground-source heat pump | 45 | 8 to 21 | about 14,900 |

The LBNL paper also fits gas boilers (Table 5): median 17.54, shape 1.000, delay 0, scale 25.31, mean 25.31. A shape of 1.000 is a constant failure rate, so the fit says nothing about wear-out. Treat it as weak.

## What the figures mean (for the decision in #53)

- **DOE's high end is not a P90.** The National Academies review of DOE's method describes DOE's fit for the dishwasher: average 15.4 years, minimum 5, maximum 50, with the maximum taken as the 99th percentile. The review says DOE's appendix estimates the Weibull shape and scale from a minimum, a median and a maximum, rather than from all the data. Source: [National Academies, chapter 7](https://www.nationalacademies.org/read/25992/chapter/7). This passage is about dishwashers. We did not confirm that the HVAC distributions were built the same way.
- **EIA's ranges are of unknown kind.** "Span of typical values" is all it says.
- **Weibull parameters are the most direct input**, because the engine can read any percentile from them. Three parameters mean a shifted Weibull: lifetime = delay + Weibull(shape, scale).

## Derived figures (computed here, not published)

These come from the sourced Weibull parameters using quantile = delay + scale × (−ln(1−p))^(1/shape). They show what the published fits imply; they are not published percentiles.

| Fit | Source of parameters | P10 | P50 | P90 | Mean check |
|---|---|---|---|---|---|
| Central AC | Lutz 2011 Table 2 | 7.3 | 18.0 | 32.0 | 19.03 (matches published 19.03) |
| Heat pump | Lutz 2011 Table 3 | 4.3 | 14.6 | 32.2 | 16.78 (published 16.77) |
| Heat pump | EIA p. 39 | 6.2 | 14.2 | 25.1 | 15.07 (published 15.3, see above) |
| Gas furnace | Lutz 2011 Table 4 | 9.7 | 22.6 | 38.9 | 23.63 (matches published 23.63) |

Years. The P50 values also match the medians the paper prints (18.04, 14.64, 22.61), which confirms the formula and the parameters. The very long upper tails (32 to 39 years) are what a two-parameter Weibull gives; they are not evidence that units last that long.

## Opinion source (pessimistic end only)

[InterNACHI standard estimated life expectancy chart](https://nachi.org/life-expectancy), retrieved 2026-12-15. Central air conditioner 7 to 15 years, heat pump 10 to 15, furnace 15 to 25 (the chart does not separate gas from other types). It says the figures come from "research and testing" under regular maintenance, but names no data. It is a trade-association guideline, not a study. It disagrees with DOE and EIA on air conditioners (15 at most, against DOE's 21), so use it only as a pessimistic scenario, if at all.

## Assumptions and estimates

No estimates were made to fill gaps. Anything below is an assumption a later ticket would have to make explicitly:

1. **Reading a range's two ends as P10 and P90.** For EIA's ranges (11 to 25, 17 to 26, 16 to 25) the sources do not say what the ends are. Treating them as P10 and P90 is an assumption (see #53).
2. **Which of several costs is "the" cost.** EIA gives costs for current-standard, typical, ENERGY STAR and high-efficiency units. A preset has to pick one. A unit bought today is closer to the "typical" column (2022 current-standard units are the cheapest legal units, not the average purchase). This note lists both.
3. **Dollar year.** All costs are 2022 dollars. They have not been moved to a later year, and a preset must not do it: the preset sets `cost_as_of` to the cost's own date and the engine inflates from there (architecture.md).

## What could not be found (gaps)

1. **DOE's own lifetime distribution for these three products** (published shape and scale, or minimum, median and maximum from the technical support document appendix). It is the main thing this ticket was meant to find. The DOE technical support documents are not on any host the research environment could reach, and the sections of the Federal Register notices that discuss lifetime (IV.G for air conditioners and heat pumps, IV.F for furnaces) fall past the part of the page the fetch tool returned. What was used instead: the LBNL Weibull fits (Lutz 2011, a research paper by DOE's national laboratory with similar methods), EIA's footnote parameters for the heat pump, and DOE's averages. **Follow-up for someone with browser access:** open the 2016 central air conditioner and heat pump technical support document, chapter 8 and its lifetime appendix, and the 2022 consumer furnaces technical support document, chapter 8 and appendix, and copy the parameters here.
2. **EIA's central air conditioner average life.** EIA prints only the 11 to 25 range for air conditioners; no average and no Weibull footnote were found.
3. **EIA furnace Weibull parameters.** The footnote names the DOE source but gives no parameters.
4. **RECS 2020 microdata** ([EIA RECS 2020](https://www.eia.gov/consumption/residential/data/2020/index.php?view=microdata)). Not downloaded (host blocked). Equipment age is there, so a fit from raw data is possible later, but it needs the data and survival-fit work that is out of scope for this note.
5. **Check of the EIA table columns.** See "How the sources were read". The costs and some ranges here need one look at the PDF before they go into a preset.
6. **Costs for replacing a single component** (compressor, heat exchanger, blower motor). Not in these sources. An older LBNL report on residential central air conditioners and heat pumps (LBNL-49355) assumes a compressor replacement in year 14, but that is an old modelling assumption, not a measured cost. This matters for the overhaul-versus-replacement decision (#31).
7. **Geography and rental use.** All sources are United States averages. None separates rentals from owner-occupied homes.
8. **Age of the data.** Lutz 2011 uses data to 2007 and covers years of equipment that is now old.

## Sources

1. DOE, Energy Conservation Standards for Residential Central Air Conditioners and Heat Pumps, direct final rule, 2017-01-06: https://www.federalregister.gov/documents/2017/01/06/2016-29992/energy-conservation-program-energy-conservation-standards-for-residential-central-air-conditioners
2. DOE, Energy Conservation Standards for Consumer Furnaces, proposed rule, 2022-07-07: https://www.federalregister.gov/documents/2022/07/07/2022-13108/energy-conservation-program-energy-conservation-standards-for-consumer-furnaces (PDF: https://www.energy.gov/sites/default/files/2022-06/res-furnaces-ecs-nopr.pdf)
3. EIA, Updated buildings sector appliance and equipment costs and efficiencies, Mar 2023: https://www.eia.gov/analysis/studies/buildings/equipcosts/pdf/full.pdf
4. Lutz et al., Using National Survey Data to Estimate Lifetimes of Residential Appliances, LBNL, Oct 2011: https://www.osti.gov/servlets/purl/1182737
5. National Academies, review of DOE's lifetime method, chapter 7: https://www.nationalacademies.org/read/25992/chapter/7
6. InterNACHI life expectancy chart (opinion): https://nachi.org/life-expectancy
