"""Run the clean step on a tiny made-up dataset, so CI needs no M5 files."""
import subprocess
import sys
from pathlib import Path

import pandas as pd

SCRIPT = Path(__file__).resolve().parents[1] / "etl" / "clean_core.py"


def test_clean_core_on_synthetic_data(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    days = 16  # two full weeks and a partial one
    dates = pd.date_range("2011-01-29", periods=days)
    cal = pd.DataFrame({
        "date": dates.strftime("%Y-%m-%d"), "wm_yr_wk": [11101] * 7 + [11102] * 7 + [11103] * 2,
        "weekday": dates.day_name(), "month": dates.month, "year": dates.year,
        "d": [f"d_{i}" for i in range(1, days + 1)],
        "event_name_1": None, "event_type_1": None, "event_name_2": None, "event_type_2": None,
        "snap_CA": 0, "snap_TX": 0, "snap_WI": 0,
    })
    cal.to_csv(raw / "calendar.csv", index=False)

    rows = []
    for item, units in [("A", [1] * 7 + [2] * 9), ("B", [0] * 7 + [3] * 9)]:
        row = {"id": f"{item}_CA_1", "item_id": item, "dept_id": "FOODS_1", "cat_id": "FOODS",
               "store_id": "CA_1", "state_id": "CA"}
        row.update({f"d_{i + 1}": u for i, u in enumerate(units)})
        rows.append(row)
    pd.DataFrame(rows).to_csv(raw / "sales_train_evaluation.csv", index=False)

    pd.DataFrame({
        "store_id": "CA_1", "item_id": ["A", "A", "B"], "wm_yr_wk": [11101, 11102, 11102],
        "sell_price": [10.0, 8.0, 5.0],
    }).to_csv(raw / "sell_prices.csv", index=False)

    subprocess.run([sys.executable, str(SCRIPT), str(raw), str(tmp_path / "out")], cwd=tmp_path, check=True)
    fact = pd.read_parquet(tmp_path / "out" / "fact_item_store_week.parquet")
    fact = fact.set_index(["item_id", "wm_yr_wk"])

    assert len(fact) == 4                                   # 2 item-stores x 2 full weeks
    assert fact.loc[("A", 11101), "units"] == 7
    assert fact.loc[("A", 11102), "units"] == 14
    assert abs(fact.loc[("A", 11102), "discount_depth"] - (1 - 8 / 9)) < 1e-5
    assert pd.isna(fact.loc[("B", 11101), "price"])         # no price means not sold, never filled
