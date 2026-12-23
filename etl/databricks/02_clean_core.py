# Databricks notebook source
# MAGIC %md
# MAGIC # 02 Clean and build the core tables
# MAGIC
# MAGIC Reads the raw M5 tables and builds the `core` schema:
# MAGIC `dim_date`, `dim_item`, `dim_store`, `fact_item_store_week`, `fact_daily_category_store`.
# MAGIC It mirrors `etl/clean_core.py`, which was run and validated locally on the same files.
# MAGIC
# MAGIC **Run after** `01_ingest_m5`. Run the cells in order. The weekly fact table is the slow step.
# MAGIC
# MAGIC Rules (also in the PRD):
# MAGIC - A day code `d_N` is the Nth calendar row. The last partial week (2 days) is dropped from weekly facts.
# MAGIC - A missing price means the item was not sold that week. It stays null and is never filled.
# MAGIC - Baseline price = each item-store's median price over the 277 full weeks.
# MAGIC - Discount depth = 1 minus (price / baseline), floored at 0.

# COMMAND ----------

from pyspark.sql import functions as F

CATALOG = "workspace"   # same as notebook 01
RAW = f"{CATALOG}.raw"
CORE = f"{CATALOG}.core"

ID_COLS = ["id", "item_id", "dept_id", "cat_id", "store_id", "state_id"]

# Values checked in the local run on the same files
EXPECTED_WEEKS = 277
EXPECTED_ITEM_STORE_PAIRS = 30490
EXPECTED_PRICED_WEEKS = 6_688_671

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Dimensions

# COMMAND ----------

cal = spark.table(f"{RAW}.m5_calendar")
sales = spark.table(f"{RAW}.m5_sales_train_evaluation")

dim_date = cal.select(
    "d", "date", "wm_yr_wk", "weekday", "month", "year",
    "event_name_1", "event_type_1", "event_name_2", "event_type_2",
    "snap_CA", "snap_TX", "snap_WI",
    F.col("weekday").isin("Saturday", "Sunday").alias("is_weekend"),
    F.col("event_name_1").isNotNull().alias("has_event"),
)
dim_date.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CORE}.dim_date")

dim_item = sales.select("item_id", "dept_id", "cat_id").distinct()
dim_item.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CORE}.dim_item")

dim_store = sales.select("store_id", "state_id").distinct()
dim_store.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CORE}.dim_store")

print("dim_item rows:", spark.table(f"{CORE}.dim_item").count(), "(expected 3,049)")
print("dim_store rows:", spark.table(f"{CORE}.dim_store").count(), "(expected 10)")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Weekly units (wide to long)
# MAGIC Each day column is `d_1` ... `d_1941`. Seven days make one week, so each week is the sum of seven columns.

# COMMAND ----------

day_cols = [c for c in sales.columns if c.startswith("d_")]
n_days = len(day_cols)
n_weeks = n_days // 7
n_full_days = n_weeks * 7
assert n_days == 1941, f"expected 1941 day columns, found {n_days}"
assert n_weeks == EXPECTED_WEEKS, f"expected {EXPECTED_WEEKS} full weeks, found {n_weeks}"

# The calendar maps each day to its week id (wm_yr_wk). Check weeks really are 7 contiguous days.
cal_pd = cal.select("d", "wm_yr_wk").toPandas()
cal_pd["n"] = cal_pd["d"].str.replace("d_", "", regex=False).astype(int)
cal_pd = cal_pd.sort_values("n").reset_index(drop=True)
week_ids = []
for i in range(n_weeks):
    block = cal_pd.iloc[i * 7:(i + 1) * 7]
    assert block["wm_yr_wk"].nunique() == 1, f"week block {i} is not one week"
    assert list(block["d"]) == day_cols[i * 7:(i + 1) * 7], f"week block {i} does not line up with the sales columns"
    week_ids.append(int(block["wm_yr_wk"].iloc[0]))

week_sums = [
    "(" + " + ".join(day_cols[i * 7:(i + 1) * 7]) + f") AS w_{week_ids[i]}"
    for i in range(n_weeks)
]
weekly_wide = sales.selectExpr(*ID_COLS[1:], *week_sums)   # drops the combined id column

stack_pairs = ", ".join(f"'{w}', w_{w}" for w in week_ids)
weekly_long = (
    weekly_wide
    .selectExpr("item_id", "store_id", "cat_id", "dept_id", "state_id",
                f"stack({n_weeks}, {stack_pairs}) AS (wm_yr_wk_text, units)")
    .withColumn("wm_yr_wk", F.col("wm_yr_wk_text").cast("int"))
    .drop("wm_yr_wk_text")
)
print("weeks:", n_weeks, "| first week id:", week_ids[0], "| last week id:", week_ids[-1])

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Prices, baseline price and discount depth

# COMMAND ----------

prices = spark.table(f"{RAW}.m5_sell_prices").filter(F.col("wm_yr_wk").isin(week_ids))

