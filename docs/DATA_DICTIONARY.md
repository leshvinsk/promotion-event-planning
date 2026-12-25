# Data Dictionary

## core (cleaned data)

| Table | Grain | Key columns |
|---|---|---|
| `dim_date` | One row per day | `d`, `date`, `wm_yr_wk`, `weekday`, event names and types, `snap_CA/TX/WI`, `is_weekend`, `has_event` |
| `dim_item` | One row per item | `item_id`, `dept_id`, `cat_id` |
| `dim_store` | One row per store | `store_id`, `state_id` |
| `fact_item_store_week` | Item, store, week | `units`, `price`, `baseline_price`, `price_ratio`, `discount_depth` |
| `fact_daily_category_store` | Category, store, day | `units` |

| Column | Meaning |
|---|---|
| `price` | Weekly sell price in USD. Empty when the item was not sold that week |
| `baseline_price` | The item-store's median price over the 277 full weeks |
| `price_ratio` | `price / baseline_price` |
| `discount_depth` | `1 - price_ratio`, never below 0 |

## analytics (summary tables for Power BI)

| Table | Content |
|---|---|
| `category_week` | Units, revenue and average discount by category and week |
| `price_response` | Units compared with regular weeks, by category and price band |
| `revenue_response` | Revenue change compared with regular weeks (SQL in the README) |
| `payback`, `payback_margin_sensitivity` | Discount payback, and how it changes with gross margin |
| `elasticity` | Early log(1 + units) estimate. Superseded by `analysis/week3_elasticity_check.py` |
| `weekday_index`, `event_effects`, `snap_effect_foods` | Calendar effects |
| `assumption_margins` | Placeholder gross margins |
