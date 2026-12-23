# Promotion Event Planning

How should a large regional retailer set discount depth, stock and staffing by category for its next promotional event?
Built on the public M5 Forecasting dataset (real sales, prices and events), with the operational layer simulated and labeled.
Full spec: the PRD. Current status: weeks 1 to 3 done locally (clean, core tables, descriptive analysis). Weeks 4 to 8 pending.

## Run (local version)
```
pip install duckdb pyarrow pandas numpy matplotlib
python etl/clean_core.py <folder with calendar.csv, sales_train_evaluation.csv, sell_prices.csv>
python analysis/week3_descriptive.py
python analysis/week3_margin_sensitivity.py
```
`etl/databricks/01_ingest_m5.py` is the Databricks Free Edition ingest notebook (not yet run on Databricks).

## Layout
config/ assumptions (all placeholders) | etl/ ingest and clean | sql/ views | analysis/ descriptive scripts |
models/, simulation/, dashboard/, experiment/ (weeks 4 to 7) | reports/ tables and figures | docs/ data quality report, findings

## Data honesty
Real: daily sales, weekly prices, calendar events. Simulated (later weeks): hourly demand, stock, costs, staffing, delivery.
Margins in config/assumptions.json are placeholders. M5 license terms still to be confirmed before publishing.
