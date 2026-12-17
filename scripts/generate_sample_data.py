"""Generate a SMALL SYNTHETIC dataset with exactly the same files and columns as
the real Olist Kaggle dataset, including its known data-quality quirks.

Purpose: test the pipeline end to end without downloading anything.
The numbers it produces are FAKE - never quote them in a resume or interview.
Run the pipeline on the real Kaggle data for real insights.

    python scripts/generate_sample_data.py            # writes data/sample/
"""
import sys
import uuid
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "data" / "sample"
rng = np.random.default_rng(42)

N_CUSTOMERS = 6000
N_SELLERS = 300
N_PRODUCTS = 1500
START, END = pd.Timestamp("2016-10-01"), pd.Timestamp("2018-08-31")

STATES = {  # state: (weight, typical delivery days, centre lat, centre lng)
    "SP": (0.42, 8, -23.5, -46.6), "RJ": (0.13, 14, -22.9, -43.2), "MG": (0.12, 11, -19.9, -43.9),
    "RS": (0.055, 14, -30.0, -51.2), "PR": (0.05, 11, -25.4, -49.3), "SC": (0.037, 14, -27.6, -48.5),
    "BA": (0.034, 18, -12.9, -38.5), "DF": (0.021, 12, -15.8, -47.9), "GO": (0.02, 15, -16.7, -49.3),
    "ES": (0.02, 15, -20.3, -40.3), "PE": (0.017, 17, -8.05, -34.9), "CE": (0.013, 20, -3.7, -38.5),
    "PA": (0.01, 23, -1.45, -48.5), "MT": (0.009, 17, -15.6, -56.1), "AM": (0.005, 26, -3.1, -60.0),
    "RR": (0.003, 29, 2.8, -60.7),
}
CITIES = {"SP": ["sao paulo", "campinas", "santos"], "RJ": ["rio de janeiro", "niteroi"],
          "MG": ["belo horizonte", "uberlandia"], "RS": ["porto alegre"], "PR": ["curitiba", "londrina"],
          "SC": ["florianopolis", "joinville"], "BA": ["salvador"], "DF": ["brasilia"], "GO": ["goiania"],
          "ES": ["vitoria"], "PE": ["recife"], "CE": ["fortaleza"], "PA": ["belem"], "MT": ["cuiaba"],
          "AM": ["manaus"], "RR": ["boa vista"]}
CATEGORIES = {  # portuguese: (english, weight, mean price)
    "cama_mesa_banho": ("bed_bath_table", 0.11, 90), "beleza_saude": ("health_beauty", 0.10, 130),
    "esporte_lazer": ("sports_leisure", 0.09, 115), "moveis_decoracao": ("furniture_decor", 0.08, 85),
    "informatica_acessorios": ("computers_accessories", 0.07, 115), "utilidades_domesticas": ("housewares", 0.07, 90),
    "relogios_presentes": ("watches_gifts", 0.05, 200), "telefonia": ("telephony", 0.04, 70),
    "ferramentas_jardim": ("garden_tools", 0.04, 110), "automotivo": ("auto", 0.04, 140),
    "brinquedos": ("toys", 0.04, 115), "cool_stuff": ("cool_stuff", 0.03, 165),
    "perfumaria": ("perfumery", 0.03, 125), "bebes": ("baby", 0.03, 130),
    "eletronicos": ("electronics", 0.025, 60), "papelaria": ("stationery", 0.02, 90),
    "fashion_bolsas_e_acessorios": ("fashion_bags_accessories", 0.02, 75),
    "pet_shop": ("pet_shop", 0.02, 110), "moveis_escritorio": ("office_furniture", 0.015, 160),
    "eletrodomesticos": ("home_appliances", 0.012, 140), "pc_gamer": (None, 0.003, 170),  # no translation, like real data
}


def hexid():
    return uuid.UUID(int=int(rng.integers(0, 2**63)) << 64 | int(rng.integers(0, 2**63))).hex


def pick_state(n):
    s = list(STATES)
    w = np.array([STATES[x][0] for x in s]); w /= w.sum()
    return rng.choice(s, size=n, p=w)


def zip_for(state):
    base = {"SP": 1000, "RJ": 20000, "MG": 30000, "RS": 90000, "PR": 80000, "SC": 88000, "BA": 40000,
            "DF": 70000, "GO": 74000, "ES": 29000, "PE": 50000, "CE": 60000, "PA": 66000, "MT": 78000,
            "AM": 69000, "RR": 69300}[state]
    return str(base + int(rng.integers(0, 300))).zfill(5)