# Exact median per item-store, using the 277 full weeks only (same as the local run)
baseline = (
    prices.groupBy("item_id", "store_id")
    .agg(F.expr("percentile(sell_price, 0.5)").alias("baseline_price"))
)

fact = (
    weekly_long
    .join(prices.select("item_id", "store_id", "wm_yr_wk", F.col("sell_price").alias("price")),
          ["item_id", "store_id", "wm_yr_wk"], "left")
    .join(baseline, ["item_id", "store_id"], "left")
    .withColumn("price_ratio", F.col("price") / F.col("baseline_price"))
    .withColumn(
        "discount_depth",
        F.when(F.col("price").isNotNull(), F.greatest(F.lit(0.0), F.lit(1.0) - F.col("price_ratio"))),
    )
    .select("item_id", "store_id", "cat_id", "dept_id", "state_id", "wm_yr_wk",
            "units", "price", "baseline_price", "price_ratio", "discount_depth")
)
(fact.write.mode("overwrite").option("overwriteSchema", "true")
     .saveAsTable(f"{CORE}.fact_item_store_week"))
print("fact_item_store_week written")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Daily units by category and store
# MAGIC Used later for event, weekday and SNAP effects. Only 30 groups, so the wide result is small.

# COMMAND ----------

agg_exprs = [F.sum(c).alias(c) for c in day_cols]
daily_wide = sales.groupBy("cat_id", "store_id").agg(*agg_exprs).toPandas()
daily_long = daily_wide.melt(id_vars=["cat_id", "store_id"], var_name="d", value_name="units")
daily = (
    spark.createDataFrame(daily_long)
    .join(cal.select("d", "date"), "d")
    .select("cat_id", "store_id", "date", F.col("units").cast("long").alias("units"))
)
daily.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CORE}.fact_daily_category_store")
print("fact_daily_category_store written")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Validate
# MAGIC Nothing is skipped. If an assertion fails, send me the message and do not change the expected values.

# COMMAND ----------

f = spark.table(f"{CORE}.fact_item_store_week")
checks = {}

n_rows = f.count()
checks["rows = pairs x weeks"] = (n_rows == EXPECTED_ITEM_STORE_PAIRS * EXPECTED_WEEKS)
print(f"fact rows: {n_rows:,} (expected {EXPECTED_ITEM_STORE_PAIRS * EXPECTED_WEEKS:,})")

dupes = f.groupBy("item_id", "store_id", "wm_yr_wk").count().filter("count > 1").count()
checks["no duplicate item-store-week"] = (dupes == 0)
print("duplicate keys:", dupes)

checks["no negative units"] = (f.filter("units < 0").count() == 0)
checks["no non-positive prices"] = (f.filter("price <= 0").count() == 0)

# weekly units must equal the raw daily units over the same 1,939 days
weekly_total = f.agg(F.sum("units")).first()[0]
raw_total = sales.select(sum(F.col(c) for c in day_cols[:n_full_days]).alias("t")).agg(F.sum("t")).first()[0]
checks["weekly units = raw daily units"] = (weekly_total == raw_total)
print(f"weekly units {weekly_total:,} | raw daily units {raw_total:,}")

priced = f.filter(F.col("price").isNotNull()).count()
checks["priced item-store-weeks match local run"] = (priced == EXPECTED_PRICED_WEEKS)
print(f"priced item-store-weeks: {priced:,} (expected {EXPECTED_PRICED_WEEKS:,})")

units_no_price = f.filter(F.col("price").isNull()).agg(F.sum("units")).first()[0]
checks["no units sold in weeks without a price"] = (units_no_price == 0)
print("units in weeks without a price:", units_no_price)

daily_total = spark.table(f"{CORE}.fact_daily_category_store").agg(F.sum("units")).first()[0]
raw_all = sales.select(sum(F.col(c) for c in day_cols).alias("t")).agg(F.sum("t")).first()[0]
checks["daily table units = raw units"] = (daily_total == raw_all)

print()
for name, ok in checks.items():
    print(("PASS  " if ok else "FAIL  ") + name)
assert all(checks.values()), "one or more checks failed, see the list above"

# COMMAND ----------

# MAGIC %md
# MAGIC ## 6. Compare with the local run
# MAGIC Local results: 3.93% of priced weeks at least 10% below baseline, 0.83% at least 20% below, 0.24% at least 30% below.

# COMMAND ----------

depth = (
    f.filter(F.col("price").isNotNull())
    .agg(
        F.avg((F.col("discount_depth") >= 0.10).cast("double")).alias("share_ge_10pct"),
        F.avg((F.col("discount_depth") >= 0.20).cast("double")).alias("share_ge_20pct"),
        F.avg((F.col("discount_depth") >= 0.30).cast("double")).alias("share_ge_30pct"),
    )
)
display(depth)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Done when
# MAGIC Every check above says PASS and the discount shares match the local run (about 3.9%, 0.8% and 0.2%).
# MAGIC
# MAGIC **Next:** week 3 SQL views on Databricks, then the Power BI report. Import small summary views, not the 6.8M-row price table.
