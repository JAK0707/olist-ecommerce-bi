-- =====================================================================
-- 02_mart_views.sql : Reporting layer (one view per dashboard need)
-- Business rules used everywhere:
--   * Valid order  = status NOT IN ('canceled', 'unavailable')
--   * Revenue      = order_value (item prices + freight) of valid orders
--   * Late         = delivered to customer after the estimated date
--   * Customer     = customer_unique_id (customer_id changes every order)
--   * Repeat       = valid orders on >= 2 different purchase dates
--                    (several orders on the same day are one split basket)
--   * Item revenue = item prices only, no freight (seller & category views)
-- =====================================================================
DROP SCHEMA IF EXISTS mart CASCADE;
CREATE SCHEMA mart;

-- ------------------------------------------------ order-level flat table
CREATE VIEW mart.v_orders AS
SELECT
    f.order_id,
    c.customer_unique_id,
    f.order_status,
    CASE WHEN f.order_status IN ('canceled', 'unavailable') THEN 0 ELSE 1 END AS is_valid_order,
    d.full_date                                    AS purchase_date,
    d.year,
    d.quarter,
    d.year_month,
    d.day_of_week,
    d.day_name,
    EXTRACT(HOUR FROM f.purchase_ts)::INT          AS purchase_hour,
    c.city                                         AS customer_city,
    c.state                                        AS customer_state,
    c.latitude,
    c.longitude,
    f.item_count,
    f.items_value,
    f.freight_value,
    f.order_value,
    f.payment_value,
    f.payment_type,
    f.payment_installments,
    f.delivery_days,
    f.delay_days,
    CASE WHEN f.is_late THEN 1 WHEN NOT f.is_late THEN 0 END        AS late_flag,
    f.review_score,
    CASE WHEN f.review_score <= 2 THEN 1
         WHEN f.review_score IS NOT NULL THEN 0 END                 AS low_review_flag
FROM dw.fact_orders f
JOIN dw.dim_customer c USING (customer_id)
JOIN dw.dim_date     d USING (date_key);

-- ------------------------------------------------- item-level flat table
CREATE VIEW mart.v_order_items AS
SELECT
    i.order_id,
    i.order_item_id,
    d.full_date        AS purchase_date,
    d.year_month,
    p.category,
    i.seller_id,
    s.state            AS seller_state,
    s.city             AS seller_city,
    c.state            AS customer_state,
    i.price,
    i.freight_value,
    f.order_status,
    CASE WHEN f.order_status IN ('canceled', 'unavailable') THEN 0 ELSE 1 END AS is_valid_order,
    CASE WHEN f.is_late THEN 1 WHEN NOT f.is_late THEN 0 END                  AS late_flag,
    f.review_score
FROM dw.fact_order_items i
JOIN dw.fact_orders  f USING (order_id)
JOIN dw.dim_product  p ON p.product_id  = i.product_id
JOIN dw.dim_seller   s ON s.seller_id   = i.seller_id
JOIN dw.dim_customer c ON c.customer_id = i.customer_id
JOIN dw.dim_date     d ON d.date_key    = i.date_key;

-- ------------------------------------------------------ monthly KPIs
CREATE VIEW mart.v_monthly_kpis AS
WITH m AS (
    SELECT
        d.year_month,
        COUNT(*)                                   AS orders,
        COUNT(DISTINCT c.customer_unique_id)       AS customers,
        SUM(f.order_value)                         AS revenue,
        AVG(f.review_score)                        AS avg_review,
        AVG(CASE WHEN f.is_late THEN 1.0 WHEN NOT f.is_late THEN 0.0 END) AS late_rate,
        AVG(f.delivery_days)                       AS avg_delivery_days
    FROM dw.fact_orders f
    JOIN dw.dim_date     d USING (date_key)
    JOIN dw.dim_customer c USING (customer_id)
    WHERE f.order_status NOT IN ('canceled', 'unavailable')
    GROUP BY d.year_month
),
med AS (SELECT PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY orders) AS median_orders FROM m),
flagged AS (
    -- Edge months of the dataset are tiny; flag them so charts and MoM growth can ignore them
    SELECT m.*, (m.orders < 0.1 * med.median_orders) AS is_low_volume_month
    FROM m CROSS JOIN med
)
SELECT
    year_month,
    orders,
    customers,
    ROUND(revenue, 2)                                     AS revenue,
    ROUND(revenue / orders, 2)                            AS aov,
    CASE WHEN is_low_volume_month OR LAG(is_low_volume_month) OVER w THEN NULL
         ELSE ROUND(100.0 * (revenue - LAG(revenue) OVER w)
                    / NULLIF(LAG(revenue) OVER w, 0), 1)
    END                                                   AS revenue_mom_pct,
    ROUND(avg_review, 2)                                  AS avg_review,
    ROUND(100 * late_rate, 1)                             AS late_pct,
    ROUND(avg_delivery_days, 1)                           AS avg_delivery_days,
    is_low_volume_month
