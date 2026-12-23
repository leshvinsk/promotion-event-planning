# Week 3 findings (descriptive, before any model)

Unit of analysis: item-store-week. "Regular" = priced within 3% of the item-store's own median price.
Margins are PLACEHOLDERS (foods 25%, household 35%, hobbies 40%); see the sensitivity table.

## 1. Data checks (docs/data_quality_report.json)
- 30,490 item-store pairs x 277 full weeks. Weekly units reconcile exactly to daily units; no duplicates; no negative units.
- A missing price means the item was not sold that week: 0 units in all 20.8% of item-store-weeks without a price.
- Discounts are shallow: 3.9% of priced item-store-weeks are 10% or more below normal, 0.8% are 20% or more.

## 2. Demand responds, but less than 1-for-1
Within item-store elasticity (log-log): foods -0.75, hobbies -0.52, household -0.41 (std errors about 0.01).
All three are below 1 in size, so a price cut lowers revenue in every category before any margin is counted.

## 3. Discounts do not pay back in this data (the headline, and it contradicts our hypothesis)
Units vs regular weeks, up to 10% off: foods 1.08x, hobbies 1.12x, household 1.17x. At 10 to 20% off: 1.33x, 1.30x, 1.13x.
Payback ratio (incremental margin / margin given away on sales that would have happened anyway), placeholder margins:
- up to 10% off: foods 0.44, hobbies 0.66, household 0.97
- 10 to 20% off: foods 0.23, hobbies 0.13, household 0.13
- over 20% off: 0.03 to 0.17
Break-even gross margin for the up-to-10% bin: household 36%, foods 47%, hobbies 57%. Deeper bins: foods 64% (10 to 20%), otherwise never.
So the first hypothesis (discount foods, hold back household) is NOT supported: foods respond most but also give away the most margin.
The only near-break-even case is a shallow discount on household.

## 4. Calendar effects (real)
Weekends about 20% above the weekly average. Events: Orthodox Easter +25%, Super Bowl +23%, Labor Day +22%; Thanksgiving -32%, New Year -22%.
SNAP days on foods: CA +10%, TX +16%, WI +30%. No event comes close to "several times normal".

## Caveats (important)
- Descriptive, not causal. The baseline is each item-store's regular-week average, which ignores trend and season.
- Price drops in retail data may be clearance or tied to events, which would distort lift in either direction.
- Margins are placeholders; the conclusion depends on them (see reports/payback_margin_sensitivity.csv).
- No halo effect (basket size, traffic, loyalty) is measurable here, and that is the usual business case for promotions.
