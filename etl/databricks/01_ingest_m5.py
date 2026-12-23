# Databricks notebook source
# MAGIC %md
# MAGIC # 01 Ingest M5 (raw layer)
# MAGIC
# MAGIC Loads the three M5 files into raw Delta tables, unchanged, and checks the row counts.
# MAGIC
# MAGIC **Before running**
# MAGIC 1. In Catalog Explorer, note your catalog name. Free Edition workspaces usually have one called `workspace`; change `CATALOG` below if yours differs.
# MAGIC 2. Run the first two cells once. They create the schemas and the volume.
# MAGIC 3. Upload `calendar.csv`, `sales_train_evaluation.csv` and `sell_prices.csv` into the volume (Catalog Explorer, open the volume, Upload to this volume).
# MAGIC 4. Run the rest.
# MAGIC
# MAGIC `sales_train_validation.csv` is a subset of the evaluation file, and `sample_submission.csv` is not needed.

# COMMAND ----------

# Config: change CATALOG if yours is named differently
CATALOG = "workspace"
RAW_SCHEMA = "raw"
VOLUME = "m5_files"
VOLUME_PATH = f"/Volumes/{CATALOG}/{RAW_SCHEMA}/{VOLUME}"

# Expected shapes, checked on the M5 files
EXPECTED_CALENDAR_ROWS = 1969
EXPECTED_SALES_ROWS = 30490
N_DAY_COLUMNS = 1941  # d_1 ... d_1941 in sales_train_evaluation

# COMMAND ----------

# Create the schemas and the volume (safe to re-run)
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{RAW_SCHEMA}")
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.core")
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.sim")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {CATALOG}.{RAW_SCHEMA}.{VOLUME}")
print("Schemas and volume are ready.")
print("Upload the three CSV files to:", VOLUME_PATH)

# COMMAND ----------

# Check that the files were uploaded
present = {f.name for f in dbutils.fs.ls(VOLUME_PATH)}
needed = {"calendar.csv", "sales_train_evaluation.csv", "sell_prices.csv"}
missing = needed - present
assert not missing, f"Missing files in {VOLUME_PATH}: {sorted(missing)}"
print("All three files found.")

# COMMAND ----------

from pyspark.sql.types import StructType, StructField, StringType, IntegerType


def save_raw(df, name):
    """Write a dataframe to a raw Delta table, replacing any earlier run."""
    table = f"{CATALOG}.{RAW_SCHEMA}.m5_{name}"
    df.write.mode("overwrite").format("delta").option("overwriteSchema", "true").saveAsTable(table)
    return table


# calendar: small, so let Spark infer the types
calendar = (
    spark.read.option("header", True).option("inferSchema", True)
    .csv(f"{VOLUME_PATH}/calendar.csv")
)
t_calendar = save_raw(calendar, "calendar")

# sell_prices: let Spark infer the types
sell_prices = (
    spark.read.option("header", True).option("inferSchema", True)
    .csv(f"{VOLUME_PATH}/sell_prices.csv")
)
t_prices = save_raw(sell_prices, "sell_prices")

# sales: 1,947 columns, so give an explicit schema instead of scanning the file to infer one
id_cols = ["id", "item_id", "dept_id", "cat_id", "store_id", "state_id"]
sales_schema = StructType(
    [StructField(c, StringType(), True) for c in id_cols]
    + [StructField(f"d_{i}", IntegerType(), True) for i in range(1, N_DAY_COLUMNS + 1)]
)
sales = (
    spark.read.option("header", True).schema(sales_schema)
    .csv(f"{VOLUME_PATH}/sales_train_evaluation.csv")
)
t_sales = save_raw(sales, "sales_train_evaluation")

print("Written:", t_calendar, t_prices, t_sales, sep="\n")

# COMMAND ----------

# Validate the raw tables
calendar_n = spark.table(t_calendar).count()
sales_n = spark.table(t_sales).count()
prices_n = spark.table(t_prices).count()
sales_cols = len(spark.table(t_sales).columns)

print(f"calendar rows:   {calendar_n:,} (expected {EXPECTED_CALENDAR_ROWS:,})")
print(f"sales rows:      {sales_n:,} (expected {EXPECTED_SALES_ROWS:,})")
print(f"sales columns:   {sales_cols:,} (expected {len(id_cols) + N_DAY_COLUMNS:,})")
print(f"sell_prices rows: {prices_n:,}")

assert calendar_n == EXPECTED_CALENDAR_ROWS, "calendar row count differs from the M5 file"
assert sales_n == EXPECTED_SALES_ROWS, "sales row count differs from the M5 file"
assert sales_cols == len(id_cols) + N_DAY_COLUMNS, "sales column count differs from the M5 file"

# COMMAND ----------

# A few sanity checks to record in the data quality report
from pyspark.sql import functions as F

cal = spark.table(t_calendar)
print("calendar date range:")
cal.select(F.min("date").alias("first_day"), F.max("date").alias("last_day")).show()

px = spark.table(t_prices)
print("sell_prices null prices:", px.filter(F.col("sell_price").isNull()).count())
print("sell_prices distinct stores / items:")
px.select(F.countDistinct("store_id").alias("stores"), F.countDistinct("item_id").alias("items")).show()

# COMMAND ----------

# MAGIC %md
# MAGIC ## Done when
# MAGIC The three raw tables exist, the assertions above pass, and you have copied the row counts into the data quality report.
# MAGIC
# MAGIC **Next (week 2):** the clean step. Convert day codes to dates, reshape sales from wide to long, and build the `core` tables.
