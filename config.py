"""Central configuration: paths, database connection, raw file names."""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # python-dotenv is optional
    load_dotenv = None

ROOT = Path(__file__).resolve().parent
if load_dotenv:
    load_dotenv(ROOT / ".env")

RAW_DIR = Path(os.getenv("RAW_DATA_DIR", ROOT / "data" / "raw"))
SQL_DIR = ROOT / "sql"
DOCS_DIR = ROOT / "docs"
EXPORT_DIR = ROOT / "tableau" / "exports"

# Logical name -> file name in the Kaggle download
RAW_FILES = {
    "orders": "olist_orders_dataset.csv",
    "items": "olist_order_items_dataset.csv",
    "payments": "olist_order_payments_dataset.csv",
    "reviews": "olist_order_reviews_dataset.csv",
    "customers": "olist_customers_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "products": "olist_products_dataset.csv",
    "geolocation": "olist_geolocation_dataset.csv",
    "category_translation": "product_category_name_translation.csv",
}

# Orders with these statuses never turned into revenue
INVALID_STATUSES = ("canceled", "unavailable")


def db_url() -> str:
    user = os.getenv("PG_USER", "olist")
    pwd = os.getenv("PG_PASSWORD", "olist")
    host = os.getenv("PG_HOST", "localhost")
    port = os.getenv("PG_PORT", "5432")
    db = os.getenv("PG_DB", "olist_dw")
    return f"postgresql+psycopg2://{user}:{pwd}@{host}:{port}/{db}"
