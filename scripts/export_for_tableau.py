"""Export mart views to CSV for Tableau Public (which cannot connect to PostgreSQL)."""
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import EXPORT_DIR, db_url  # noqa: E402

VIEWS = [
    "v_orders",
    "v_order_items",
    "v_monthly_kpis",
    "v_customer_rfm",
    "v_cohort_retention",
    "v_seller_performance",
    "v_category_performance",
    "v_state_summary",
]


def main(engine=None):
    engine = engine or create_engine(db_url())
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    with engine.connect() as conn:
        for v in VIEWS:
            # nullable dtypes keep integer columns as integers (no 5.0 / 1.0 in the CSVs)
            df = pd.read_sql(text(f"SELECT * FROM mart.{v}"), conn, dtype_backend="numpy_nullable")
            path = EXPORT_DIR / f"{v.removeprefix('v_')}.csv"
            df.to_csv(path, index=False)
            print(f"  exported {path.name:<26} {len(df):>9,} rows")


if __name__ == "__main__":
    main()
