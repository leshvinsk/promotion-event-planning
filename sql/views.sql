-- Week 3 SQL layer (DuckDB syntax; portable to Databricks SQL with read_parquet -> a table name).
-- price bins use price relative to each item-store's own median price.

CREATE OR REPLACE VIEW v_fact AS
SELECT *,
  CASE WHEN price IS NULL THEN NULL
       WHEN price_ratio > 1.03 THEN '1 above normal'
       WHEN price_ratio >= 0.97 THEN '2 regular'
       WHEN price_ratio >= 0.90 THEN '3 up to 10% off'
       WHEN price_ratio >= 0.80 THEN '4 10 to 20% off'
       ELSE '5 over 20% off' END AS price_bin
FROM read_parquet('data/processed/fact_item_store_week.parquet');

-- Each item-store's average units in regular-priced weeks (the naive baseline).
CREATE OR REPLACE VIEW v_regular AS
SELECT item_id, store_id, AVG(units) AS regular_units, COUNT(*) AS regular_weeks
FROM v_fact WHERE price_bin = '2 regular'
GROUP BY 1, 2 HAVING COUNT(*) >= 8;

-- Category x week totals.
CREATE OR REPLACE VIEW v_category_week AS
SELECT cat_id, wm_yr_wk, SUM(units) AS units, SUM(units * price) AS revenue,
       AVG(discount_depth) FILTER (WHERE price IS NOT NULL) AS avg_discount_depth
FROM v_fact GROUP BY 1, 2;

-- Demand response: units in each price bin relative to the item-store's regular-week average.
CREATE OR REPLACE VIEW v_price_response AS
SELECT f.cat_id, f.price_bin, COUNT(*) AS item_store_weeks,
       SUM(f.units) / SUM(r.regular_units) AS units_vs_regular
FROM v_fact f JOIN v_regular r USING (item_id, store_id)
WHERE f.price IS NOT NULL
GROUP BY 1, 2;

-- Descriptive payback of discounted weeks (not a causal estimate; margins are placeholders).
CREATE OR REPLACE VIEW v_payback AS
SELECT f.cat_id, f.price_bin,
       COUNT(*) AS item_store_weeks,
       SUM(r.regular_units) AS baseline_units,
       SUM(f.units) AS actual_units,
       SUM((f.units - r.regular_units) * (f.price - f.baseline_price * (1 - m.gross_margin))) AS incremental_margin,
       SUM(r.regular_units * (f.baseline_price - f.price)) AS margin_giveaway
FROM v_fact f
JOIN v_regular r USING (item_id, store_id)
JOIN margins m USING (cat_id)
WHERE f.price IS NOT NULL AND f.price_bin IN ('3 up to 10% off', '4 10 to 20% off', '5 over 20% off')
GROUP BY 1, 2;
