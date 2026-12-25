# Week 3 findings (descriptive, before any model)

Unit of analysis: item-store-week. "Regular" = priced within 3% of the item-store's own median price.
Margins are PLACEHOLDERS (foods 25%, household 35%, hobbies 40%).
Results were produced locally and reproduced on Databricks.

## 1. Data checks
- 30,490 item-store pairs x 277 full weeks. Weekly units match daily units exactly; no duplicates, no negative units.
- A missing price means the item was not sold that week (0 units in those weeks).
- Discounts are shallow: 3.9% of priced item-store-weeks are 10% or more below normal, 0.8% are 20% or more.

## 2. Price response
Elasticity within item-store (Poisson fixed effects): foods -0.98, hobbies -0.77, household -0.47.
An earlier log(1 + units) estimate (-0.75, -0.52, -0.40) understated the response for slow-selling items.

Revenue in discounted weeks compared with regular weeks:

| Category | Up to 10% off | 10 to 20% off | Over 20% off |
|---|---|---|---|
| Foods | +9% | +10% | -7% |
| Hobbies | +5% | -8% | -6% |
| Household | +13% | -7% | -25% |

Cuts up to 10% lifted revenue in all three categories. Cuts over 20% lowered it in all three.

## 3. Payback: no discount band pays back at the assumed margins
Payback ratio = margin gained on extra units / margin given away on sales that would have happened anyway.

| Category | Up to 10% off | 10 to 20% off | Over 20% off | Break-even margin (up to 10% off) |
|---|---|---|---|---|
| Foods | 0.44 | 0.23 | 0.03 | 47% |
| Hobbies | 0.66 | 0.13 | 0.17 | 57% |
| Household | 0.97 | 0.13 | 0.03 | 36% |

Shallow household cuts come closest. At a 45% margin they would pay back (1.31), so the real margin matters.
The first hypothesis (discount foods, hold back household) is not supported.

## 4. Calendar effects
Weekends run about 20% above the weekly average. Events against a local baseline: Orthodox Easter +25%,
Super Bowl +23%, New Year -22%, Thanksgiving -32%. SNAP days on foods: CA +10%, TX +16%, WI +30%.

## Caveats
- Descriptive, not causal. The baseline is each item-store's regular-week average and ignores trend and season.
- Some price drops may be clearance or tied to events.
- Margins are placeholders and the payback conclusion depends on them.
- Basket, traffic and loyalty effects cannot be measured in this data.
