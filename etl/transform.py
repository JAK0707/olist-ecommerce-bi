"""TRANSFORM: clean raw tables and shape them into a star schema.

Output tables
-------------
dim_date          one row per calendar day
dim_customer      one row per customer_id (Olist issues a new id per order;
                  customer_unique_id identifies the real person)
dim_seller        one row per seller
dim_product       one row per product, with English category
fact_orders       grain = one order
fact_order_items  grain = one item line within an order
"""
import numpy as np
import pandas as pd

TS_COLS = [
    "order_purchase_timestamp",
    "order_approved_at",
    "order_delivered_carrier_date",
    "order_delivered_customer_date",
    "order_estimated_delivery_date",
]


def _clean_text(s: pd.Series) -> pd.Series:
    return s.astype("string").str.strip().str.lower()


def _clean_zip(s: pd.Series) -> pd.Series:
    return s.astype("string").str.strip().str.zfill(5)


def _geo_lookup(geo: pd.DataFrame) -> pd.DataFrame:
    """~1M geolocation rows -> one average lat/lng per zip prefix.

    Brazil's bounding box is used to drop obviously wrong coordinates.
    """
    g = geo.copy()
    g["zip"] = _clean_zip(g["geolocation_zip_code_prefix"])
    in_brazil = g["geolocation_lat"].between(-34, 5.5) & g["geolocation_lng"].between(-74, -34)
    g = g[in_brazil]
    return (g.groupby("zip", as_index=False)
             .agg(latitude=("geolocation_lat", "mean"),
                  longitude=("geolocation_lng", "mean"))
             .round({"latitude": 6, "longitude": 6}))


# ---------------------------------------------------------------- dimensions
def build_dim_date(orders: pd.DataFrame) -> pd.DataFrame:
    start = orders["order_purchase_timestamp"].min().normalize()
    end = max(orders["order_purchase_timestamp"].max(),
              orders["order_estimated_delivery_date"].max()).normalize()
    d = pd.DataFrame({"full_date": pd.date_range(start, end, freq="D")})
    d["date_key"] = d["full_date"].dt.strftime("%Y%m%d").astype(int)
    d["year"] = d["full_date"].dt.year
    d["quarter"] = d["full_date"].dt.quarter
    d["month"] = d["full_date"].dt.month
    d["month_name"] = d["full_date"].dt.strftime("%b")
    d["year_month"] = d["full_date"].dt.strftime("%Y-%m")
    d["week_of_year"] = d["full_date"].dt.isocalendar().week.astype(int)
    d["day_of_week"] = d["full_date"].dt.dayofweek + 1          # 1 = Monday
    d["day_name"] = d["full_date"].dt.strftime("%a")
    d["is_weekend"] = d["day_of_week"] >= 6
    d["full_date"] = d["full_date"].dt.date
    return d[["date_key", "full_date", "year", "quarter", "month", "month_name",
              "year_month", "week_of_year", "day_of_week", "day_name", "is_weekend"]]


def _location_dim(df, prefix, key, geo):
    out = pd.DataFrame({
        key: df[key],
        "zip_code_prefix": _clean_zip(df[f"{prefix}_zip_code_prefix"]),
        "city": _clean_text(df[f"{prefix}_city"]).str.title(),
        "state": df[f"{prefix}_state"].astype("string").str.strip().str.upper(),
    })
    out = out.merge(geo, how="left", left_on="zip_code_prefix", right_on="zip").drop(columns="zip")
    return out


def build_dim_customer(customers, geo):
    c = customers.drop_duplicates("customer_id")
    out = _location_dim(c, "customer", "customer_id", geo)
    out.insert(1, "customer_unique_id", c["customer_unique_id"].values)
    return out


def build_dim_seller(sellers, geo):
    return _location_dim(sellers.drop_duplicates("seller_id"), "seller", "seller_id", geo)


def build_dim_product(products, translation):
    p = products.drop_duplicates("product_id").copy()
    tr = translation.drop_duplicates("product_category_name")
    p = p.merge(tr, how="left", on="product_category_name")
    # Missing translation -> fall back to the Portuguese name; missing category -> 'unknown'
    p["category"] = (p["product_category_name_english"]
                     .fillna(p["product_category_name"])
                     .fillna("unknown")
                     .astype("string").str.strip().str.lower())
    p["category_pt"] = p["product_category_name"].fillna("unknown")
    vol = p["product_length_cm"] * p["product_height_cm"] * p["product_width_cm"]
    return pd.DataFrame({
        "product_id": p["product_id"],
        "category": p["category"],
        "category_pt": p["category_pt"],
        "weight_g": p["product_weight_g"],
        "volume_cm3": vol,
        "photos_qty": p["product_photos_qty"].astype("Int64"),
    })


# --------------------------------------------------------------------- facts
def _prepare_orders(orders: pd.DataFrame) -> pd.DataFrame:
    o = orders.drop_duplicates("order_id").copy()
    for c in TS_COLS:
        o[c] = pd.to_datetime(o[c], errors="coerce")
    o["order_status"] = _clean_text(o["order_status"])

    # A delivery stamped before the purchase is a data error, not a fast delivery
    bad = o["order_delivered_customer_date"] < o["order_purchase_timestamp"]
    o.loc[bad, "order_delivered_customer_date"] = pd.NaT
    return o


