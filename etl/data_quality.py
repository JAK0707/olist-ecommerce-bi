"""DATA QUALITY: profile raw tables and write docs/data_quality_report.md.

Run before transforming so every cleaning rule in transform.py is backed by
evidence from the raw data.
"""
from datetime import datetime
from pathlib import Path

import pandas as pd

# Expected primary key of each raw table
PRIMARY_KEYS = {
    "orders": ["order_id"],
    "items": ["order_id", "order_item_id"],
    "payments": ["order_id", "payment_sequential"],
    "reviews": ["review_id"],
    "customers": ["customer_id"],
    "sellers": ["seller_id"],
    "products": ["product_id"],
    "geolocation": None,
    "category_translation": ["product_category_name"],
}


def _profile(name: str, df: pd.DataFrame) -> list[str]:
    lines = [f"### `{name}` — {len(df):,} rows × {df.shape[1]} columns", ""]
    pk = PRIMARY_KEYS.get(name)
    dup_rows = int(df.duplicated().sum())
    lines.append(f"- Fully duplicated rows: **{dup_rows:,}**")
    if pk:
        dup_pk = int(df.duplicated(subset=pk).sum())
        lines.append(f"- Duplicate keys on `{', '.join(pk)}`: **{dup_pk:,}**")
    nulls = df.isna().sum()
    nulls = nulls[nulls > 0]
    if nulls.empty:
        lines.append("- No missing values")
    else:
        lines.append("- Missing values:")
        for col, n in nulls.items():
            lines.append(f"  - `{col}`: {n:,} ({n / len(df):.1%})")
    lines.append("")
    return lines


def _business_checks(f: dict[str, pd.DataFrame]) -> list[str]:
    o = f["orders"].copy()
    for c in ["order_purchase_timestamp", "order_delivered_customer_date",
              "order_delivered_carrier_date"]:
        o[c] = pd.to_datetime(o[c], errors="coerce")

    checks = []

    def add(label, n):
        checks.append(f"| {label} | {n:,} |")

    add("Order statuses",
        len(o["order_status"].unique()))
    add("Delivered orders with no delivery date",
        int(((o["order_status"] == "delivered") & o["order_delivered_customer_date"].isna()).sum()))
    add("Delivery timestamp earlier than purchase",
        int((o["order_delivered_customer_date"] < o["order_purchase_timestamp"]).sum()))
    add("Orders with no items",
        int((~o["order_id"].isin(f["items"]["order_id"])).sum()))
    add("Orders with no payment record",
        int((~o["order_id"].isin(f["payments"]["order_id"])).sum()))
    add("Orders with more than one review",
        int((f["reviews"].groupby("order_id").size() > 1).sum()))
    add("Items whose product is not in products table",
        int((~f["items"]["product_id"].isin(f["products"]["product_id"])).sum()))
    add("Items whose seller is not in sellers table",
        int((~f["items"]["seller_id"].isin(f["sellers"]["seller_id"])).sum()))
    add("Orders whose customer is not in customers table",
        int((~o["customer_id"].isin(f["customers"]["customer_id"])).sum()))
    add("Products with no category",
        int(f["products"]["product_category_name"].isna().sum()))
    add("Product categories with no English translation",
        int((~f["products"]["product_category_name"].dropna().drop_duplicates()
             .isin(f["category_translation"]["product_category_name"])).sum()))
    cust = f["customers"]
    add("customer_id values (one per order)", cust["customer_id"].nunique())
    add("customer_unique_id values (real customers)", cust["customer_unique_id"].nunique())
    add("Geolocation rows per zip prefix (avg)",
        round(len(f["geolocation"]) / max(f["geolocation"]["geolocation_zip_code_prefix"].nunique(), 1)))

    # Payment total vs items total (price + freight)
    items_total = f["items"].assign(t=lambda d: d["price"] + d["freight_value"]) \
        .groupby("order_id")["t"].sum()
    pay_total = f["payments"].groupby("order_id")["payment_value"].sum()
    both = pd.concat([items_total, pay_total], axis=1, join="inner")
    add("Orders where payments differ from items+freight by > R$1",
        int(((both["t"] - both["payment_value"]).abs() > 1).sum()))

    return ["| Check | Result |", "|---|---:|", *checks, ""]


def run_quality_report(frames: dict[str, pd.DataFrame], out_dir: Path) -> Path:
    lines = [
        "# Data Quality Report",
        "",
        f"_Generated {datetime.now():%Y-%m-%d %H:%M} by `etl/data_quality.py`._",
        "",
        "## Business-rule checks",
        "",
        *_business_checks(frames),
        "## Table profiles",
        "",
    ]
    for name, df in frames.items():
        lines += _profile(name, df)

    out = Path(out_dir) / "data_quality_report.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"  wrote {out.relative_to(out.parent.parent)}")
    return out
