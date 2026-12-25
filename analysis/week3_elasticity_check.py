"""Check the log(1+units) elasticity against (a) revenue by price band and (b) a Poisson fixed-effects estimate."""
import duckdb, numpy as np, pandas as pd
con = duckdb.connect(); con.execute("SET threads=1; SET memory_limit='2.5GB';")
con.register("margins", pd.DataFrame({"cat_id": ["FOODS","HOUSEHOLD","HOBBIES"], "gross_margin": [0.25,0.35,0.40]}))
con.execute(open("sql/views.sql").read())
print(con.execute("""
SELECT f.cat_id, f.price_bin,
       1 - SUM(r.regular_units*f.price)/SUM(r.regular_units*f.baseline_price) AS avg_price_cut,
       SUM(f.units)/SUM(r.regular_units) - 1 AS unit_change,
       SUM(f.units*f.price)/SUM(r.regular_units*f.baseline_price) - 1 AS revenue_change
FROM v_fact f JOIN v_regular r USING (item_id, store_id)
WHERE f.price_bin IN ('3 up to 10% off','4 10 to 20% off','5 over 20% off') GROUP BY 1,2 ORDER BY 1,2""").df().round(3).to_string(index=False))

d = con.execute("SELECT item_id, store_id, cat_id, units, price_ratio FROM v_fact WHERE price IS NOT NULL").df()
for cat, s in d.groupby("cat_id", observed=True):
    g = s.groupby(["item_id","store_id"], observed=True).ngroup().to_numpy()
    u = s["units"].to_numpy(float); x = np.log(s["price_ratio"].to_numpy(float))
    U = np.bincount(g, u); b = 0.0
    for _ in range(30):                       # Newton steps on the concentrated Poisson likelihood
        e = np.exp(b*x); S0 = np.bincount(g, e); S1 = np.bincount(g, e*x); S2 = np.bincount(g, e*x*x)
        m = S1/S0
        score = (u*x).sum() - (U*m).sum(); info = (U*(S2/S0 - m*m)).sum()
        step = score/info; b += step
        if abs(step) < 1e-8: break
    print(f"{cat:10s} Poisson FE elasticity = {b:.2f}")
