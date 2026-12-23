# Databricks notebook source
# MAGIC %md
# MAGIC # 03 Analytics tables (week 3)
# MAGIC
# MAGIC Builds small summary tables in the `analytics` schema from the `core` tables. Power BI imports these,
# MAGIC never the 8.4M-row fact table. The logic mirrors `sql/views.sql` and `analysis/week3_descriptive.py`,
# MAGIC which were run locally on the same files. The last cell checks the results against that local run.
# MAGIC
# MAGIC **Run after** `02_clean_core`. Margins are PLACEHOLDERS (see `config/assumptions.json`).

# COMMAND ----------

import pandas as pd

CATALOG = "workspace"
CORE = f"{CATALOG}.core"
AN = f"{CATALOG}.analytics."                     # table prefix, includes the trailing dot
FACT_SRC = f"{CORE}.fact_item_store_week"

# Placeholder gross margins. Keep in sync with config/assumptions.json.
MARGINS = {"FOODS": 0.25, "HOUSEHOLD": 0.35, "HOBBIES": 0.40}
SENSITIVITY_MARGINS = [0.15, 0.25, 0.35, 0.45, 0.60]

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.analytics")
print("analytics schema ready")

# COMMAND ----------

# SQL definitions (one cell, so they can be reviewed together)
DEPTH_BINS = """CASE WHEN price IS NULL THEN NULL
       WHEN price_ratio > 1.03 THEN '1 above normal'
       WHEN price_ratio >= 0.97 THEN '2 regular'
       WHEN price_ratio >= 0.90 THEN '3 up to 10% off'
       WHEN price_ratio >= 0.80 THEN '4 10 to 20% off'
       ELSE '5 over 20% off' END"""

STATEMENTS = [
    ("fact_binned", f"""CREATE OR REPLACE TEMP VIEW fact_binned AS
        SELECT *, {DEPTH_BINS} AS price_bin FROM {FACT_SRC}"""),

    ("regular_base", """CREATE OR REPLACE TEMP VIEW regular_base AS
        SELECT item_id, store_id, AVG(units) AS regular_units, COUNT(*) AS regular_weeks
        FROM fact_binned WHERE price_bin = '2 regular'
        GROUP BY item_id, store_id HAVING COUNT(*) >= 8"""),

    ("category_week", f"""CREATE OR REPLACE TABLE {AN}category_week AS
        SELECT cat_id, wm_yr_wk, SUM(units) AS units, SUM(units * price) AS revenue,
               AVG(discount_depth) AS avg_discount_depth
        FROM fact_binned GROUP BY cat_id, wm_yr_wk"""),

    ("price_response", f"""CREATE OR REPLACE TABLE {AN}price_response AS
        SELECT f.cat_id, f.price_bin, COUNT(*) AS item_store_weeks,
               SUM(f.units) / SUM(r.regular_units) AS units_vs_regular
        FROM fact_binned f JOIN regular_base r USING (item_id, store_id)
        WHERE f.price IS NOT NULL
        GROUP BY f.cat_id, f.price_bin"""),

    ("payback", f"""CREATE OR REPLACE TABLE {AN}payback AS
        SELECT f.cat_id, f.price_bin,
               COUNT(*) AS item_store_weeks,
               SUM(r.regular_units) AS baseline_units,
               SUM(f.units) AS actual_units,
               SUM((f.units - r.regular_units) * (f.price - f.baseline_price * (1 - m.gross_margin))) AS incremental_margin,
               SUM(r.regular_units * (f.baseline_price - f.price)) AS margin_giveaway,
               SUM((f.units - r.regular_units) * (f.price - f.baseline_price * (1 - m.gross_margin)))
                 / SUM(r.regular_units * (f.baseline_price - f.price)) AS payback_ratio
        FROM fact_binned f
        JOIN regular_base r USING (item_id, store_id)
        JOIN {AN}assumption_margins m USING (cat_id)
        WHERE f.price IS NOT NULL
          AND f.price_bin IN ('3 up to 10% off', '4 10 to 20% off', '5 over 20% off')
        GROUP BY f.cat_id, f.price_bin"""),

    # within item-store log-log elasticity by category (fixed effects via demeaning)
    ("elasticity", f"""CREATE OR REPLACE TABLE {AN}elasticity AS
        WITH d AS (
            SELECT item_id, store_id, cat_id, LN(1 + units) AS y, LN(price_ratio) AS x
            FROM fact_binned WHERE price IS NOT NULL),
        m AS (
            SELECT cat_id,
                   y - AVG(y) OVER (PARTITION BY item_id, store_id) AS yd,
                   x - AVG(x) OVER (PARTITION BY item_id, store_id) AS xd
            FROM d)
        SELECT cat_id,
               SUM(xd * yd) / SUM(xd * xd) AS elasticity,
               SQRT((SUM(yd * yd) - POWER(SUM(xd * yd), 2) / SUM(xd * xd)) / (COUNT(*) - 1) / SUM(xd * xd)) AS std_err,
               COUNT(*) AS n
        FROM m GROUP BY cat_id"""),
]

