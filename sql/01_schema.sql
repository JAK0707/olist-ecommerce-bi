-- =====================================================================
-- 01_schema.sql : Star-schema data warehouse for Olist e-commerce
--   dw   schema -> conformed dimensions + fact tables
--   mart schema -> reporting views (see 02_mart_views.sql)
-- Re-runnable: drops and recreates everything.
-- =====================================================================
DROP SCHEMA IF EXISTS mart CASCADE;
DROP SCHEMA IF EXISTS dw   CASCADE;
CREATE SCHEMA dw;

-- ---------------------------------------------------------- dimensions
CREATE TABLE dw.dim_date (
    date_key      INT PRIMARY KEY,            -- YYYYMMDD
    full_date     DATE NOT NULL UNIQUE,
    year          SMALLINT NOT NULL,
    quarter       SMALLINT NOT NULL,
    month         SMALLINT NOT NULL,
    month_name    CHAR(3)  NOT NULL,
    year_month    CHAR(7)  NOT NULL,          -- '2017-11'
    week_of_year  SMALLINT NOT NULL,
    day_of_week   SMALLINT NOT NULL,          -- 1 = Monday
    day_name      CHAR(3)  NOT NULL,
    is_weekend    BOOLEAN  NOT NULL
);

CREATE TABLE dw.dim_customer (
    customer_id        VARCHAR(32) PRIMARY KEY,   -- new id per order (Olist design)
    customer_unique_id VARCHAR(32) NOT NULL,      -- the real customer
    zip_code_prefix    CHAR(5),
    city               TEXT,
    state              CHAR(2),
    latitude           NUMERIC(9,6),
    longitude          NUMERIC(9,6)
);
CREATE INDEX ix_dim_customer_unique ON dw.dim_customer (customer_unique_id);
CREATE INDEX ix_dim_customer_state  ON dw.dim_customer (state);

CREATE TABLE dw.dim_seller (
    seller_id       VARCHAR(32) PRIMARY KEY,
    zip_code_prefix CHAR(5),
    city            TEXT,
    state           CHAR(2),
    latitude        NUMERIC(9,6),
    longitude       NUMERIC(9,6)
);

CREATE TABLE dw.dim_product (
    product_id   VARCHAR(32) PRIMARY KEY,
    category     TEXT NOT NULL,              -- English, 'unknown' when missing
    category_pt  TEXT NOT NULL,              -- original Portuguese
    weight_g     NUMERIC(10,1),
    volume_cm3   NUMERIC(12,1),
    photos_qty   SMALLINT
);
CREATE INDEX ix_dim_product_category ON dw.dim_product (category);

-- ---------------------------------------------------------------- facts
-- Grain: one row per order
CREATE TABLE dw.fact_orders (
    order_id                VARCHAR(32) PRIMARY KEY,
    customer_id             VARCHAR(32) NOT NULL REFERENCES dw.dim_customer (customer_id),
    date_key                INT         NOT NULL REFERENCES dw.dim_date (date_key),
    order_status            VARCHAR(20) NOT NULL,
    purchase_ts             TIMESTAMP   NOT NULL,
    approved_ts             TIMESTAMP,
    delivered_carrier_ts    TIMESTAMP,
    delivered_customer_ts   TIMESTAMP,
    estimated_delivery_date DATE,
    item_count              INT           NOT NULL,
    seller_count            INT           NOT NULL,
    items_value             NUMERIC(12,2) NOT NULL,   -- sum of item prices (GMV)
    freight_value           NUMERIC(12,2) NOT NULL,
    order_value             NUMERIC(12,2) NOT NULL,   -- items + freight
    payment_value           NUMERIC(12,2),
    payment_type            VARCHAR(20),              -- method that paid the most
    payment_installments    SMALLINT,
    approval_hours          NUMERIC(8,1),
    delivery_days           NUMERIC(6,1),             -- purchase -> delivered
    delay_days              INT,                      -- delivered - estimated (+ = late)
    is_late                 BOOLEAN,                  -- NULL when not delivered
    review_score            SMALLINT CHECK (review_score BETWEEN 1 AND 5),
    has_review_comment      BOOLEAN
);
CREATE INDEX ix_fact_orders_customer ON dw.fact_orders (customer_id);
CREATE INDEX ix_fact_orders_date     ON dw.fact_orders (date_key);
CREATE INDEX ix_fact_orders_status   ON dw.fact_orders (order_status);

-- Grain: one row per item line inside an order
CREATE TABLE dw.fact_order_items (
    order_id          VARCHAR(32) NOT NULL REFERENCES dw.fact_orders (order_id),
    order_item_id     SMALLINT    NOT NULL,
    product_id        VARCHAR(32) NOT NULL REFERENCES dw.dim_product (product_id),
    seller_id         VARCHAR(32) NOT NULL REFERENCES dw.dim_seller (seller_id),
    customer_id       VARCHAR(32) NOT NULL REFERENCES dw.dim_customer (customer_id),
    date_key          INT         NOT NULL REFERENCES dw.dim_date (date_key),
    price             NUMERIC(10,2) NOT NULL,
    freight_value     NUMERIC(10,2) NOT NULL,
    shipping_limit_ts TIMESTAMP,
    PRIMARY KEY (order_id, order_item_id)
);
CREATE INDEX ix_fact_items_product ON dw.fact_order_items (product_id);
CREATE INDEX ix_fact_items_seller  ON dw.fact_order_items (seller_id);
CREATE INDEX ix_fact_items_date    ON dw.fact_order_items (date_key);
