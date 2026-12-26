# Research: roof lifetimes and replacement cost (rental and homeowner pack)

Ticket: #51. Feeds #38 (the rental pack presets). Sister notes: [rental-hvac.md](rental-hvac.md), [rental-appliances.md](rental-appliances.md). The rules for turning a published figure into a lifetime are in [architecture.md: Published figures become lifetimes](../architecture.md#published-figures-become-lifetimes).

Retrieved: 2026-12-26, through a fetch tool that returns a text summary of a stored copy of each page (stored-copy dates are in the Sources list; "unknown" means the tool did not report one). The research environment cannot open verisk.com, researchgate.net, nachi.org or data.cityofchicago.org directly, so **no figure here was read from the original PDF by us**. Each figure below is "as reported by the fetch tool"; check it against the document before a preset ships (the Verisk page numbers are the tool's).

## How to read this note

- **Sourced** is a number printed in the source, with its kind (average, median, quartile). **Derived** is computed here from sourced numbers (formula given). **Estimate** is a judgment; the only ones here are marked.
- This note does not decide how a figure becomes P10, P50 or P90. Where it reads a published range as percentiles it says so and calls it an assumption.

## Summary

| Item | Figure | Kind | Applies to | Source |
| --- | --- | --- | --- | --- |
| Roof life, hail-prone states | 15 years | average; "lifespan" is not defined in the report and names no roof material (the same page discusses asphalt shingles) | US hail-prone states | Verisk 2025, p. 13 |
| Roof life, Nevada, Arizona, Utah | 22 years | average, same caveats | NV, AZ, UT | Verisk 2025, p. 13 |
| Share of US asphalt-shingle homes with under 4 years of life left | 29% | share (not a lifetime) | US | Verisk 2025, p. 13 |
| Roof replacement cost | $17,631 | average of insurance claim estimates (Xactimate), not a price paid; roof type and size not stated | US carriers in Verisk's data, 2025 | Verisk 2025, p. 3 |
| Roof cost, AHS (owners) | median $10,000 (2021 to 2023); JCHS average $8,207 (appears to be 2019) | median; average | US owners, "added or replaced" | Census 2023 infographic; JCHS 2021 p. 12 |
| Roof replacement cost, 2021 to 2024 | $15,867 | four-year average of claim estimates | same | Verisk 2025, p. 12 |
| Swiss roof life (flat and sloping together) | P25 37, median 55, P75 80 years | Kaplan-Meier quartiles, with censoring | Switzerland, owner-occupied, all roof types | Volland et al. 2020, Table 2 |
| Swiss roof life, literature | sloping roof 40, flat roof 25 to 30 (SIA 2032, CRB, DUREE database); CRB roofs minimum 20, average 35, maximum 100 (no percentile stated for the ends) | norm and literature medians/averages | Switzerland | Lasvaux et al. 2020, Table 1, p. 94; Volland et al., Table 1, p. 23 (CRB row) |
| Roof, InterNACHI | architectural asphalt 30, 3-tab 20 (other types below) | opinion guideline | US, general | InterNACHI |

## Verisk, State of America's Roofs (2025)

- **Lifespan.** "Hail-prone states: Average 15-year roof lifespan" and "Western states (Nevada, Arizona, Utah): Average 22-year lifespan" (p. 13). Kind: average. **The report does not define "lifespan" or "remaining useful life"** (the tool found no definition). Its methodology pages define roof age ("Derived from permit data, aerial imagery, assessor records, real estate transactions, and claims history"), the hail-prone group and the data coverage (carriers using Verisk's statistical services, so not the whole market; percentages reflect roofs in Verisk's property database and "may not represent the full U.S. housing stock"). We cannot say whether a lifespan is time to replacement, time to a claim, or an insurer's useful-life model. A lifespan of 15 years in hail states is far below the Swiss median and below InterNACHI's 20 (3-tab) and 30 (architectural), which fits either a hail effect or a different definition. No percentile or survival curve is printed.
- **Share near end of life.** "Approximately 29% of U.S. homes with asphalt shingles have less than four years of remaining useful roof life" (p. 13). A share, not a lifetime. It is not usable as a quantile without knowing how "remaining useful life" is computed.
- **Cost.** "Average roof replacement costs reached $17,631" (p. 3), in 2025; the table on p. 12 ("Repair vs. Replace Cost Analysis") shows replace at $15,867 (average of 2021 to 2024) and $17,631 (2025). The report says the data are Xactimate **claim estimates, not the value paid on a claim**, from carriers that use Verisk's statistical services, so this is the average estimated cost of replacement claims, not the price a homeowner pays and not every roof. Roof type, size and region are not stated. The ticket's wording ("average replacement value") is not what the report says. **Gaps: the unit, and the report's printed "+33.3%" beside $15,867 and $17,631, which is only +11.1% (17,631 / 15,867 - 1); the report does not explain it, so do not quote 33.3%.**
- **Regions.** "Hail-prone states" are, per the methodology pages (Verisk's Risk Analyzer for Homeowners): AR, CO, IL, IN, IA, KS, LA, MN, MO, MT, NE, NM, ND, OK, SD and WI (Texas is not in the list). The western group is NV, AZ and UT. Only these two groupings. The report does not (in the pages read) give a figure for other regions.

## Swiss Kaplan-Meier study

[Volland, Farsi, Lasvaux and Padey, "Service life of building elements: An empirical investigation", IRENE Working Paper 20-02, University of Neuchatel (December 2019 version)](https://arodes.hes-so.ch/record/6431/files/published%20version.pdf?version=1). Survey of owner-occupied Swiss homes (SHEDS, 2017 and 2018); an observed replacement or major renovation ends an element's life, and homes with the element still in place are right-censored.

| Element | P25 | Median | P75 | Observations (renovations) |
| --- | --- | --- | --- | --- |
| Roofs (flat and sloping together) | 37 [95% CI 32 to 37] | 55 [50 to 57] | 80 [70 to 83] | 2,297 (622) |
| Windows | 26 | 35 | 48 | 2,413 (1,073) |
| Heating systems | 20 | 28 | 40 | 2,291 (1,170) |

(Table 2, p. 24 as the tool reported.)

- **The ticket's "37 to 80" is the quartile pair (P25 and P75), not a P10/P90 span.** Reading it as P10 and P90 would be wrong. The paper prints three quantiles at P25, P50 and P75, so it is not form (b) of #53, which is for printed P10, P50 and P90. The engine's `fitted_from` takes P10, P50 and P90, so the preset ticket cannot use `fitted_from` as it stands; two of the quartiles are two stated percentiles, so they fix a Weibull as form (c) (derived below).
- **Derived: a Weibull through the printed quartiles** (delay 0, `shape = ln(L2/L1)/ln(t2/t1)`, `scale = t1/L1^(1/shape)`, L = -ln(1-p)): P25 with P75 gives shape 2.04, scale 68.2 (P10 22.6, P50 56.9, P90 102.6, mean 60.4); P25 with P50 gives shape 2.22 and scale 64.9; P50 with P75 gives shape 1.85 and scale 67.1. The three pairs agree (shape 1.85 to 2.22), so a Weibull describes the curve well; the P90 of 94 to 105 years is an extrapolation past the printed P75, so it is not a result of the survey.
- **Not for a US asphalt-shingle preset.** Roofs here are Swiss, flat and sloping together (many are tile, slate or metal, which last longer), and the lives are to *replacement or major renovation*, a definition close to what a reserve needs. A separate conference paper on the same survey data (Lasvaux et al., "Analysis of lifetimes of building elements in the literature and in renovation practices and sensitivity analyses on building LCA & LCC", Status-Seminar, September 2020; its Table 1, p. 94) gives from the SIA 2032 norm, CRB and the DUREE database sloping roofs 40 years and flat roofs 25 to 30, and Volland et al.'s own Table 1 (p. 23) gives CRB roofs a minimum of 20, an average of 35 and a maximum of 100 years (the source states no percentile for the two ends, so they are not P-anything), so even the Swiss survey's median (55) is well above the Swiss norms. The paper notes that "facades and roofs remain much longer in use than they should be according to norms" (p. 19, as reported).
- Use: the shape (derived: 1.85 to 2.22 depending on which two quartiles are used, 2.04 from P25 and P75) is a roof wear-out shape; use 2.04 (from P25 and P75) if a preset borrows it, and the method shows survey data can give a survival curve. Nothing more.

## Published AHS roofing costs

Published AHS tables do report roofing separately, so AHS does code roofing jobs; what remains unchecked is the public-use file's JOBTYPE code value.

- **Median $10,000**, owners, projects in 2021 to 2023, from the 2023 AHS Internal Use File (a median, rounded to the nearest $100): [Census, 2023 Home Improvements infographic](https://www.census.gov/content/dam/Census/library/visualizations/2024/demo/2023%20Home%20Improvements%20Infographic.pdf), retrieved 2026-12-26 (stored copy 2026-12-25 21:08 UTC). The fetch tool lost the chart layout, so check by eye that "Roofing" pairs with $10,000; the page gives no count or definition of roofing work.
- **Average $8,207** (3,567 thousand homeowners reporting roofing; total $29,272 million): [Harvard JCHS, Improving America's Housing 2021, p. 12](https://jchs.harvard.edu/sites/default/files/reports/files/harvard_jchs_improving_americas_housing_2021.pdf), "JCHS tabulations of HUD, American Housing Survey", retrieved 2026-12-26 (stored copy 2026-11-11). The table prints no year; it appears to be 2019 (its total matches the 2019 improvement spending in the text), so treat the year as an inference.
- AHS asks whether roofing was "added or replaced", so partial roofs, additions and do-it-yourself jobs may be included. These are costs paid by owners, in dollars of different years, against Verisk's claim estimates ($17,631, 2025), which are about 76% higher than the AHS median.

## Can AHS or city permits give P10, P50 and P90?

### American Housing Survey (AHS) public-use file

- The AHS asks about home improvement since 2011 ([Census FAQ](https://www.census.gov/help/topics/faq.does-the-ahs-collect-data-on-remodeling.html)): owner-occupied households, projects in the past two years. In the **2015 questionnaire items booklet**, roofing is a job type: ROOF ("Have you added or replaced any of the following: roofing?"), ROOFAM (cost of the whole job, "including your costs and any amount covered by insurance"), ROOFCMP (job complete), ROOFYR (year completed, in the survey year or one of the two before). Variables ROOFWK (did the household do the work) and ROOFB (same job as before) also exist.
- **No roof age and no year the roof was last replaced** appear in the items booklet (only the building's year built: YRBUILT, BUILTQ, DECADEQ) or in the 2021 PUF mini codebook (roof type WFRROOF and condition flags only: holes, sagging, missing shingles, leaks). The booklet text was cut off at its end and the mini codebook lists only a part of the variables, so "not asked" is not proven; check the full codebook. **The questionnaire items above are not public-use-file fields.** The 2021 PUF mini codebook lists generic job variables, JOBTYPE ("Type of home improvement job"), JOBCOST, JOBCOMP, JOBCOMPYR, JOBWORKYR, JOBDIY and JOBFUNDS, with no value lists, so we could **not confirm the roofing value of JOBTYPE** in the public-use file (published AHS tables above do separate roofing); JOBCOST for roofing jobs would be the cost field.
- What that gives: an **annual rate of re-roofing against home age** (replacements in the last two years among homes of a given year built), not a survival curve. Because the roof's age at replacement is unknown (it is not necessarily the home's age: a roof may have been replaced before), the data cannot give an age at replacement for each event. A survival curve would need the age of the roof at replacement; with only year built, the first replacement in a home's life is the only event with a known age, and any home with an earlier replacement (unobserved) biases it. The **cost** per job (JOBCOST) would give a national cost distribution once the roofing JOBTYPE value is found in the public-use file; and the cost fields may have special entry codes to handle.
- Verdict: **average rate only for lifetime; a cost distribution once the roofing JOBTYPE value is found.** Work: about half a day to confirm in the full codebook, then one to two days to build the cost distribution (weights, inflation to one year, owner-occupied only).

### City permit data (Chicago example)

- [Chicago building permits since 2006](https://chicago.gov/city/en/depts/bldgs/dataset/building_permits.html): issued permits from 1 January 2006, updated daily, each with a permit type, free-text "work description", up to ten parcel numbers (PINs) since mid-2008, contractor information. The page lists no roofing permit type; roofing would have to be found in the work description (re-roofing may fall under "Easy Permit", which the page describes as "minor repairs that require no plans", but the page does not say so).
- What it could give: a re-roofing event with a date per parcel. Joined to the county assessor's year built (not in this dataset), a first re-roof is an event with a known age, and parcels with no permit yet are censored at today's age. With only about 20 years of permits (2006 to 2026), most asphalt roofs on pre-2006 homes have an unknown age at the start, so the data is left-truncated (ages before 2006 are unobserved) and the curve needs the proper handling of that. Unpermitted jobs and partial re-roofs are missed and Chicago has mostly older flat-roofed and masonry buildings; its roofs are not a US shingle sample.
- Verdict: **could give a survival curve with percentiles up to about the age the permits cover (roughly 20 years), P10 of a 25 to 30 year roof (about 8 to 12 years with a Weibull shape of 1.85 to 2.22, derived) probably within reach, but not P50 (about 24 to 28 years) or P90**, from one city. Work: several days (find the roofing records, join the assessor file, handle left truncation, fit). **Not done here, and the host data.cityofchicago.org was not reachable**, so this is an estimate of the work, not a result.

### Recommendation

1. Ship the asphalt-shingle presets as estimates from the Verisk averages (table below), so the pack is not held up.
2. Look up the roofing value of JOBTYPE in the full codebook (published tables show AHS separates roofing), then open a follow-up ticket for the AHS cost distribution (JOBCOST). It needs the AHS microdata file, which was not downloaded here. The engine's cost accepts only a `Dirac` `Money` today, so a cost distribution also needs a new or extended cost family.
3. Do not start the permit survival analysis until someone has the assessor join in hand; it is the larger job with the weaker national relevance. With about 20 years of permits, P10 of a 25 to 30 year roof is probably within reach, but P50 and P90 are not. If it is done, its output is a curve with its own censoring, which is form (c) (two stated percentiles), or (b) only if it reaches P90.

## What the preset ticket (#38) has to work with

| Preset | Best sourced figure | Form under #53 | Label |
| --- | --- | --- | --- |
| Asphalt-shingle roof, hail-prone states | average 15 | (d) single average | estimate |
| Asphalt-shingle roof, NV/AZ/UT | average 22 | (d) single average | estimate |
| Roof (Swiss, all types) | P25 37, P50 55, P75 80 | (c) two stated percentiles | sourced but not US shingle |
| InterNACHI 20 (3-tab), 30 (architectural) | opinion guideline | (d), if used (assumes the guideline figure is an average) | estimate |
| Replacement cost | AHS median $10,000 (owners, 2021 to 2023) beside Verisk $17,631 (2025 claim estimates; about 76% higher) | a point value (`Dirac`) | estimate: neither is a price list for a stated roof; the AHS may include partial and DIY jobs |

For (d) the shape is borrowed from a sourced Weibull of a similar product, named in the preset note. The only roof shape here is the Swiss one (derived: 1.85 to 2.22, 2.04 from P25 and P75), which is for a different roof; a preset that borrows it must say so. **A single average is all the US asphalt-shingle data gives.** Verisk's two averages (15 and 22) are also not comparable with InterNACHI's 20 and 30 because the definitions differ (unknown for Verisk).

## InterNACHI roof figures (opinion)

[InterNACHI life expectancy chart](https://nachi.org/life-expectancy), years: asphalt architectural 30; asphalt 3-tab 20; built-up roofing 30; clay/concrete 100+; copper 70+; EPDM 15 to 25; fiber cement 25; metal 40 to 80; modified bitumen 20; simulated slate 10 to 35; slate 60 to 150; TPO 7 to 20; wood 25. Kind: a trade-association guideline; the page says the figures come from research and testing under regular maintenance and normal wear, that hot climates greatly shorten asphalt shingle life, and that hail or hurricanes can shorten roof life. Reading a range here as P10 and P90 would be our assumption (an estimate).

## Regions

Verisk gives hail-prone states 15 and NV/AZ/UT 22; no figure covers other regions. The Swiss figures apply to Switzerland. No regional cost figure was found; the $17,631 has no stated region (carriers in Verisk's data).

## Gaps

- The original Verisk PDF, the Swiss working paper and InterNACHI were not opened by us; figures are from the fetch tool's reading.
- Verisk's definition of "lifespan" and its cost unit (roof size, type) are not in the pages read.
- No US asphalt-shingle distribution, minimum, maximum or percentile exists in what we found.
- The Swiss paper's survival-curve confidence interval for P25 (32 to 37) has an upper bound equal to the estimate; this is as reported and should be checked in the paper.
- Other roof types: InterNACHI gives US opinion figures (above); no US measured source was found.
- No dollar-year-adjusted cost series; cost per square (100 sq ft) was not found in a primary source (the cost-guide sites found are opinion, from contractor quotes, and were not used).

## Sources

| Source | URL | Retrieved / stored copy |
| --- | --- | --- |
| Verisk, State of America's Roofs 2025 | https://www.verisk.com/49be6d/siteassets/media/campaigns/gated/underwriting/the-state-of-americas-roofs.pdf | 2026-12-26, stored copy 2026-12-24 11:49 UTC |
| Volland et al., IRENE WP 20-02 | https://arodes.hes-so.ch/record/6431/files/published%20version.pdf?version=1 | 2026-12-26, unknown |
| Lasvaux et al. 2020, Status-Seminar paper (literature table) | https://arodes.hes-so.ch/record/6719/files/published%20version.pdf?version=1 | 2026-12-26, unknown |
| AHS 2015 items booklet | https://www.census.gov/content/dam/Census/programs-surveys/ahs/tech-documentation/2015/2015%20AHS%20Items%20Booklet.pdf | 2026-12-26, unknown |
| AHS 2021 PUF mini codebook | https://www.census.gov/data-tools/demo/data/uccb/ahsdict/minicodebooks/ahs_mini_2021National.pdf | 2026-12-26, stored copy 2026-12-04 10:11 UTC |
| Census FAQ on remodeling | https://www.census.gov/help/topics/faq.does-the-ahs-collect-data-on-remodeling.html | 2026-12-26, unknown |
| Chicago building permits | https://chicago.gov/city/en/depts/bldgs/dataset/building_permits.html | 2026-12-26, unknown |
| Census, 2023 Home Improvements infographic | https://www.census.gov/content/dam/Census/library/visualizations/2024/demo/2023%20Home%20Improvements%20Infographic.pdf | 2026-12-26, stored copy 2026-12-25 21:08 UTC |
| Harvard JCHS, Improving America's Housing 2021 | https://jchs.harvard.edu/sites/default/files/reports/files/harvard_jchs_improving_americas_housing_2021.pdf | 2026-12-26, stored copy 2026-11-11 01:34 UTC |
| InterNACHI life chart | https://nachi.org/life-expectancy | 2026-12-26, unknown |