def main():
    OUT.mkdir(parents=True, exist_ok=True)

    # ---------------- sellers
    s_state = pick_state(N_SELLERS)
    sellers = pd.DataFrame({
        "seller_id": [hexid() for _ in range(N_SELLERS)],
        "seller_zip_code_prefix": [zip_for(s) for s in s_state],
        "seller_city": [rng.choice(CITIES[s]) for s in s_state],
        "seller_state": s_state,
    })
    seller_weight = rng.pareto(1.2, N_SELLERS) + 0.05      # a few big sellers, long tail
    seller_weight /= seller_weight.sum()
    seller_quality = rng.normal(0, 1, N_SELLERS)            # drives lateness

    # ---------------- products
    cats = list(CATEGORIES)
    cw = np.array([CATEGORIES[c][1] for c in cats]); cw /= cw.sum()
    p_cat = rng.choice(cats, size=N_PRODUCTS, p=cw).astype(object)
    p_cat[rng.random(N_PRODUCTS) < 0.015] = None             # missing category quirk
    products = pd.DataFrame({
        "product_id": [hexid() for _ in range(N_PRODUCTS)],
        "product_category_name": p_cat,
        "product_name_lenght": rng.integers(10, 70, N_PRODUCTS),
        "product_description_lenght": rng.integers(50, 3000, N_PRODUCTS),
        "product_photos_qty": rng.integers(1, 8, N_PRODUCTS),
        "product_weight_g": rng.integers(100, 15000, N_PRODUCTS),
        "product_length_cm": rng.integers(15, 80, N_PRODUCTS),
        "product_height_cm": rng.integers(2, 60, N_PRODUCTS),
        "product_width_cm": rng.integers(10, 60, N_PRODUCTS),
    })
    products.loc[products.product_category_name.isna(),          # real data: no category -> no metadata
                 ["product_name_lenght", "product_description_lenght", "product_photos_qty"]] = np.nan
    base_price = np.array([CATEGORIES[c][2] if c else 100 for c in p_cat])
    p_price = np.round(base_price * rng.lognormal(0, 0.6, N_PRODUCTS), 2)

    translation = pd.DataFrame([(pt, en) for pt, (en, _, _) in CATEGORIES.items() if en],
                               columns=["product_category_name", "product_category_name_english"])

    # ---------------- customers (one customer_id per order, like Olist)
    uniq = [hexid() for _ in range(N_CUSTOMERS)]
    u_state = dict(zip(uniq, pick_state(N_CUSTOMERS)))
    n_orders = rng.choice([1, 2, 3, 4], size=N_CUSTOMERS, p=[0.95, 0.04, 0.008, 0.002])

    # Purchase dates with an upward trend and a November peak
    days = pd.date_range(START, END, freq="D")
    w = np.linspace(0.2, 1.0, len(days)) ** 1.5
    w[(days.month == 11) & (days.day >= 20) & (days.day <= 27)] *= 3
    w /= w.sum()

    cust_rows, order_rows, item_rows, pay_rows, review_rows = [], [], [], [], []
    for u, k in zip(uniq, n_orders):
        st = u_state[u]
        first = rng.choice(days, p=w)
        for j in range(k):
            purchase = pd.Timestamp(first) + pd.Timedelta(days=int(j * rng.integers(15, 200)))
            if purchase > END:
                break
            purchase += pd.Timedelta(seconds=int(rng.integers(0, 86400)))
            cid, oid = hexid(), hexid()
            cust_rows.append((cid, u, zip_for(st), rng.choice(CITIES[st]), st))

            status = rng.choice(["delivered", "shipped", "canceled", "unavailable", "invoiced", "processing"],
                                p=[0.965, 0.012, 0.007, 0.006, 0.005, 0.005])
            approved = purchase + pd.Timedelta(hours=float(rng.exponential(10)))
            est = (purchase + pd.Timedelta(days=int(STATES[st][1] + rng.integers(8, 16)))).normalize()

            n_items = 0 if status == "unavailable" else int(rng.choice([1, 2, 3], p=[0.88, 0.09, 0.03]))
            sid = rng.choice(N_SELLERS, p=seller_weight)
            total = 0.0
            for it in range(1, n_items + 1):
                pidx = int(rng.integers(0, N_PRODUCTS))
                price = float(p_price[pidx])
                freight = round(float(8 + STATES[st][1] * 0.9 + products.product_weight_g[pidx] / 1000
                                      * rng.uniform(0.8, 1.6)), 2)
                item_rows.append((oid, it, products.product_id[pidx], sellers.seller_id[sid],
                                  (approved + pd.Timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S"), price, freight))
                total += price + freight

            carrier = delivered = pd.NaT
            if status in ("delivered", "shipped"):
                carrier = approved + pd.Timedelta(days=float(rng.uniform(1, 5)))
            if status == "delivered":
                ddays = STATES[st][1] * rng.lognormal(0, 0.35) + max(seller_quality[sid], 0) * 4
                if purchase.month == 11 and purchase.day >= 20:
                    ddays += rng.uniform(3, 10)                      # Black Friday congestion
                delivered = purchase + pd.Timedelta(days=float(ddays))
                if rng.random() < 0.0005:                            # bad timestamp quirk
                    delivered = purchase - pd.Timedelta(days=2)
                if rng.random() < 0.001:                             # missing delivery date quirk
                    delivered = pd.NaT

            fmt = lambda t: "" if pd.isna(t) else pd.Timestamp(t).strftime("%Y-%m-%d %H:%M:%S")
            order_rows.append((oid, cid, status, fmt(purchase), fmt(approved), fmt(carrier),
                               fmt(delivered), fmt(est)))

            # payments: mostly card, sometimes split with a voucher
            if n_items:
                ptype = rng.choice(["credit_card", "boleto", "voucher", "debit_card"], p=[0.74, 0.19, 0.05, 0.02])
                inst = int(rng.choice([1, 2, 3, 4, 5, 6, 8, 10], p=[.45, .12, .1, .08, .07, .06, .06, .06])) \
                    if ptype == "credit_card" else 1
                if rng.random() < 0.03 and total > 30:
                    pay_rows.append((oid, 1, ptype, inst, round(total - 20, 2)))
                    pay_rows.append((oid, 2, "voucher", 1, 20.0))
                else:
                    pay_rows.append((oid, 1, ptype, inst, round(total, 2)))

            # reviews: driven by lateness
            if status != "processing" and rng.random() < 0.99:
                late_by = (pd.Timestamp(delivered).normalize() - est).days if pd.notna(delivered) else None
                if status in ("canceled", "unavailable"):
                    probs = [0.6, 0.15, 0.1, 0.07, 0.08]
                elif late_by is None:
                    probs = [0.35, 0.1, 0.15, 0.15, 0.25]
                elif late_by > 7:
                    probs = [0.55, 0.15, 0.12, 0.08, 0.10]
                elif late_by > 0:
                    probs = [0.30, 0.12, 0.18, 0.18, 0.22]
                else:
                    probs = [0.06, 0.03, 0.08, 0.20, 0.63]
                score = int(rng.choice([1, 2, 3, 4, 5], p=probs))
                created = (pd.Timestamp(delivered) if pd.notna(delivered) else est) + pd.Timedelta(days=1)
                comment = "" if rng.random() < 0.6 else "comentario"
                rid = hexid()
                review_rows.append((rid, oid, score, "", comment, fmt(created.normalize()),
                                    fmt(created + pd.Timedelta(days=float(rng.uniform(0.2, 3))))))
                if rng.random() < 0.006:                             # duplicate review quirk
                    review_rows.append((hexid(), oid, max(1, score - 1), "", "", fmt(created.normalize()),
                                        fmt(created + pd.Timedelta(days=4))))

    customers = pd.DataFrame(cust_rows, columns=["customer_id", "customer_unique_id",
                                                 "customer_zip_code_prefix", "customer_city", "customer_state"])
    orders = pd.DataFrame(order_rows, columns=[
        "order_id", "customer_id", "order_status", "order_purchase_timestamp", "order_approved_at",
        "order_delivered_carrier_date", "order_delivered_customer_date", "order_estimated_delivery_date"])
    items = pd.DataFrame(item_rows, columns=["order_id", "order_item_id", "product_id", "seller_id",
                                             "shipping_limit_date", "price", "freight_value"])
    payments = pd.DataFrame(pay_rows, columns=["order_id", "payment_sequential", "payment_type",
                                               "payment_installments", "payment_value"])
    reviews = pd.DataFrame(review_rows, columns=["review_id", "order_id", "review_score", "review_comment_title",
                                                 "review_comment_message", "review_creation_date",
                                                 "review_answer_timestamp"])

    # geolocation: many noisy points per zip prefix, plus a few outside Brazil
    zips = pd.concat([customers[["customer_zip_code_prefix", "customer_city", "customer_state"]]
                      .set_axis(["z", "c", "s"], axis=1),
                      sellers[["seller_zip_code_prefix", "seller_city", "seller_state"]]
                      .set_axis(["z", "c", "s"], axis=1)]).drop_duplicates("z")
    geo = zips.loc[zips.index.repeat(rng.integers(3, 12, len(zips)))].reset_index(drop=True)
    geo["lat"] = [STATES[s][2] + rng.normal(0, 0.3) for s in geo.s]
    geo["lng"] = [STATES[s][3] + rng.normal(0, 0.3) for s in geo.s]
    geo.loc[geo.sample(frac=0.002, random_state=1).index, ["lat", "lng"]] = [40.0, -3.7]  # outlier quirk
    geolocation = pd.DataFrame({"geolocation_zip_code_prefix": geo.z, "geolocation_lat": geo.lat.round(6),
                                "geolocation_lng": geo.lng.round(6), "geolocation_city": geo.c,
                                "geolocation_state": geo.s})

    files = {
        "olist_orders_dataset.csv": orders, "olist_order_items_dataset.csv": items,
        "olist_order_payments_dataset.csv": payments, "olist_order_reviews_dataset.csv": reviews,
        "olist_customers_dataset.csv": customers, "olist_sellers_dataset.csv": sellers,
        "olist_products_dataset.csv": products, "olist_geolocation_dataset.csv": geolocation,
        "product_category_name_translation.csv": translation,
    }
    for name, df in files.items():
        df.to_csv(OUT / name, index=False)
        print(f"  wrote {name:<42} {len(df):>8,} rows")
    print(f"\nSYNTHETIC sample written to {OUT}  (for testing only - numbers are fake)")


if __name__ == "__main__":
    sys.exit(main())
