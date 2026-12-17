# Olist E-Commerce Analytics — End-to-End BI Solution

**SQL · Python ETL · PostgreSQL Data Warehouse · Tableau**

This project takes the raw multi-table Olist e-commerce data (≈100k orders, 9 CSV files), runs it through an **ETL pipeline** into a **star-schema data warehouse**, answers **15 business questions in SQL**, and presents the results as **interactive Tableau dashboards** with business recommendations for a retail client.

> 🔗 **Live dashboards:** _[add your Tableau Public link]_  
> 📄 **Key findings:** [`docs/key_findings.md`](docs/key_findings.md)

---

## 1. Business problem

Olist is a Brazilian marketplace that connects small sellers to large online stores. Leadership wants answers to:

1. How fast is the business growing, and what drives revenue (categories, regions, sellers)?
2. How does **delivery performance** affect customer satisfaction?
3. Who are our customers, and do they **come back**? Which segments should marketing target?
4. Which sellers and categories need operational attention?

## 2. Architecture

```mermaid
flowchart LR
    A[9 raw CSVs<br/>Kaggle] --> B[Extract<br/>pandas]
    B --> C[Data quality<br/>report]
    B --> D[Transform<br/>clean · dedupe · derive]
    D --> E[(PostgreSQL<br/>dw schema<br/>star schema)]
    E --> F[(mart schema<br/>reporting views)]
    F --> G[SQL analysis<br/>15 questions]
    F --> H[CSV exports]
    H --> I[Tableau Public<br/>3 dashboards]
    G --> J[Key findings &<br/>recommendations]
```

## 3. Data model (star schema)

```mermaid
erDiagram
    dim_date      ||--o{ fact_orders      : date_key
    dim_customer  ||--o{ fact_orders      : customer_id
    fact_orders   ||--|{ fact_order_items : order_id
    dim_product   ||--o{ fact_order_items : product_id
    dim_seller    ||--o{ fact_order_items : seller_id

    fact_orders {
        varchar order_id PK
        varchar customer_id FK
        int date_key FK
        varchar order_status
        numeric order_value
        numeric freight_value
        varchar payment_type
        numeric delivery_days
        int delay_days
        boolean is_late
        smallint review_score
    }
    fact_order_items {
        varchar order_id PK
        smallint order_item_id PK
        varchar product_id FK
        varchar seller_id FK
        numeric price
        numeric freight_value
    }
    dim_customer {
        varchar customer_id PK
        varchar customer_unique_id
        char state
    }
    dim_seller {
        varchar seller_id PK
        char state
    }
    dim_product {
        varchar product_id PK
        text category
    }
    dim_date {
        int date_key PK
        date full_date
        char year_month
    }
```

**Two fact tables, two grains:** `fact_orders` (one row per order) answers delivery, payment and review questions; `fact_order_items` (one row per item) answers category and seller questions. Keeping them separate avoids double-counting order-level values like review scores across items.

The `mart` schema adds 8 reporting views on top of the warehouse: orders, order items, monthly KPIs, RFM segments, cohort retention, seller performance, category performance and state summary.

## 4. Tech stack

| Layer | Tool |
|---|---|
| Storage / warehouse | PostgreSQL 16 (Docker) |
| ETL | Python, pandas, SQLAlchemy, bulk load via `COPY` |
| Analysis | SQL: CTEs, window functions (`LAG`, `RANK`, `NTILE`, running `SUM`), `PERCENTILE_CONT`, `MODE` |
| Visualization | Tableau Public |
| Reproducibility | `docker-compose`, `requirements.txt`, one-command pipeline |

## 5. Project structure

```
olist-ecommerce-bi/
├── run_pipeline.py              # one command: extract → DQ → transform → load → views → analysis → export
├── config.py                    # paths, DB connection, business constants
├── etl/
│   ├── extract.py               # read 9 CSVs
│   ├── data_quality.py          # profiling + business-rule checks → docs/data_quality_report.md
│   ├── transform.py             # cleaning rules + star-schema shaping
│   └── load.py                  # DDL + COPY bulk load + row-count reconciliation
├── sql/
│   ├── 01_schema.sql            # star schema DDL (PKs, FKs, indexes, checks)
│   ├── 02_mart_views.sql        # reporting layer (RFM, cohorts, KPIs…)
│   └── 03_analysis_queries.sql  # 15 business questions
├── scripts/
│   ├── run_analysis.py          # runs 03_*.sql → docs/analysis_results.md + key_findings.md
│   ├── export_for_tableau.py    # mart views → tableau/exports/*.csv
│   └── generate_sample_data.py  # synthetic look-alike data for testing only
├── tableau/
│   ├── DASHBOARD_GUIDE.md       # step-by-step build of the 3 dashboards
│   └── exports/                 # CSVs Tableau connects to (generated)
├── docs/                        # generated reports + schema.dbml
├── docker-compose.yml
└── requirements.txt
```

## 6. How to run

**Prerequisites:** Python 3.10+, Docker Desktop (or any PostgreSQL 13+), and Tableau Public (free).

```bash
# 1. Get the data
#    Download "Brazilian E-Commerce Public Dataset by Olist" from Kaggle:
#    https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce
#    Unzip all 9 CSVs into data/raw/

# 2. Start PostgreSQL
cp .env.example .env
docker compose up -d

# 3. Install dependencies
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 4. Run the whole pipeline (≈1 minute on the full dataset)
python run_pipeline.py
```

