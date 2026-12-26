# Worked examples: the rental and homeowner pack

Two examples of a small landlord and an owner-occupier going from presets to a reserve. Both are
tests with stored results (`tests/packs/test_rental_examples.py` and `tests/packs/golden/`), so
the numbers below are the ones the engine gives today; if a change to the model moves them, the
test fails until the golden file is updated on purpose. The code excerpts are shortened from the
test file.

All dollar figures are nominal US dollars, start 1 January 2027, ten years, the factory defaults
(2% inflation, no category offset). A figure such as "P90" is the amount that has a 90% chance of
being enough.

## From a preset to a forecast

```python
from dataclasses import replace
from datetime import date
from decimal import Decimal

from capex_engine.application.inputs import PortfolioDraft
from capex_engine.domain.model import (
    Currency,
    DistributionFamily,
    Duration,
    ForecastSettings,
    Money,
)
from capex_engine.factory import build_families, build_forecaster, build_preset_catalog

USD = Currency("USD")
settings = ForecastSettings(start=date(2027, 1, 1), horizon=Duration.from_years(10), currency=USD)
# A single known value, no spread: an exact age or an exact cost.
ages: DistributionFamily[Duration] = build_families().get("dirac")
costs: DistributionFamily[Money] = build_families().get("dirac")

catalog = build_preset_catalog()
draft = catalog.event_from("rental.dishwasher")  # an EventDraft: an editable copy
```

A preset leaves `quantity` and `current_age` empty because only the caller knows them. The caller
copies the draft with what they know (`dataclasses.replace`), puts the drafts in a
`PortfolioDraft` and asks the forecaster:

```python
nine_years = ages.from_params({"value": Duration.from_years(9)})
dishwasher = replace(draft, id="unit-a.dishwasher", current_age=nine_years)
forecast = build_forecaster().forecast(PortfolioDraft((dishwasher,)), settings)
forecast.cumulative[-1].quantile(0.95)  # Money: the P95 reserve for 10 years
```

Any field can be edited: `current_age`, `quantity`, `cost` and `cost_as_of`, even the `lifetime`.
Editing the copy never changes the preset.

## Example 1: a landlord with two units

Unit A (built 2004) has a 19-year-old roof, a gas water heater, a dishwasher, a refrigerator,
carpet and paint, each with its own age. Unit B (a 2016 duplex) has a 10-year-old roof, carpet and a dishwasher, and, for
the two sides, two electric water heaters and two washers (`quantity=2`). The landlord also edits
a draft: unit B's dishwasher cost 1,150, not the preset's, so `cost=1150 USD` and
`cost_as_of=2024-03-01` replace the preset's. The last item is the landlord's van, a preset from the `general` pack (`general.light-truck-suv`, 4 years old), because a preset from any pack goes through the same catalog.

Reserve to hold (cumulative spend over the years, in dollars):

| By end of | P50 | P90 | P95 | Mean |
| --- | ---: | ---: | ---: | ---: |
| 2027 | 836 | 19,364 | 27,352 | 6,624 |
| 2028 | 4,510 | 38,262 | 52,632 | 13,795 |
| 2029 | 19,908 | 54,136 | 72,102 | 21,776 |
| 2030 | 23,500 | 73,446 | 82,524 | 30,349 |
| 2031 | 31,730 | 82,776 | 94,312 | 38,399 |
| 2032 | 35,938 | 88,760 | 105,062 | 46,669 |
| 2033 | 48,524 | 102,770 | 110,342 | 55,604 |
| 2034 | 56,920 | 111,768 | 121,876 | 64,990 |
| 2035 | 61,960 | 116,396 | 134,794 | 73,650 |
| 2036 | 77,630 | 131,354 | 150,400 | 82,351 |

Read it as: to be 95% sure of covering everything through 2031, hold about 94,300; the average spend
is 38,400, and the middle outcome (P50, 31,700) is lower because a roof or the van is a big lump
that may or may not fall in the window.

## Example 2: an owner-occupied house

A house built in 2004: roof (17 years old), windows and siding (22), exterior paint (4), a heat
pump water heater (3), dishwasher (7), washer and dryer (9), gas range (14), carpet in two rooms
(`quantity=2`), and two refrigerators (`quantity=2`, kitchen and garage). A contractor quoted
19,500 for the roof in October 2026, so the owner replaces the preset's cost and date on that one
draft:

```python
roof = replace(
    catalog.event_from("rental.roof-asphalt-shingle-hail-states"),
    id="roof",
    current_age=ages.from_params({"value": Duration.from_years(17)}),
    cost=costs.from_params({"value": Money(Decimal(19500), USD)}),
    cost_as_of=date(2026, 10, 1),
)
```

Reserve to hold:

| By end of | P50 | P90 | P95 | Mean |
| --- | ---: | ---: | ---: | ---: |
| 2027 | 1,026 | 20,124 | 21,616 | 4,918 |
| 2028 | 3,744 | 25,342 | 28,662 | 10,316 |
| 2029 | 10,890 | 31,710 | 44,890 | 16,681 |
| 2030 | 25,702 | 46,878 | 51,922 | 23,534 |
| 2031 | 28,986 | 52,500 | 56,236 | 28,666 |
| 2032 | 33,024 | 55,960 | 59,748 | 33,394 |
| 2033 | 35,070 | 59,448 | 73,292 | 38,057 |
| 2034 | 37,606 | 64,026 | 79,056 | 42,719 |
| 2035 | 42,854 | 76,892 | 82,532 | 47,438 |
| 2036 | 54,886 | 82,230 | 86,378 | 52,358 |

The gap between P50 and P95 is the price of certainty: a 95% reserve through 2029 is about 45,000
against a middle outcome of 11,000, because the roof and the siding are near the age where they fail
(the roof's average life in hail states is 15 years).

## Checking the presets themselves

`tests/packs/test_rental_forecasts.py` runs every rental preset alone for ten years (two units, 5
years old) and checks that its expected spend falls inside a stated range for years 1 to 5 and for years 6 to 10, so a cost off by a factor of 10 or a lifetime in the wrong unit fails there, and that each fitted lifetime stays within its stated misfit bound. Adding a
preset to the pack means adding its range there.
