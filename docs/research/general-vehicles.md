# Research: general pack (passenger car and light truck)

Read 2026-12-26 through a web-fetch tool that returns a text summary of a page, from a stored copy of the page (the dates the tool gave are in the table). **Before a figure is changed, open the page and check it.** This note covers the two presets in `packs/general`; the reasons for the items left out are at the end.

## Lifetimes

Source: Lu, S., *Vehicle Survivability and Travel Mileage Schedules*, NHTSA DOT HS 809 952, January 2006 ([NHTSA](https://crashstats.nhtsa.dot.gov/Api/Public/ViewPublication/809952), stored copy of 2026-10-26). Form: a survival table, not percentiles, so the preset is an estimate (form (b) needs percentiles as printed).

| Class | Table | Survival at age 6 / 7 | at 13 / 14 | at 19 / 20 (cars), 27 / 28 (light trucks) | P10, P50, P90 (interpolated) |
| --- | --- | --- | --- | --- | --- |
| Passenger cars | Table 3, p. 9 | 0.9188 / 0.8918 | 0.5094 / 0.4142 | 0.1200 / 0.0916 | 6.7, 13.1, 19.7 years |
| Light trucks (pickups, SUVs, vans) | Table 4, p. 12 | (age 4 / 5) 0.9190 / 0.8913 | 0.5517 / 0.5009 | 0.1017 / 0.0887 | 4.7, 14.0, 27.1 years |

- The percentiles are where the printed curve crosses 0.90, 0.50 and 0.10, by straight-line interpolation between printed ages, reading the age as years. The report does not say whether age 1 is the start or the end of the first year, so each may be off by half a year.
- Ages 21 to 25 (cars) and 21 to 36 (light trucks) are printed only as "adjusted" rates. The light-truck P90 rests on them; the car P90 (19.7) does not.
- The fits (`fit_quantiles`) have misfits of 0.006 (cars) and 0.010 (light trucks): cars shape 2.855, scale 14.78 years; light trucks shape 1.757, scale 17.01 years.
- NHTSA DOT HS 813 647 (December 2024, Tables 14 and 12 to 15) reprints these schedules for model years 2006 to 2011 (the same numbers) and gives newer cohorts: model years 2012 to 2019 reach a survival of about 0.5 at age 16 to 17 for cars and 15 to 16 for light trucks, but are printed only to age 20, where 0.24 (cars) and 0.31 (light trucks) are still on the road, so no P90 can be read. They are not used; newer vehicles may live longer than the 2006 schedule says.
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

- **Commercial HVAC (rooftop units, chillers, boilers).** ASHRAE's equipment life chart gives a median per type (rooftop units 15, centrifugal chillers 23, steel fire-tube boilers 25 years; [chart copy](https://www.shipleyenergy.com/wp-content/uploads/2025/09/ASHRAE_Chart_HVAC_Life_Expectancy.pdf), undated). A single median is form (d), which needs a sourced Weibull of a similar product to borrow a shape from, and the rental pack has none for commercial equipment (its HVAC presets are not shipped yet). No installed-cost figure for these was found that this sandbox could read.
- **Elevators and other commercial building systems.** No cost or sourced life found.
- **Medium and heavy trucks.** Belong to the trucking pack.
