"""Week 1-2: clean M5 and build the core tables (local version using pandas + parquet).

Raw M5 files -> core tables:
  dim_date, dim_item, dim_store, fact_item_store_week, fact_daily_category_store
plus a data quality report. Mirrors the PRD steps: ingest, clean, model, derive, flag, validate.
"""
import json
import os
import sys
import time
import numpy as np, pandas as pd

RAW = sys.argv[1] if len(sys.argv) > 1 else "data/raw"
OUT = sys.argv[2] if len(sys.argv) > 2 else "data/processed"
t0 = time.time()
os.makedirs(OUT, exist_ok=True)
os.makedirs("docs", exist_ok=True)
report = {}

# ---------- 1. Ingest ----------
cal = pd.read_csv(f"{RAW}/calendar.csv")
head = pd.read_csv(f"{RAW}/sales_train_evaluation.csv", nrows=1)
dcols = [c for c in head.columns if c.startswith("d_")]
id_cols = ["id", "item_id", "dept_id", "cat_id", "store_id", "state_id"]
sales = pd.read_csv(f"{RAW}/sales_train_evaluation.csv",
                    dtype={**{c: "category" for c in id_cols}, **{c: "int16" for c in dcols}})
prices = pd.read_csv(f"{RAW}/sell_prices.csv",
                     dtype={"store_id": "category", "item_id": "category", "wm_yr_wk": "int32", "sell_price": "float32"})
report["raw_rows"] = {"calendar": len(cal), "sales": len(sales), "sell_prices": len(prices), "day_columns": len(dcols)}
print("ingested", round(time.time() - t0, 1), "s")

# ---------- 2. Clean ----------
# a day code d_N maps to the Nth calendar row; the last partial week is dropped for weekly facts
n_days = len(dcols)
n_weeks = n_days // 7
n_full_days = n_weeks * 7
assert (cal["d"].iloc[:n_days].values == np.array(dcols)).all(), "day codes do not line up with the calendar"
wk_ids = cal["wm_yr_wk"].iloc[:n_full_days:7].values
assert all(cal["wm_yr_wk"].iloc[i * 7:(i + 1) * 7].nunique() == 1 for i in range(n_weeks)), "weeks are not 7 contiguous days"
report["weeks_full"] = int(n_weeks)
report["days_dropped_partial_week"] = int(n_days - n_full_days)

# ---------- 3. Model: dimensions ----------
cal["date"] = pd.to_datetime(cal["date"])
dim_date = cal.assign(
    is_weekend=cal["weekday"].isin(["Saturday", "Sunday"]),
    has_event=cal["event_name_1"].notna(),
)[["d", "date", "wm_yr_wk", "weekday", "month", "year", "event_name_1", "event_type_1",
   "event_name_2", "event_type_2", "snap_CA", "snap_TX", "snap_WI", "is_weekend", "has_event"]]
dim_item = sales[["item_id", "dept_id", "cat_id"]].drop_duplicates().reset_index(drop=True)
dim_store = sales[["store_id", "state_id"]].drop_duplicates().reset_index(drop=True)
report["dims"] = {"items": len(dim_item), "stores": len(dim_store),
                  "item_store_pairs": len(sales), "categories": dim_item["cat_id"].nunique(),
                  "departments": dim_item["dept_id"].nunique()}

# ---------- 4. Derive: weekly units, weekly price, baseline price, discount depth ----------
U_daily = sales[dcols].to_numpy()
U_week = U_daily[:, :n_full_days].astype(np.int32).reshape(len(sales), n_weeks, 7).sum(axis=2)

row_ix = pd.MultiIndex.from_arrays([sales["item_id"].astype(str), sales["store_id"].astype(str)])
p_ix = pd.MultiIndex.from_arrays([prices["item_id"].astype(str), prices["store_id"].astype(str)])
rows = row_ix.get_indexer(p_ix)
cols = pd.Index(wk_ids).get_indexer(prices["wm_yr_wk"].values)
keep = (rows >= 0) & (cols >= 0)
P = np.full((len(sales), n_weeks), np.nan, dtype=np.float32)
P[rows[keep], cols[keep]] = prices["sell_price"].values[keep]
report["price_rows_matched"] = int(keep.sum())
report["price_rows_unmatched"] = int((~keep).sum())
del prices

