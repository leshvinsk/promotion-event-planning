"""Week 3: run the SQL views and produce the descriptive findings (tables + charts)."""
import json, duckdb, numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

cfg = json.load(open("config/assumptions.json"))
con = duckdb.connect()
con.execute("SET threads=1; SET memory_limit='2.5GB';")
margins = pd.DataFrame({"cat_id": list(cfg["gross_margin"]), "gross_margin": list(cfg["gross_margin"].values())})
con.register("margins", margins)
con.execute(open("sql/views.sql").read())

resp = con.execute("SELECT * FROM v_price_response ORDER BY 1, 2").df()
pay = con.execute("SELECT *, incremental_margin / margin_giveaway AS payback_ratio, incremental_margin - margin_giveaway AS net_profit_change FROM v_payback ORDER BY 1, 2").df()
resp.to_csv("reports/price_response_by_category.csv", index=False)
pay.to_csv("reports/payback_by_category_bin.csv", index=False)
print("== units vs regular week, by category and price bin ==")
print(resp.pivot(index="price_bin", columns="cat_id", values="units_vs_regular").round(3))
print("\n== descriptive payback ratio (incremental margin / margin giveaway) ==")
print(pay.pivot(index="price_bin", columns="cat_id", values="payback_ratio").round(2))
print("\n== net profit change per 1000 item-store-weeks, USD (placeholder margins) ==")
pay["net_per_1000"] = pay["net_profit_change"] / pay["item_store_weeks"] * 1000
print(pay.pivot(index="price_bin", columns="cat_id", values="net_per_1000").round(1))
print("\n== item-store-weeks per cell ==")
print(pay.pivot(index="price_bin", columns="cat_id", values="item_store_weeks"))

# ---- within item-store elasticity by category (log-log, fixed effects) ----
d = con.execute("""SELECT item_id, store_id, cat_id, units, price_ratio FROM v_fact WHERE price IS NOT NULL""").df()
d["y"] = np.log1p(d["units"]); d["x"] = np.log(d["price_ratio"].astype("float64"))
g = d.groupby(["item_id", "store_id"], observed=True)
d["y"] -= g["y"].transform("mean"); d["x"] -= g["x"].transform("mean")
el = []
for c, s in d.groupby("cat_id", observed=True):
    b = (s.x * s.y).sum() / (s.x ** 2).sum(); res = s.y - b * s.x
    se = np.sqrt((res ** 2).sum() / (len(s) - 1) / (s.x ** 2).sum())
    el.append({"cat_id": c, "elasticity": b, "std_err": se, "n": len(s)})
el = pd.DataFrame(el); el.to_csv("reports/elasticity_by_category.csv", index=False)
print("\n== elasticity ==\n", el.round(3).to_string(index=False)); del d

# ---- calendar effects on daily totals ----
daily = pd.read_parquet("data/processed/fact_daily_category_store.parquet")
dd = pd.read_parquet("data/processed/dim_date.parquet")
tot = daily.groupby("date", as_index=False)["units"].sum().merge(dd, on="date")
tot = tot[tot["units"] > 1000].sort_values("date")      # drops the zero-sales Christmas days
tot["base"] = tot["units"].rolling(15, center=True, min_periods=8).median()
tot["rel"] = tot["units"] / tot["base"]
wd = tot.groupby("weekday")["units"].mean(); wd = (wd / wd.mean()).round(3)
ev = (tot[tot["event_name_1"].notna()].groupby("event_name_1")["rel"].agg(["mean", "count"]).round(3)
      .sort_values("mean", ascending=False))
ev.to_csv("reports/event_effects.csv"); wd.to_csv("reports/weekday_index.csv")
print("\n== weekday index ==\n", wd.sort_values(ascending=False).to_string())
print("\n== events (rel to 15-day local median) ==\n", pd.concat([ev.head(5), ev.tail(5)]).to_string())
# SNAP on foods by state
dc = daily[daily.cat_id == "FOODS"].merge(con.execute("SELECT 1").df().assign(k=1).iloc[:0].assign(date=pd.NaT) if False else dd[["date","snap_CA","snap_TX","snap_WI"]], on="date")
store_state = pd.read_parquet("data/processed/dim_store.parquet")
dc = dc.merge(store_state, on="store_id")
snap = []
for st in ["CA", "TX", "WI"]:
    s = dc[dc.state_id == st].groupby("date").agg(u=("units", "sum"), f=(f"snap_{st}", "first"))
    snap.append({"state": st, "snap_day_vs_other_foods": s[s.f == 1].u.mean() / s[s.f == 0].u.mean()})
snap = pd.DataFrame(snap).round(3); snap.to_csv("reports/snap_effect_foods.csv", index=False)
print("\n== SNAP effect on foods ==\n", snap.to_string(index=False))

# ---- charts ----
cols = {"FOODS": "#2a6fdb", "HOUSEHOLD": "#e07b00", "HOBBIES": "#2a9d5c"}
order = ["1 above normal", "2 regular", "3 up to 10% off", "4 10 to 20% off", "5 over 20% off"]
labels = ["above\nnormal", "regular", "up to\n10% off", "10 to\n20% off", "over\n20% off"]
fig, ax = plt.subplots(figsize=(8, 4.5)); w = 0.26
for i, c in enumerate(["FOODS", "HOUSEHOLD", "HOBBIES"]):
    s = resp[resp.cat_id == c].set_index("price_bin").reindex(order)
    ax.bar(np.arange(5) + (i - 1) * w, s["units_vs_regular"], w, label=c.title(), color=cols[c])
ax.axhline(1, color="grey", lw=1, ls="--"); ax.set_xticks(range(5)); ax.set_xticklabels(labels)
ax.set_ylabel("Units vs regular-priced weeks"); ax.set_title("Sales rise when prices drop, unevenly by category")
ax.legend(frameon=False); ax.spines[["top", "right"]].set_visible(False)
plt.tight_layout(); plt.savefig("reports/figures/price_response.png", dpi=160); plt.close()

fig, ax = plt.subplots(figsize=(8, 4.5))
pb = ["3 up to 10% off", "4 10 to 20% off", "5 over 20% off"]
for i, c in enumerate(["FOODS", "HOUSEHOLD", "HOBBIES"]):
    s = pay[pay.cat_id == c].set_index("price_bin").reindex(pb)
    ax.bar(np.arange(3) + (i - 1) * w, s["payback_ratio"], w, label=c.title(), color=cols[c])
ax.axhline(1, color="grey", lw=1, ls="--"); ax.set_xticks(range(3)); ax.set_xticklabels(["up to 10% off", "10 to 20% off", "over 20% off"])
ax.set_ylabel("Payback ratio (above 1 pays for itself)"); ax.set_title("Descriptive discount payback (placeholder margins)")
ax.legend(frameon=False); ax.spines[["top", "right"]].set_visible(False)
plt.tight_layout(); plt.savefig("reports/figures/payback.png", dpi=160); plt.close()
print("\ncharts saved")