FROM flagged
WINDOW w AS (ORDER BY year_month);

-- ------------------------------------------------- RFM segmentation
CREATE VIEW mart.v_customer_rfm AS
WITH valid AS (
    SELECT f.*, c.customer_unique_id, c.state
    FROM dw.fact_orders f
    JOIN dw.dim_customer c USING (customer_id)
    WHERE f.order_status NOT IN ('canceled', 'unavailable')
),
ref AS (SELECT MAX(purchase_ts)::DATE + 1 AS ref_date FROM valid),
cust AS (
    SELECT
        customer_unique_id,
        MODE() WITHIN GROUP (ORDER BY state)  AS customer_state,
        MIN(purchase_ts)::DATE                AS first_order_date,
        MAX(purchase_ts)::DATE                AS last_order_date,
        COUNT(DISTINCT order_id)              AS order_count,
        -- Purchase days, not orders: same-day orders are one split basket, not a return visit
        COUNT(DISTINCT purchase_ts::DATE)     AS frequency,
        ROUND(SUM(order_value), 2)            AS monetary
    FROM valid
    GROUP BY customer_unique_id
),
scored AS (
    SELECT
        cust.*,
        ref.ref_date - cust.last_order_date              AS recency_days,
        NTILE(5) OVER (ORDER BY cust.last_order_date)    AS r_score,   -- 5 = most recent
        -- Most customers buy once, so quintiles on frequency are meaningless; use fixed bands
        CASE WHEN frequency >= 3 THEN 5 WHEN frequency = 2 THEN 3 ELSE 1 END AS f_score,
        NTILE(5) OVER (ORDER BY cust.monetary)           AS m_score    -- 5 = highest spend
    FROM cust CROSS JOIN ref
)
SELECT
    scored.*,
    CONCAT(r_score, f_score, m_score) AS rfm_code,
    CASE
        WHEN r_score >= 4 AND f_score >= 3 THEN 'Champions'
        WHEN f_score >= 3                  THEN 'Loyal Customers'
        WHEN r_score >= 4 AND m_score >= 4 THEN 'Promising Big Spenders'
        WHEN r_score >= 4                  THEN 'New Customers'
        WHEN r_score <= 2 AND m_score >= 4 THEN 'At Risk (High Value)'
        WHEN r_score <= 2                  THEN 'Hibernating'
        ELSE 'Need Attention'
    END AS segment
FROM scored;

-- ------------------------------------------------ cohort retention
CREATE VIEW mart.v_cohort_retention AS
WITH valid AS (
    SELECT c.customer_unique_id, f.purchase_ts
    FROM dw.fact_orders f
    JOIN dw.dim_customer c USING (customer_id)
    WHERE f.order_status NOT IN ('canceled', 'unavailable')
),
firsts AS (
    SELECT customer_unique_id, DATE_TRUNC('month', MIN(purchase_ts))::DATE AS cohort_month
    FROM valid GROUP BY customer_unique_id
),
activity AS (
    SELECT DISTINCT customer_unique_id, DATE_TRUNC('month', purchase_ts)::DATE AS activity_month
    FROM valid
),
sizes AS (SELECT cohort_month, COUNT(*) AS cohort_size FROM firsts GROUP BY cohort_month),
data_end AS (SELECT MAX(purchase_ts)::DATE AS last_date FROM valid),
active AS (
    SELECT fi.cohort_month, a.activity_month, COUNT(*) AS active_customers
    FROM activity a
    JOIN firsts fi USING (customer_unique_id)
    GROUP BY fi.cohort_month, a.activity_month
),
grid AS (   -- every cohort x every month up to the data end, so months with no buyers show 0
    SELECT s.cohort_month, s.cohort_size, gs::DATE AS activity_month
    FROM sizes s
    CROSS JOIN data_end de
    CROSS JOIN LATERAL generate_series(s.cohort_month::TIMESTAMP,
                                       DATE_TRUNC('month', de.last_date::TIMESTAMP),
                                       INTERVAL '1 month') gs
)
SELECT
    TO_CHAR(g.cohort_month, 'YYYY-MM')                                    AS cohort_month,
    ((EXTRACT(YEAR  FROM g.activity_month) - EXTRACT(YEAR  FROM g.cohort_month)) * 12
     + EXTRACT(MONTH FROM g.activity_month) - EXTRACT(MONTH FROM g.cohort_month))::INT AS month_number,
    g.cohort_size,
    COALESCE(ac.active_customers, 0)                                      AS active_customers,
    ROUND(100.0 * COALESCE(ac.active_customers, 0) / g.cohort_size, 2)    AS retention_pct,
    -- FALSE for a month the data does not fully cover (the data ends in early Sept 2018)
    (g.activity_month + INTERVAL '1 month' - INTERVAL '1 day')::DATE <= de.last_date AS is_complete
FROM grid g
CROSS JOIN data_end de
LEFT JOIN active ac ON ac.cohort_month = g.cohort_month AND ac.activity_month = g.activity_month;

