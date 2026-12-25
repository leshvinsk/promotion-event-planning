<p align="center">
  <img src="assets/logo.svg" alt="Promotion Event Planning" width="80" />
</p>

# Promotion Event Planning

[![CI](https://github.com/leshvinsk/promotion-event-planning/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/leshvinsk/promotion-event-planning/actions/workflows/ci.yml)

A consulting-style case study that asks whether retail discounts actually pay for themselves. It follows one question from raw data to a decision: data engineering on Databricks, analysis in SQL and Power BI, then modeling and optimization in Python.

## Table of Contents

- [Overview](#overview)
- [Key Findings](#key-findings)
- [Dashboard](#dashboard)
- [Methodology](#methodology)
- [Technology Stack](#technology-stack)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Quality Checks](#quality-checks)
- [Project Status](#project-status)
- [Data Source and Attribution](#data-source-and-attribution)
- [Copyright](#copyright)

## Overview

**Question.** With a fixed promotion budget and limited warehouse and staffing capacity, how should a large regional retailer set discount depth, stock and staffing by category for its next promotional event?

```mermaid
flowchart LR
    Q[Next promotional event] --> A[Which categories?]
    Q --> B[How deep?]
    Q --> C[Can operations cope?]
    Q --> D[What if demand is off?]
    Q --> E[How do we prove it?]
```

## Key Findings

Results so far are descriptive, not causal, and margins are placeholders.

| Category | Revenue, up to 10% off | Revenue, 10 to 20% off | Revenue, over 20% off | Payback, up to 10% off | Break-even margin |
|---|---|---|---|---|---|
| Foods | +9% | +10% | -7% | 0.44 | 47% |
| Hobbies | +5% | -8% | -6% | 0.66 | 57% |
| Household | +13% | -7% | -25% | 0.97 | 36% |

- **No discount band pays back** at the assumed margins. A payback of 1.0 breaks even.
- **Shallow household cuts come closest.** The answer depends on the real margin.
- **Weekends run about 20% above the weekly average.** Events range from +25% to -32% against nearby days.

## Dashboard

![Demand and events](assets/dashboard-1.png)
![Price response](assets/dashboard-2.png)
![Margin leakage](assets/dashboard-3.png)

## Methodology

**Price bands.** Each weekly price is compared with that item-store's own median price.

| Band | Price ratio |
|---|---|
| Regular | 0.97 to 1.03 |
| Up to 10% off | 0.90 to 0.97 |
| 10 to 20% off | 0.80 to 0.90 |
| Over 20% off | Below 0.80 |

**Baseline.** Average units in the item-store's regular weeks, for item-stores with at least 8 of them.

**Payback.**

```text
payback = (units - baseline_units) x discounted_unit_margin
          ----------------------------------------------------
          baseline_units x (baseline_price - price)
```

**Elasticity.** Poisson fixed effects within item-store: foods -0.98, hobbies -0.77, household -0.47.

**Limitations.** The baseline ignores trend and season, some price drops may be clearance, and basket or loyalty effects cannot be measured. Discounts in the data are shallow, so nothing here speaks to buy-one-get-one depth.

## Technology Stack

| Layer | Technology |
|---|---|
| Platform | Databricks Free Edition (PySpark, Delta, Unity Catalog) |
| Analysis | Spark SQL, DuckDB for local runs |
| Modeling | Python, pandas, NumPy |
| Reporting | Power BI |
| Quality | Ruff, pytest, GitHub Actions |

## Architecture

```text
M5 CSV files --> raw (Delta) --> core (clean facts) --> analytics (summaries) --> Power BI
                  notebook 01      notebook 02           notebook 03
```

## Project Structure

```text
promotion-event-planning/
├── .github/workflows/ci.yml    # Lint, compile and test
├── analysis/                   # Descriptive findings and checks
├── assets/                     # Logo and dashboard images
├── config/assumptions.json     # Placeholder margins and costs
├── docs/                       # Findings, data dictionary, data quality report
├── etl/
│   ├── clean_core.py           # Local clean step
│   └── databricks/             # Notebooks 01 to 03
├── reports/                    # Summary tables and figures
├── sql/views.sql               # SQL views
└── tests/                      # Synthetic-data test
```

## Getting Started

Download the M5 files (see [Data Source](#data-source-and-attribution)).

**Databricks:** run the notebooks in `etl/databricks/` in order. Notebook 01 explains where to upload the files.

**Locally** (Python 3.12 or later), with the CSVs in `data/raw/`:

```bash
pip install -r requirements.txt
python etl/clean_core.py
python analysis/week3_descriptive.py
python analysis/week3_margin_sensitivity.py
python analysis/week3_elasticity_check.py
```

<details>
<summary>SQL for the revenue table used on the Price Response page</summary>

```sql
CREATE OR REPLACE TABLE workspace.analytics.revenue_response AS
WITH f AS (
  SELECT *, CASE WHEN price_ratio > 1.03 THEN '1 above normal'
    WHEN price_ratio >= 0.97 THEN '2 regular' WHEN price_ratio >= 0.90 THEN '3 up to 10% off'
    WHEN price_ratio >= 0.80 THEN '4 10 to 20% off' ELSE '5 over 20% off' END AS price_bin
  FROM workspace.core.fact_item_store_week WHERE price IS NOT NULL),
r AS (SELECT item_id, store_id, AVG(units) AS regular_units FROM f
  WHERE price_bin = '2 regular' GROUP BY item_id, store_id HAVING COUNT(*) >= 8)
SELECT f.cat_id, f.price_bin,
  SUM(f.units * f.price) / SUM(r.regular_units * f.baseline_price) - 1 AS revenue_change
FROM f JOIN r USING (item_id, store_id)
WHERE f.price_bin IN ('3 up to 10% off', '4 10 to 20% off', '5 over 20% off')
GROUP BY f.cat_id, f.price_bin
```
</details>

## Quality Checks

```bash
ruff check .
pytest -q
```

The test uses made-up data, so it runs without the M5 files. On the real files, the pipeline checks that weekly units equal daily units, that no item-store-week is duplicated, and that Databricks results match the local run.

## Project Status

| Stage | Status |
|---|---|
| Ingest and core tables | Done |
| Descriptive analysis and Power BI report | Done |
| Demand model and uplift estimate | Next |
| Optimizer and stress test | Planned |
| Operations simulation | Planned |
| What-if dashboard and pilot design | Planned |

## Data Source and Attribution

This project uses the M5 Forecasting - Accuracy competition data (Walmart unit sales, prices and calendar).

- Source: https://www.kaggle.com/competitions/m5-forecasting-accuracy (files downloaded from a re-upload at https://zenodo.org/records/12636070)
- Terms: subject to the competition rules (non-commercial use, academic research and education).
- The data is not redistributed here. Download it from Kaggle after accepting the rules.
- Changes: cleaned, reshaped and aggregated by this code. Only summary results and charts are included.
- Not affiliated with or endorsed by Walmart, Kaggle or the competition organisers.

## Copyright

Copyright (c) 2026 Leshvin Surish Kumar. All rights reserved.

This repository is public so the work can be read and reviewed. No license is granted to use, copy, modify or distribute
the code or written content without written permission. This does not apply to the M5 data, which is not included here
and is covered by its own terms.
