# Research: general pack (passenger car and light truck)

Read 2026-12-26 through a web-fetch tool that returns a text summary of a page, from a stored copy of the page (the dates the tool gave are in the table). **Before a figure is changed, open the page and check it.** This note covers the two presets in `packs/general`; the reasons for the items left out are at the end.

## Lifetimes

Source: Lu, S., *Vehicle Survivability and Travel Mileage Schedules*, NHTSA DOT HS 809 952, January 2006 ([NHTSA](https://crashstats.nhtsa.dot.gov/Api/Public/ViewPublication/809952), stored copy of 2026-10-26). Form: a survival table, not percentiles, so the preset is an estimate (form (b) needs percentiles as printed).

| Class | Table | Survival at age 6 / 7 | at 13 / 14 | at 19 / 20 (cars), 27 / 28 (light trucks) | P10, P50, P90 (interpolated) |
| --- | --- | --- | --- | --- | --- |
| Passenger cars | Table 3, p. 9 | 0.9188 / 0.8918 | 0.5094 / 0.4142 | 0.1200 / 0.0916 | 6.7, 13.1, 19.7 years |
| Light trucks (pickups, SUVs, vans) | Table 4, p. 12 | (age 4 / 5) 0.9190 / 0.8913 | 0.5517 / 0.5009 | 0.1017 / 0.0887 | 4.7, 14.0, 27.1 years |

- Which column: the report prints an "Adjusted" survival rate (ages 1 to 20, from the registration counts, shifted one year) and an "Estimated" rate (ages 1 to 25 for cars and 1 to 36 for light trucks, from the regression 1 - exp(-exp(A + B x age))). The presets use the Estimated column, which NHTSA's own final schedules (its Tables 7 and 8) use; Adjusted differs a little (light-truck P10 4.1 years against 4.7).
- The percentiles are where the printed Estimated curve crosses 0.90, 0.50 and 0.10, by straight-line interpolation between printed ages.
- Age: the report defines age 0 as the calendar year after the model year (survival 1.0), age 1 the year after. So the table's age is time since that baseline year; the offset from the owner's purchase is not published and is left out.
- The light-truck P90 rests on the Estimated values for ages 21 to 36, which are the regression beyond the Adjusted column (printed to age 20); the car P90 (19.7) is inside the age 20 range.
- The fits (`fit_quantiles`) have misfits of 0.006 (cars) and 0.010 (light trucks): cars shape 2.855, scale 14.78 years; light trucks shape 1.757, scale 17.01 years.
- NHTSA DOT HS 813 647 (December 2024) Table 15, for model years 2012 to 2019, is newer and prints survivability to age 30 (cars) and 37 (light trucks), where cars have 0.024 and light trucks 0.027 left (read through the fetch tool; check the PDF before using it). It shows longer lives. Age 1 is printed as 1.000, read as the start of life (time = age - 1): cars P10, P50, P90 6.55, 15.42, 22.28 years; light trucks 5.68, 14.71, 29.30 years. A Weibull fit to the car figures has a misfit of 0.051 (0.042 if the ages are read as printed, without the shift), above the 0.05 limit for shipping a fit; the light-truck fit has 0.024 (shape 1.888, scale 18.46 years). Not used, so that both presets rest on one schedule; the 2006 lives are shorter. For the light truck the 2006 curve gives a larger expected spend at every horizon tried (3 to 30 years); for the car it does so only beyond about 7 years, and is lower before that (25% lower at 3 years, 9.5% at 5). Tables 12 to 14 of the same report give older and intermediate cohorts (Table 14 repeats the 2006 numbers).
- What the life is: the time until a vehicle leaves the registered fleet. An owner who sells at 5 years is not the end of that vehicle's life, so the preset is the longest time an owner could hold a vehicle, and a fleet that replaces on a schedule should set its own lifetime.

## Costs

Source: Cox Automotive, Kelley Blue Book Average Transaction Price data tables, December 2025, p. 3 ([PDF](https://www.coxautoinc.com/wp-content/uploads/2026/01/December-2025-Kelley-Blue-Book-Average-Transaction-Price-tables.pdf), stored copy; the KBB release of 2026-01-13 gives the same industry figure of 50,326). Prices are averages of transactions in December 2025, before incentives. No full-year 2025 figure is on the pages read, so `cost_as_of` is 2025-12-01.

| Segment | Dec 2025 average price (USD) | Used |
| --- | --- | --- |
| Subcompact car | 24,660 | |
| Compact car | 26,945 | |
| Mid-size car | 33,557 | passenger car preset |
| Compact SUV or crossover | 36,417 | |
| Small or mid-size pickup | 43,144 | |
| Minivan | 47,723 | |
| Mid-size SUV or crossover | 49,144 | light truck preset |
| Full-size pickup | 66,386 | |
| Van | 58,822 | |
| All new vehicles | 50,326 | |

The segment for each preset is our choice (a typical household vehicle); the preset says so in its cost note.

## Left out

- **Commercial HVAC (rooftop units, chillers, boilers).** ASHRAE's equipment life chart gives a median per type (rooftop units 15, centrifugal chillers 23, steel fire-tube boilers 25 years; [chart copy](https://www.shipleyenergy.com/wp-content/uploads/2025/09/ASHRAE_Chart_HVAC_Life_Expectancy.pdf), undated). A median is not an average, so the form (d) rule would need an assumption on top, and no installed-cost figure for commercial equipment was found that this sandbox could read, so no preset is made.
- **Elevators and other commercial building systems.** No cost or sourced life found.
- **Medium and heavy trucks.** Belong to the trucking pack.
