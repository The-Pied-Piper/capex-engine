# Research: roof lifetimes and replacement cost (rental and homeowner pack)

Ticket: #51. Feeds #38 (the rental pack presets). Sister notes: [rental-hvac.md](rental-hvac.md), [rental-appliances.md](rental-appliances.md). The rules for turning a published figure into a lifetime are in [architecture.md: Published figures become lifetimes](../architecture.md#published-figures-become-lifetimes).

Retrieved: 2026-12-26, through a fetch tool that returns a text summary of a stored copy of each page (stored-copy dates are in the Sources list; "unknown" means the tool did not report one). The research environment cannot open verisk.com, researchgate.net, nachi.org or data.cityofchicago.org directly, so **no figure here was read from the original PDF by us**. Each figure below is "as reported by the fetch tool"; check it against the document before a preset ships (the Verisk page numbers are the tool's).

## How to read this note

- **Sourced** is a number printed in the source, with its kind (average, median, quartile). **Derived** is computed here from sourced numbers (formula given). **Estimate** is a judgment; the only ones here are marked.
- This note does not decide how a figure becomes P10, P50 or P90. Where it reads a published range as percentiles it says so and calls it an assumption.

## Summary

| Item | Figure | Kind | Applies to | Source |
| --- | --- | --- | --- | --- |
| Asphalt-shingle roof life, hail-prone states | 15 years | average; "lifespan" is not defined in the report | US hail-prone states | Verisk 2025, p. 13 |
| Asphalt-shingle roof life, Nevada, Arizona, Utah | 22 years | average, same caveat | NV, AZ, UT | Verisk 2025, p. 13 |
| Share of US asphalt-shingle homes with under 4 years of life left | 29% | share (not a lifetime) | US | Verisk 2025, p. 13 |
| Roof replacement cost | $17,631 | average; Verisk calls it "average roof replacement costs" (2025). Whether it covers shingle only, and the unit (whole roof, typical home size), is not stated in the pages read | US, 2025 dollars | Verisk 2025, p. 3 |
| Roof replacement cost, 2021 to 2024 | $15,867 | average of the years 2021 to 2024 | US, nominal dollars of each year | Verisk 2025, p. 11 |
| Swiss roof life (flat and sloping together) | P25 37, median 55, P75 80 years | Kaplan-Meier quartiles, with censoring | Switzerland, owner-occupied, all roof types | Volland et al. 2020, Table 2 |
| Swiss roof life, literature | sloping roof 40, flat roof 25 to 30 | norm and literature medians/averages | Switzerland | Table 1, p. 94 of the published version (DUREE, SIA 2032, CRB) |
| Roof, InterNACHI | architectural 30, 3-tab 20 | opinion (from the ticket; not re-read) | US | InterNACHI |

## Verisk, State of America's Roofs (2025)

- **Lifespan.** "Hail-prone states: Average 15-year roof lifespan" and "Western states (Nevada, Arizona, Utah): Average 22-year lifespan" (p. 13). Kind: average. **The report does not define "lifespan" or "remaining useful life"** (the tool found no definition); its only methodology note is for roof age: "Determined by permit data, aerial imagery, assessor records, real estate transactions, and claims history". We cannot say whether a lifespan is time to replacement, time to a claim, or an insurer's useful-life model. A lifespan of 15 years in hail states is far below the Swiss median and below InterNACHI's 20 to 30, which fits either a hail effect or a different definition. No percentile or survival curve is printed.
- **Share near end of life.** "Approximately 29% of U.S. homes with asphalt shingles have less than four years of remaining useful roof life" (p. 13). A share, not a lifetime. It is not usable as a quantile without knowing how "remaining useful life" is computed.
- **Cost.** "Average roof replacement costs reached $17,631" (p. 3), in 2025; the p. 11 table shows an average of $15,867 for 2021 to 2024 and $17,631 for 2025 (+33.3%). The pages read do not say whether the dollars are of the year, what roof type or size it is, or which region; treat it as a national average, 2025 dollars, for an unspecified roof. The ticket's wording ("average replacement value") is not what the report says; it says "replacement costs". **Gap: unit, roof type and region of this cost are unknown.**
- **Regions.** Only the two groupings above. The report does not (in the pages read) give a figure for other regions.

## Swiss Kaplan-Meier study

[Volland, Farsi, Lasvaux and Padey, "Service life of building elements: An empirical investigation", IRENE Working Paper 20-02, University of Neuchatel (December 2019 version)](https://arodes.hes-so.ch/record/6431/files/published%20version.pdf?version=1). Survey of owner-occupied Swiss homes (SHEDS, 2017 and 2018); an observed replacement or major renovation ends an element's life, and homes with the element still in place are right-censored.

| Element | P25 | Median | P75 | Observations (renovations) |
| --- | --- | --- | --- | --- |
| Roofs (flat and sloping together) | 37 [95% CI 32 to 37] | 55 [50 to 57] | 80 [70 to 83] | 2,297 (622) |
| Windows | 26 | 35 | 48 | 2,413 (1,073) |
| Heating systems | 20 | 28 | 40 | 2,291 (1,170) |

(Table 2, p. 24 as the tool reported.)

- **The ticket's "37 to 80" is the quartile pair (P25 and P75), not a P10/P90 span.** Reading it as P10 and P90 would be wrong; the paper prints three quantiles, so this is form (b) of #53 with P25, P50 and P75, not P10, P50 and P90. The engine's `fitted_from` takes P10, P50 and P90, so the preset ticket cannot use `fitted_from` as it stands; it can solve a Weibull through two of the quartiles as form (c) (derived above).
- **Derived: a Weibull through the printed quartiles** (delay 0, `shape = ln(L2/L1)/ln(t2/t1)`, `scale = t1/L1^(1/shape)`, L = -ln(1-p)): P25 with P75 gives shape 2.04, scale 68.2 (P10 22.6, P50 56.9, P90 102.6, mean 60.4); P25 with P50 gives shape 2.22 and scale 64.9; P50 with P75 gives shape 1.85 and scale 67.1. The three pairs agree (shape 1.85 to 2.22), so a Weibull describes the curve well; the P90 of 95 to 105 years is an extrapolation past the printed P75 and no survey home is that old.
- **Not for a US asphalt-shingle preset.** Roofs here are Swiss, flat and sloping together (many are tile, slate or metal, which last longer), and the lives are to *replacement or major renovation*, a definition close to what a reserve needs. The study's own literature table (SIA 2032 norm, CRB, DUREE database) gives sloping roofs 40 years and flat roofs 25 to 30, so even the Swiss survey's median (55) is well above the Swiss norms. The paper notes that "facades and roofs remain much longer in use than they should be according to norms" (p. 19, as reported).
- Use: the shape (about 2) is a sourced shape for a roof's wear-out, and the method shows survey data can give a survival curve. Nothing more.

## Can AHS or city permits give P10, P50 and P90?

### American Housing Survey (AHS) public-use file

- The AHS asks about home improvement since 2011 ([Census FAQ](https://www.census.gov/help/topics/faq.does-the-ahs-collect-data-on-remodeling.html)): owner-occupied households, projects in the past two years. In the 2015 items booklet, **roofing is a job type**: ROOF ("Have you added or replaced any of the following: roofing?"), ROOFAM (cost of the whole job, "including your costs and any amount covered by insurance"), ROOFCMP (job complete), ROOFYR (year completed, in the survey year or one of the two before). Variables ROOFWK (did the household do the work) and ROOFB (same job as before) also exist.
- **No roof age and no year the roof was last replaced** appear in the items booklet (only the building's year built: YRBUILT, BUILTQ, DECADEQ) or in the 2021 PUF mini codebook (roof type WFRROOF and condition flags only: holes, sagging, missing shingles, leaks). The booklet text was cut off at its end and the mini codebook lists only a part of the variables, so "not asked" is not proven; check the full codebook.
- What that gives: an **annual rate of re-roofing against home age** (replacements in the last two years among homes of a given year built), not a survival curve. Because the roof's age at replacement is unknown (it is not necessarily the home's age: a roof may have been replaced before), the data cannot give an age at replacement for each event. A survival curve would need the age of the roof at replacement; with only year built, the first replacement in a home's life is the only event with a known age, and any home with an earlier replacement (unobserved) biases it. What it could give well: the **cost** distribution (ROOFAM has a number for each job, across the country, for jobs since 2011), which is a P10/P50/P90 of cost.
- Verdict: **average rate only for lifetime, a real distribution for cost.** Work: about half a day to confirm in the full codebook, one to two days to build the cost distribution (weights, inflation to one year, owner-occupied only).

### City permit data (Chicago example)

- [Chicago building permits since 2006](https://chicago.gov/city/en/depts/bldgs/dataset/building_permits.html): issued permits from 1 January 2006, updated daily, each with a permit type, free-text "work description", up to ten parcel numbers (PINs) since mid-2008, contractor information. The page lists no roofing permit type; roofing would have to be found in the work description (re-roofing may fall under "Easy Permit", which the page describes as "minor repairs that require no plans", but the page does not say so).
- What it could give: a re-roofing event with a date per parcel. Joined to the county assessor's year built (not in this dataset), a first re-roof is an event with a known age, and parcels with no permit yet are censored at today's age. With only about 20 years of permits (2006 to 2026), most asphalt roofs on pre-2006 homes have an unknown age at the start, so the data is left-truncated (ages before 2006 are unobserved) and the curve needs the proper handling of that. Unpermitted jobs and partial re-roofs are missed and Chicago has mostly older flat-roofed and masonry buildings; its roofs are not a US shingle sample.
- Verdict: **could give a survival curve with percentiles up to about the age the permits cover (roughly 20 years), not P90 of a 25 to 30 year roof**, from one city. Work: several days (find the roofing records, join the assessor file, handle left truncation, fit). **Not done here, and the host data.cityofchicago.org was not reachable**, so this is an estimate of the work, not a result.

### Recommendation

1. Ship the asphalt-shingle presets as estimates from the Verisk averages (table below), so the pack is not held up.
2. Open a follow-up ticket for the AHS cost distribution (ROOFAM), a small, bounded job that fixes the cost gap. This needs the AHS microdata file, which was not downloaded here.
3. Do not start the permit survival analysis until someone has the assessor join in hand; it is the larger job with the weaker national relevance. If it is done, its output is a curve with its own censoring, which becomes a (b) figure.

## What the preset ticket (#38) has to work with

| Preset | Best sourced figure | Form under #53 | Label |
| --- | --- | --- | --- |
| Asphalt-shingle roof, hail-prone states | average 15 | (d) single average | estimate |
| Asphalt-shingle roof, NV/AZ/UT | average 22 | (d) single average | estimate |
| Roof (Swiss, all types) | P25 37, P50 55, P75 80 | quartiles (not P10/P90) | sourced but not US shingle |
| InterNACHI 20 (3-tab), 30 (architectural) | opinion | not a range | estimate |

For (d) the shape is borrowed from a sourced Weibull of a similar product, named in the preset note. The only sourced roof shape here is the Swiss one (about 2, derived above), which is for a different roof; a preset that borrows it must say so. **A single average is all the US asphalt-shingle data gives.** Verisk's two averages (15 and 22) are also not comparable with InterNACHI's 20 and 30 because the definitions differ (unknown for Verisk).

## Regions

Verisk gives hail-prone states 15 and NV/AZ/UT 22; no figure covers other regions. The Swiss figures apply to Switzerland. No regional cost figure was found; the $17,631 is national.

## Gaps

- The original Verisk PDF, the Swiss working paper, and InterNACHI were not opened by us; figures are from the fetch tool's reading.
- Verisk's definition of "lifespan" and its cost unit (roof size, type) are not in the pages read.
- No US asphalt-shingle distribution, minimum, maximum or percentile exists in what we found.
- The Swiss paper's survival-curve confidence interval for P25 (32 to 37) has an upper bound equal to the estimate; this is as reported and should be checked in the paper.
- Other roof types (metal, tile, slate, flat): only the Swiss norms/literature; no US source found.
- No dollar-year-adjusted cost series; cost per square (100 sq ft) was not found in a primary source (the cost-guide sites found are opinion, from contractor quotes, and were not used).

## Sources

| Source | URL | Retrieved / stored copy |
| --- | --- | --- |
| Verisk, State of America's Roofs 2025 | https://www.verisk.com/49be6d/siteassets/media/campaigns/gated/underwriting/the-state-of-americas-roofs.pdf | 2026-12-26, stored copy 2026-12-24 11:49 UTC |
| Volland et al., IRENE WP 20-02 | https://arodes.hes-so.ch/record/6431/files/published%20version.pdf?version=1 | 2026-12-26, unknown |
| Swiss study, later published paper (literature table) | https://arodes.hes-so.ch/record/6719/files/published%20version.pdf?version=1 | 2026-12-26, unknown |
| AHS 2015 items booklet | https://www.census.gov/content/dam/Census/programs-surveys/ahs/tech-documentation/2015/2015%20AHS%20Items%20Booklet.pdf | 2026-12-26, unknown |
| AHS 2021 PUF mini codebook | https://www.census.gov/data-tools/demo/data/uccb/ahsdict/minicodebooks/ahs_mini_2021National.pdf | 2026-12-26, stored copy 2026-12-04 10:11 UTC |
| Census FAQ on remodeling | https://www.census.gov/help/topics/faq.does-the-ahs-collect-data-on-remodeling.html | 2026-12-26, unknown |
| Chicago building permits | https://chicago.gov/city/en/depts/bldgs/dataset/building_permits.html | 2026-12-26, unknown |
| InterNACHI life chart (from the ticket, not re-read) | https://nachi.org/life-expectancy | not retrieved |