# Sums needed for the margin sensitivity (the grid itself is computed in pandas)
SENS_SQL = """SELECT f.cat_id, f.price_bin,
       SUM((f.units - r.regular_units) * f.price) AS s1,
       SUM((f.units - r.regular_units) * f.baseline_price) AS s2,
       SUM(r.regular_units * (f.baseline_price - f.price)) AS g,
       SUM(f.units) / SUM(r.regular_units) AS lift
FROM fact_binned f JOIN regular_base r USING (item_id, store_id)
WHERE f.price IS NOT NULL AND f.price_bin IN ('3 up to 10% off', '4 10 to 20% off', '5 over 20% off')
GROUP BY f.cat_id, f.price_bin ORDER BY f.cat_id, f.price_bin"""


def sensitivity_table(s):
    """payback(gm) = (S1 - (1-gm) * S2) / G ; break-even margin solves payback = 1."""
    rows = []
    for _, r in s.iterrows():
        row = {"cat_id": r["cat_id"], "price_bin": r["price_bin"], "lift": round(float(r["lift"]), 3)}
        for gm in SENSITIVITY_MARGINS:
            row[f"payback_at_{int(gm * 100)}pct"] = round((r["s1"] - (1 - gm) * r["s2"]) / r["g"], 2)
        be = 1 - (r["s1"] - r["g"]) / r["s2"]
        row["breakeven_margin"] = round(float(be), 2) if 0 < be <= 1 else None   # blank = no margin up to 100% makes it pay back
        rows.append(row)
    return pd.DataFrame(rows)


def calendar_effects(daily, dd, store_state):
    """Weekday index, event effects and SNAP effects from daily category-store units."""
    tot = daily.groupby("date", as_index=False)["units"].sum().merge(dd[["date", "weekday", "event_name_1"]], on="date")
    tot = tot[tot["units"] > 1000].sort_values("date")           # drops the zero-sales Christmas days
    tot["base"] = tot["units"].rolling(15, center=True, min_periods=8).median()
    tot["rel"] = tot["units"] / tot["base"]
    wd = tot.groupby("weekday")["units"].mean()
    wd = (wd / wd.mean()).round(3).rename("weekday_index").reset_index()
    ev = (tot[tot["event_name_1"].notna()].groupby("event_name_1")["rel"].agg(["mean", "count"]).round(3)
          .sort_values("mean", ascending=False).reset_index()
          .rename(columns={"event_name_1": "event_name", "mean": "relative_demand", "count": "n_days"}))
    foods = (daily[daily["cat_id"] == "FOODS"]
             .merge(dd[["date", "snap_CA", "snap_TX", "snap_WI"]], on="date")
             .merge(store_state, on="store_id"))
    rows = []
    for st in ["CA", "TX", "WI"]:
        s = foods[foods["state_id"] == st].groupby("date").agg(u=("units", "sum"), f=(f"snap_{st}", "first"))
        rows.append({"state_id": st, "snap_day_vs_other_foods": s[s["f"] == 1]["u"].mean() / s[s["f"] == 0]["u"].mean()})
    return wd, ev, pd.DataFrame(rows).round(3)

# COMMAND ----------