def build_fact_orders(orders, items, payments, reviews):
    o = orders

    # --- items rolled up to order level
    it = (items.groupby("order_id")
               .agg(item_count=("order_item_id", "count"),
                    seller_count=("seller_id", "nunique"),
                    items_value=("price", "sum"),
                    freight_value=("freight_value", "sum"))
               .reset_index())

    # --- payments: total, max installments, and the method that paid the most
    pay = payments.copy()
    pay["payment_type"] = _clean_text(pay["payment_type"])
    pay_tot = (pay.groupby("order_id")
                  .agg(payment_value=("payment_value", "sum"),
                       payment_installments=("payment_installments", "max"),
                       payment_methods=("payment_type", "nunique"))
                  .reset_index())
    main_method = (pay.sort_values(["order_id", "payment_value"], ascending=[True, False])
                      .drop_duplicates("order_id")[["order_id", "payment_type"]])

    # --- reviews: some orders have several; keep the most recent answer
    rv = reviews.copy()
    rv["review_answer_timestamp"] = pd.to_datetime(rv["review_answer_timestamp"], errors="coerce")
    # NaT sorts first so that, with keep="last", an answered review always beats an unanswered one
    rv = (rv.sort_values(["order_id", "review_answer_timestamp"], na_position="first")
            .drop_duplicates("order_id", keep="last"))
    rv["has_review_comment"] = rv["review_comment_message"].notna()
    rv = rv[["order_id", "review_score", "has_review_comment"]]

    f = (o.merge(it, how="left", on="order_id")
          .merge(pay_tot, how="left", on="order_id")
          .merge(main_method, how="left", on="order_id")
          .merge(rv, how="left", on="order_id"))

    for c in ["item_count", "seller_count"]:
        f[c] = f[c].fillna(0).astype(int)
    for c in ["items_value", "freight_value"]:
        f[c] = f[c].fillna(0.0)
    f["order_value"] = (f["items_value"] + f["freight_value"]).round(2)

    purchase = f["order_purchase_timestamp"]
    delivered = f["order_delivered_customer_date"]
    estimated = f["order_estimated_delivery_date"]

    f["date_key"] = purchase.dt.strftime("%Y%m%d").astype(int)
    f["approval_hours"] = ((f["order_approved_at"] - purchase).dt.total_seconds() / 3600).round(1)
    f["delivery_days"] = ((delivered - purchase).dt.total_seconds() / 86400).round(1)
    f["delay_days"] = (delivered.dt.normalize() - estimated.dt.normalize()).dt.days  # + = late
    f["is_late"] = pd.array(np.where(delivered.isna(), pd.NA, delivered.dt.normalize() > estimated.dt.normalize()),
                            dtype="boolean")

    return pd.DataFrame({
        "order_id": f["order_id"],
        "customer_id": f["customer_id"],
        "date_key": f["date_key"],
        "order_status": f["order_status"],
        "purchase_ts": purchase,
        "approved_ts": f["order_approved_at"],
        "delivered_carrier_ts": f["order_delivered_carrier_date"],
        "delivered_customer_ts": delivered,
        "estimated_delivery_date": estimated.dt.date,
        "item_count": f["item_count"],
        "seller_count": f["seller_count"],
        "items_value": f["items_value"].round(2),
        "freight_value": f["freight_value"].round(2),
        "order_value": f["order_value"],
        "payment_value": f["payment_value"].round(2),
        "payment_type": f["payment_type"],
        "payment_installments": f["payment_installments"].astype("Int64"),
        "approval_hours": f["approval_hours"],
        "delivery_days": f["delivery_days"],
        "delay_days": f["delay_days"].astype("Int64"),
        "is_late": f["is_late"],
        "review_score": f["review_score"].astype("Int64"),
        "has_review_comment": f["has_review_comment"].astype("boolean"),
    })


def build_fact_order_items(items, fact_orders):
    i = items.drop_duplicates(["order_id", "order_item_id"]).copy()
    i["shipping_limit_ts"] = pd.to_datetime(i["shipping_limit_date"], errors="coerce")
    i = i.merge(fact_orders[["order_id", "customer_id", "date_key"]], on="order_id", how="inner")
    return i[["order_id", "order_item_id", "product_id", "seller_id", "customer_id",
              "date_key", "price", "freight_value", "shipping_limit_ts"]]


# ---------------------------------------------------------------- orchestrate
def _drop_orphans(child, col, parent_keys, label, log):
    mask = child[col].isin(parent_keys)
    n = int((~mask).sum())
    if n:
        log.append(f"dropped {n:,} {label} rows with unknown {col}")
    return child[mask]


def transform(frames: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    log: list[str] = []
    geo = _geo_lookup(frames["geolocation"])

    dim_customer = build_dim_customer(frames["customers"], geo)
    dim_seller = build_dim_seller(frames["sellers"], geo)
    dim_product = build_dim_product(frames["products"], frames["category_translation"])

    orders = _prepare_orders(frames["orders"])
    orders = _drop_orphans(orders, "customer_id", dim_customer["customer_id"], "order", log)
    items = frames["items"]
    items = _drop_orphans(items, "order_id", orders["order_id"], "item", log)
    items = _drop_orphans(items, "product_id", dim_product["product_id"], "item", log)
    items = _drop_orphans(items, "seller_id", dim_seller["seller_id"], "item", log)

    fact_orders = build_fact_orders(orders, items, frames["payments"], frames["reviews"])
    fact_items = build_fact_order_items(items, fact_orders)
    dim_date = build_dim_date(orders)

    tables = {
        "dim_date": dim_date,
        "dim_customer": dim_customer,
        "dim_seller": dim_seller,
        "dim_product": dim_product,
        "fact_orders": fact_orders,
        "fact_order_items": fact_items,
    }
    for name, df in tables.items():
        print(f"  built {name:<18} {len(df):>9,} rows")
    for line in log:
        print(f"  note: {line}")
    return tables