baseline = np.nanmedian(P, axis=1)                     # each item-store's own median price
ratio = P / baseline[:, None]
depth = np.clip(1 - ratio, 0, None)                    # 0 when at or above baseline

fact = pd.DataFrame({
    "item_id": pd.Categorical.from_codes(np.repeat(sales["item_id"].cat.codes.values, n_weeks), sales["item_id"].cat.categories),
    "store_id": pd.Categorical.from_codes(np.repeat(sales["store_id"].cat.codes.values, n_weeks), sales["store_id"].cat.categories),
    "wm_yr_wk": np.tile(wk_ids, len(sales)),
    "units": U_week.ravel(),
    "price": P.ravel(),
    "baseline_price": np.repeat(baseline, n_weeks).astype(np.float32),
    "price_ratio": ratio.ravel().astype(np.float32),
    "discount_depth": depth.ravel().astype(np.float32),
})
cat_map = sales[["item_id", "store_id", "cat_id", "dept_id", "state_id"]]
fact["cat_id"] = pd.Categorical.from_codes(np.repeat(sales["cat_id"].cat.codes.values, n_weeks), sales["cat_id"].cat.categories)
fact["dept_id"] = pd.Categorical.from_codes(np.repeat(sales["dept_id"].cat.codes.values, n_weeks), sales["dept_id"].cat.categories)
fact["state_id"] = pd.Categorical.from_codes(np.repeat(sales["state_id"].cat.codes.values, n_weeks), sales["state_id"].cat.categories)

# daily category x store facts (small, used for event / weekday effects)
daily = (sales.groupby(["cat_id", "store_id"], observed=True)[dcols].sum().reset_index()
         .melt(id_vars=["cat_id", "store_id"], var_name="d", value_name="units"))
daily = daily.merge(cal[["d", "date"]], on="d").drop(columns="d")

# ---------- 5. Validate ----------
checks = {}
checks["weekly_units_equal_daily_units"] = bool(U_week.sum() == U_daily[:, :n_full_days].astype(np.int64).sum())
checks["fact_rows_equal_pairs_x_weeks"] = bool(len(fact) == len(sales) * n_weeks)
checks["no_duplicate_item_store_week"] = bool(not fact.duplicated(["item_id", "store_id", "wm_yr_wk"]).any())
checks["no_negative_units"] = bool((fact["units"] >= 0).all())
checks["no_nonpositive_prices"] = bool(np.nanmin(P) > 0)
checks["daily_table_units_equal_raw"] = bool(daily["units"].sum() == U_daily.astype(np.int64).sum())
priced = ~np.isnan(P)
report["priced_item_store_weeks"] = int(priced.sum())
report["share_weeks_without_price"] = round(float((~priced).mean()), 4)
report["units_in_weeks_without_price"] = int(U_week[~priced].sum())
report["share_zero_unit_item_store_weeks"] = round(float((U_week == 0).mean()), 4)
d = depth[priced]
report["discount_depth"] = {
    "share_ge_5pct": round(float((d >= .05).mean()), 4), "share_ge_10pct": round(float((d >= .10).mean()), 4),
    "share_ge_20pct": round(float((d >= .20).mean()), 4), "share_ge_30pct": round(float((d >= .30).mean()), 4),
    "max": round(float(d.max()), 3)}
report["checks"] = checks
assert all(checks.values()), f"validation failed: {checks}"

# ---------- 6. Write ----------
dim_date.to_parquet(f"{OUT}/dim_date.parquet", index=False)
dim_item.to_parquet(f"{OUT}/dim_item.parquet", index=False)
dim_store.to_parquet(f"{OUT}/dim_store.parquet", index=False)
fact.to_parquet(f"{OUT}/fact_item_store_week.parquet", index=False)
daily.to_parquet(f"{OUT}/fact_daily_category_store.parquet", index=False)
report["runtime_seconds"] = round(time.time() - t0, 1)
json.dump(report, open("docs/data_quality_report.json", "w"), indent=2)
print(json.dumps(report, indent=2))