# Build the tables
margins_df = pd.DataFrame({"cat_id": list(MARGINS), "gross_margin": list(MARGINS.values())})
(spark.createDataFrame(margins_df).write.mode("overwrite").option("overwriteSchema", "true")
      .saveAsTable(f"{AN}assumption_margins"))

for name, sql in STATEMENTS:
    spark.sql(sql)
    print("done:", name)

sens = sensitivity_table(spark.sql(SENS_SQL).toPandas())
(spark.createDataFrame(sens).write.mode("overwrite").option("overwriteSchema", "true")
      .saveAsTable(f"{AN}payback_margin_sensitivity"))
print("done: payback_margin_sensitivity")

daily = spark.table(f"{CORE}.fact_daily_category_store").toPandas()
dd = spark.table(f"{CORE}.dim_date").toPandas()
store_state = spark.table(f"{CORE}.dim_store").toPandas()
wd, ev, snap = calendar_effects(daily, dd, store_state)
for name, pdf in [("weekday_index", wd), ("event_effects", ev), ("snap_effect_foods", snap)]:
    (spark.createDataFrame(pdf).write.mode("overwrite").option("overwriteSchema", "true")
          .saveAsTable(f"{AN}{name}"))
    print("done:", name)

# COMMAND ----------

# Validate against the local run (values from reports/*.csv)
EXPECTED_ELASTICITY = {"FOODS": -0.745, "HOBBIES": -0.516, "HOUSEHOLD": -0.405}
EXPECTED_PAYBACK = {
    ("FOODS", "3 up to 10% off"): 0.439, ("FOODS", "4 10 to 20% off"): 0.233, ("FOODS", "5 over 20% off"): 0.030,
    ("HOBBIES", "3 up to 10% off"): 0.660, ("HOBBIES", "4 10 to 20% off"): 0.130, ("HOBBIES", "5 over 20% off"): 0.174,
    ("HOUSEHOLD", "3 up to 10% off"): 0.965, ("HOUSEHOLD", "4 10 to 20% off"): 0.127, ("HOUSEHOLD", "5 over 20% off"): 0.031,
}
EXPECTED_LIFT = {("FOODS", "4 10 to 20% off"): 1.328, ("HOUSEHOLD", "3 up to 10% off"): 1.171}

checks = {}
el = spark.table(f"{AN}elasticity").toPandas().set_index("cat_id")["elasticity"]
checks["elasticity matches local run"] = all(abs(el[c] - v) < 0.005 for c, v in EXPECTED_ELASTICITY.items())

pb = spark.table(f"{AN}payback").toPandas().set_index(["cat_id", "price_bin"])["payback_ratio"]
checks["payback ratios match local run"] = all(abs(pb[k] - v) < 0.01 for k, v in EXPECTED_PAYBACK.items())

pr = spark.table(f"{AN}price_response").toPandas().set_index(["cat_id", "price_bin"])["units_vs_regular"]
checks["price response matches local run"] = all(abs(pr[k] - v) < 0.005 for k, v in EXPECTED_LIFT.items())

wdx = wd.set_index("weekday")["weekday_index"]
checks["weekend about 20% above average"] = abs(wdx["Saturday"] - 1.207) < 0.01 and abs(wdx["Sunday"] - 1.199) < 0.01
evx = ev.set_index("event_name")["relative_demand"]
checks["Thanksgiving and Super Bowl effects match"] = abs(evx["Thanksgiving"] - 0.682) < 0.01 and abs(evx["SuperBowl"] - 1.230) < 0.01
sn = snap.set_index("state_id")["snap_day_vs_other_foods"]
checks["SNAP effect matches"] = abs(sn["WI"] - 1.300) < 0.01 and abs(sn["CA"] - 1.102) < 0.01

for name, ok in checks.items():
    print(("PASS  " if ok else "FAIL  ") + name)
assert all(checks.values()), "one or more checks failed, see the list above"

# COMMAND ----------

display(spark.table(f"{AN}payback").orderBy("cat_id", "price_bin"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Done when
# MAGIC Every check says PASS. The tables to import into Power BI are all in `workspace.analytics`:
# MAGIC `category_week`, `price_response`, `payback`, `payback_margin_sensitivity`, `elasticity`,
# MAGIC `weekday_index`, `event_effects`, `snap_effect_foods`. Do not import anything from `core`.
