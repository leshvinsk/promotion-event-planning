"""Week 3: how sensitive is discount payback to the (placeholder) gross margin?
payback(gm) = (S1 - (1-gm)*S2) / G   where, over discounted item-store-weeks:
  S1 = sum((units - regular_units) * price), S2 = sum((units - regular_units) * baseline_price),
  G  = sum(regular_units * (baseline_price - price))   (margin given away on sales that would have happened anyway)
Break-even gross margin solves payback = 1."""
import duckdb, pandas as pd
con = duckdb.connect(); con.execute("SET threads=1; SET memory_limit='2.5GB';")
con.register("margins", pd.DataFrame({"cat_id": ["FOODS","HOUSEHOLD","HOBBIES"], "gross_margin": [0.25,0.35,0.40]}))  # only needed so the views load
con.execute(open("sql/views.sql").read())
s = con.execute("""
SELECT f.cat_id, f.price_bin,
       SUM((f.units - r.regular_units) * f.price) AS s1,
       SUM((f.units - r.regular_units) * f.baseline_price) AS s2,
       SUM(r.regular_units * (f.baseline_price - f.price)) AS g,
       SUM(f.units) / SUM(r.regular_units) AS lift
FROM v_fact f JOIN v_regular r USING (item_id, store_id)
WHERE f.price IS NOT NULL AND f.price_bin IN ('3 up to 10% off','4 10 to 20% off','5 over 20% off')
GROUP BY 1, 2 ORDER BY 1, 2""").df()
rows = []
for _, r in s.iterrows():
    row = {"cat_id": r.cat_id, "price_bin": r.price_bin, "lift": round(r.lift, 3)}
    for gm in [0.15, 0.25, 0.35, 0.45, 0.60]:
        row[f"payback@{int(gm*100)}%"] = round((r.s1 - (1 - gm) * r.s2) / r.g, 2)
    be = 1 - (r.s1 - r.g) / r.s2
    row["breakeven_margin"] = round(be, 2) if 0 < be < 1.5 else ("never" if be >= 1.5 else "always")
    rows.append(row)
out = pd.DataFrame(rows); out.to_csv("reports/payback_margin_sensitivity.csv", index=False)
pd.set_option("display.width", 200); print(out.to_string(index=False))