-- ------------------------------------------------ seller performance
CREATE VIEW mart.v_seller_performance AS
WITH valid_orders AS (
    SELECT order_id, review_score, is_late
    FROM dw.fact_orders
    WHERE order_status NOT IN ('canceled', 'unavailable')
),
seller_items AS (
    SELECT i.seller_id, COUNT(*) AS items, SUM(i.price) AS revenue, SUM(i.freight_value) AS freight
    FROM dw.fact_order_items i JOIN valid_orders USING (order_id)
    GROUP BY i.seller_id
),
seller_orders AS (   -- review & lateness counted once per order, not per item
    SELECT so.seller_id,
           COUNT(*)                AS orders,
           AVG(vo.review_score)    AS avg_review,
           AVG(CASE WHEN vo.is_late THEN 1.0 WHEN NOT vo.is_late THEN 0.0 END) AS late_rate
    FROM (SELECT DISTINCT seller_id, order_id FROM dw.fact_order_items) so
    JOIN valid_orders vo USING (order_id)
    GROUP BY so.seller_id
)
SELECT
    s.seller_id,
    s.state                                  AS seller_state,
    s.city                                   AS seller_city,
    so.orders,
    si.items,
    ROUND(si.revenue, 2)                     AS item_revenue,     -- item prices, no freight
    ROUND(si.freight, 2)                     AS freight,
    ROUND(so.avg_review, 2)                  AS avg_review,
    ROUND(100 * so.late_rate, 1)             AS late_pct,
    RANK() OVER (ORDER BY si.revenue DESC)   AS item_revenue_rank,
    ROUND(100.0 * SUM(si.revenue) OVER (ORDER BY si.revenue DESC, s.seller_id ROWS UNBOUNDED PRECEDING)
                / SUM(si.revenue) OVER (), 2) AS cumulative_item_revenue_pct
FROM seller_items si
JOIN seller_orders so USING (seller_id)
JOIN dw.dim_seller s  USING (seller_id);

-- ---------------------------------------------- category performance
CREATE VIEW mart.v_category_performance AS
WITH valid_orders AS (
    SELECT order_id, review_score, is_late
    FROM dw.fact_orders
    WHERE order_status NOT IN ('canceled', 'unavailable')
),
cat_items AS (
    SELECT p.category, COUNT(*) AS items, SUM(i.price) AS revenue,
           SUM(i.freight_value) AS freight, AVG(i.price) AS avg_price
    FROM dw.fact_order_items i
    JOIN valid_orders USING (order_id)
    JOIN dw.dim_product p USING (product_id)
    GROUP BY p.category
),
cat_orders AS (
    SELECT co.category, COUNT(*) AS orders, AVG(vo.review_score) AS avg_review,
           AVG(CASE WHEN vo.is_late THEN 1.0 WHEN NOT vo.is_late THEN 0.0 END) AS late_rate
    FROM (SELECT DISTINCT p.category, i.order_id
          FROM dw.fact_order_items i JOIN dw.dim_product p USING (product_id)) co
    JOIN valid_orders vo USING (order_id)
    GROUP BY co.category
)
SELECT
    ci.category,
    co.orders,
    ci.items,
    ROUND(ci.revenue, 2)                                       AS item_revenue,   -- item prices, no freight
    ROUND(100.0 * ci.revenue / SUM(ci.revenue) OVER (), 2)     AS item_revenue_share_pct,
    ROUND(ci.avg_price, 2)                                     AS avg_item_price,
    ROUND(100.0 * ci.freight / NULLIF(ci.revenue, 0), 1)       AS freight_to_price_pct,
    ROUND(co.avg_review, 2)                                    AS avg_review,
    ROUND(100 * co.late_rate, 1)                               AS late_pct,
    RANK() OVER (ORDER BY ci.revenue DESC)                     AS item_revenue_rank
FROM cat_items ci
JOIN cat_orders co USING (category);

-- ------------------------------------------- state / region summary
CREATE VIEW mart.v_state_summary AS
SELECT
    c.state                                                          AS customer_state,
    COUNT(*)                                                         AS orders,
    COUNT(DISTINCT c.customer_unique_id)                             AS customers,
    ROUND(SUM(f.order_value), 2)                                     AS revenue,
    ROUND(SUM(f.order_value) / COUNT(*), 2)                          AS aov,
    ROUND(AVG(f.delivery_days), 1)                                   AS avg_delivery_days,
    ROUND(100 * AVG(CASE WHEN f.is_late THEN 1.0 WHEN NOT f.is_late THEN 0.0 END), 1) AS late_pct,
    ROUND(AVG(f.review_score), 2)                                    AS avg_review,
    ROUND(100.0 * SUM(f.freight_value) / NULLIF(SUM(f.items_value), 0), 1) AS freight_to_price_pct
FROM dw.fact_orders f
JOIN dw.dim_customer c USING (customer_id)
WHERE f.order_status NOT IN ('canceled', 'unavailable')
GROUP BY c.state;