Outputs:
- `docs/data_quality_report.md`: what was wrong with the raw data
- `docs/analysis_results.md`: all 15 questions with result tables
- `docs/key_findings.md`: headline insights and recommendations
- `tableau/exports/*.csv`: 8 files for Tableau

Then follow [`tableau/DASHBOARD_GUIDE.md`](tableau/DASHBOARD_GUIDE.md) to build the dashboards.

**Test without the real data:** `python scripts/generate_sample_data.py` then `python run_pipeline.py --raw-dir data/sample`. The sample is synthetic, so don't quote its numbers.

**Cloud option:** point `.env` at a managed PostgreSQL (AWS RDS or Azure Database for PostgreSQL) instead of Docker. No code changes are needed.

## 7. Data quality issues found and how they were handled

Counts come from [`docs/data_quality_report.md`](docs/data_quality_report.md), generated on every run.

| Issue found in raw data | Handling |
|---|---|
| One `customer_id` per order: 99,441 ids for 96,096 real customers (`customer_unique_id`) | Used `customer_unique_id` for all customer metrics (RFM, retention, repeat rate) |
| 261,831 fully duplicated geolocation rows (~1M rows, ~53 per zip prefix, some outside Brazil) | Filtered to Brazil's bounding box, averaged to one point per zip prefix |
| 547 orders with more than one review; 814 `review_id` values reused across orders | Kept the most recent answered review per order; `review_id` is not used as a key |
| 610 products with no category; 2 categories with no English name | `unknown` / fallback to the Portuguese name |
| 775 orders with no items (almost all canceled or unavailable) | Kept in `fact_orders` with zero value; excluded from revenue KPIs by status |
| 249 orders where payments differ from items + freight by > R$1, likely instalment interest | Revenue uses items + freight; `payment_value` kept as a separate column |
| Orders paid with multiple methods (e.g. card + voucher) | Summed payments; primary method = the one that paid the most |
| Zip codes lose leading zeros | Read as text and zero-padded to 5 digits |
| Canceled / unavailable orders | Kept in the warehouse, excluded from revenue KPIs |
| Very small first and last months | Flagged `is_low_volume_month`; excluded from MoM growth |

**Defensive rule (0 cases found):** a delivery timestamp earlier than the purchase would be treated as invalid and set to NULL. The check runs on every load, but the Kaggle data has no such rows.

Every load ends with a **row-count reconciliation** between pandas and the database, and the schema enforces primary keys, foreign keys and a review-score check constraint.

## 8. KPI definitions

| KPI | Definition |
|---|---|
| Revenue | Σ (item price + freight) of valid orders (status not canceled/unavailable) |
| Item revenue | Σ item price of valid orders, excluding freight. Used for category and seller rankings (`item_revenue` columns) |
| AOV | Revenue ÷ valid orders |
| On-time delivery % | Delivered orders where delivery date ≤ estimated date |
| Delivery days | Purchase timestamp → delivered-to-customer timestamp |
| Repeat rate | Customers (unique id) with valid orders on ≥ 2 different purchase dates ÷ all customers. **Note:** 28% of apparent repeat customers (customers with 2+ orders) placed all their orders on the same day: split baskets, not return visits, so they are not counted |
| RFM | Recency & Monetary = quintiles (`NTILE(5)`); Frequency = distinct purchase dates in fixed bands (1 / 2 / 3+) because most customers buy once |
| Cohort retention | % of a first-purchase-month cohort active again in month *n*. Months with no returning customers show 0; `is_complete = false` marks months the data does not fully cover (it ends in early Sept 2018) |

## 9. Dashboards

1. **Executive Overview:** revenue, orders, AOV, review and on-time KPIs; monthly trend; sales map by state; top categories
2. **Customer Insights:** RFM segments, cohort retention heatmap, repeat-purchase rate, payment behaviour
3. **Operations & Delivery:** delivery time and late % by state, review score vs delay, seller leaderboard

_[Add screenshots to `docs/` and embed them here]_

## 10. Key findings

Based on 98,207 valid orders from 94,990 customers (R$ 15.7M revenue, Sep 2016 – Sep 2018). Full list in [`docs/key_findings.md`](docs/key_findings.md).

1. **Growth has plateaued.** Revenue scaled roughly **8x** during 2017 (from R$ 137k in Jan 2017 to an average of R$ 1.07M per month in 2018), then held at about **R$ 0.98–1.16M per month** through Aug 2018. Growth now has to come from retention and conversion, not acquisition alone.
2. **Late deliveries cost about 2 review stars.** Late orders average **2.27★** against **4.29★** for on-time orders, and **62.4%** of late orders get a 1–2★ review compared with **9.3%** of on-time ones.
3. **Almost nobody comes back.** Only **2.17%** of customers returned to buy on a different day, and repeat buyers bring **4.2%** of revenue. Retention is the biggest untapped lever.
4. **Item revenue is concentrated in a few sellers.** The top 20% of sellers generate **82.6%** of item revenue (prices, excluding freight).

## 11. What I would do next

- Schedule the pipeline with Airflow and make loads **incremental** (only new orders)
- Move transformations into **dbt** models with tests
- Host the warehouse on AWS RDS / Azure and publish to Tableau Server
- Build a delivery-delay prediction model to trigger proactive customer notifications

---

**Data source:** [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) (Kaggle, CC BY-NC-SA 4.0).
