-- =====================================================================
-- 03_analysis_queries.sql : Business questions answered in SQL
-- Each block starts with "-- @Q<nn> | <question>" so that
-- scripts/run_analysis.py can run them and write docs/analysis_results.md.
-- You can also paste any block into psql / pgAdmin / DBeaver.
-- =====================================================================

-- @Q01 | What are the headline KPIs of the business?
SELECT
    COUNT(*)                                                  AS total_orders,
    COUNT(DISTINCT customer_unique_id)                        AS total_customers,
    ROUND(SUM(order_value), 0)                                AS total_revenue_brl,
    ROUND(AVG(order_value), 2)                                AS avg_order_value_brl,
    ROUND(AVG(review_score), 2)                               AS avg_review_score,
    ROUND(100.0 * (1 - AVG(late_flag)), 1)                    AS on_time_delivery_pct,
    ROUND(AVG(delivery_days), 1)                              AS avg_delivery_days,
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY delay_days)   AS median_delay_days  -- negative = early
FROM mart.v_orders
WHERE is_valid_order = 1;

-- @Q02 | How is revenue trending month over month?
SELECT year_month, orders, revenue, aov, revenue_mom_pct
FROM mart.v_monthly_kpis
WHERE NOT is_low_volume_month
ORDER BY year_month;

-- @Q03 | Which 10 categories drive the most item revenue, and what share do they hold?
SELECT item_revenue_rank, category, orders, item_revenue, item_revenue_share_pct,
       ROUND(SUM(item_revenue_share_pct) OVER (ORDER BY item_revenue_rank), 1) AS cumulative_item_revenue_share_pct
FROM mart.v_category_performance
ORDER BY item_revenue_rank
LIMIT 10;

-- @Q04 | Where are customers concentrated, by state?
SELECT customer_state, orders, customers, revenue,
       ROUND(100.0 * orders / SUM(orders) OVER (), 1) AS order_share_pct, aov
FROM mart.v_state_summary
ORDER BY orders DESC
LIMIT 10;

-- @Q05 | Which states get the most late deliveries?
SELECT customer_state, orders, late_pct, avg_delivery_days, avg_review, freight_to_price_pct
FROM mart.v_state_summary
WHERE orders >= 100
ORDER BY late_pct DESC
LIMIT 10;

-- @Q06 | How much does a late delivery hurt the review score?
SELECT
    CASE late_flag WHEN 1 THEN 'Late' ELSE 'On time' END   AS delivery,
    COUNT(*)                                               AS orders,
    ROUND(AVG(review_score), 2)                            AS avg_review,
    ROUND(100.0 * AVG(low_review_flag), 1)                 AS pct_1_or_2_star
FROM mart.v_orders
WHERE is_valid_order = 1 AND late_flag IS NOT NULL AND review_score IS NOT NULL
GROUP BY late_flag
ORDER BY delivery;

-- @Q07 | Does review score keep falling the later an order arrives?
SELECT
    CASE
        WHEN delay_days <= -10 THEN '1. 10+ days early'
        WHEN delay_days <=   0 THEN '2. 0-9 days early'
        WHEN delay_days <=   3 THEN '3. 1-3 days late'
        WHEN delay_days <=   7 THEN '4. 4-7 days late'
        ELSE                        '5. 8+ days late'
    END                                   AS delay_bucket,
    COUNT(*)                              AS orders,
    ROUND(AVG(review_score), 2)           AS avg_review
FROM mart.v_orders
WHERE is_valid_order = 1 AND delay_days IS NOT NULL AND review_score IS NOT NULL
GROUP BY 1
ORDER BY 1;

-- @Q08 | How large and valuable is each RFM customer segment?
SELECT
    segment,
    COUNT(*)                                             AS customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)   AS pct_customers,
    ROUND(SUM(monetary), 0)                              AS revenue,
    ROUND(100.0 * SUM(monetary) / SUM(SUM(monetary)) OVER (), 1) AS pct_revenue,
    ROUND(AVG(recency_days), 0)                          AS avg_recency_days,
    ROUND(AVG(frequency), 2)                             AS avg_purchase_days
FROM mart.v_customer_rfm
GROUP BY segment
ORDER BY revenue DESC;

-- @Q09 | What share of customers come back to buy on a different day?
-- Repeat = valid orders on >= 2 different purchase dates (frequency counts purchase days)
SELECT
    COUNT(*)                                                           AS customers,
    SUM(CASE WHEN frequency > 1 THEN 1 ELSE 0 END)                     AS repeat_customers,
    ROUND(100.0 * AVG(CASE WHEN frequency > 1 THEN 1 ELSE 0 END), 2)   AS repeat_rate_pct,
    ROUND(100.0 * SUM(CASE WHEN frequency > 1 THEN monetary END) / SUM(monetary), 1) AS repeat_revenue_pct,
    SUM(CASE WHEN order_count > 1 THEN 1 ELSE 0 END)                   AS multi_order_customers,
    SUM(CASE WHEN order_count > 1 AND frequency = 1 THEN 1 ELSE 0 END) AS same_day_only_customers,
    ROUND(100.0 * SUM(CASE WHEN order_count > 1 AND frequency = 1 THEN 1 ELSE 0 END)
          / NULLIF(SUM(CASE WHEN order_count > 1 THEN 1 ELSE 0 END), 0), 1) AS split_basket_pct
FROM mart.v_customer_rfm;

-- @Q10 | How well do monthly cohorts retain in months 1-3?
SELECT
    cohort_month,
    MAX(cohort_size)                                              AS cohort_size,
    -- blank = month not fully covered by the data (is_complete = FALSE or beyond data end)
    MAX(CASE WHEN month_number = 1 AND is_complete THEN retention_pct END) AS m1_pct,
    MAX(CASE WHEN month_number = 2 AND is_complete THEN retention_pct END) AS m2_pct,
    MAX(CASE WHEN month_number = 3 AND is_complete THEN retention_pct END) AS m3_pct
FROM mart.v_cohort_retention
GROUP BY cohort_month
HAVING MAX(cohort_size) >= 100
ORDER BY cohort_month;

-- @Q11 | Who are the top 10 sellers, and how good is their service?
SELECT item_revenue_rank, LEFT(seller_id, 8) AS seller, seller_state,
       orders, item_revenue, avg_review, late_pct
FROM mart.v_seller_performance
WHERE orders >= 20
ORDER BY item_revenue_rank
LIMIT 10;

-- @Q12 | How concentrated is item revenue among sellers (Pareto check)?
WITH t AS (
    SELECT item_revenue, NTILE(5) OVER (ORDER BY item_revenue DESC) AS quintile
    FROM mart.v_seller_performance
)
SELECT
    quintile                                                  AS seller_quintile,   -- 1 = top 20%
    COUNT(*)                                                  AS sellers,
    ROUND(SUM(item_revenue), 0)                               AS item_revenue,
    ROUND(100.0 * SUM(item_revenue) / SUM(SUM(item_revenue)) OVER (), 1) AS item_revenue_share_pct
FROM t
GROUP BY quintile
ORDER BY quintile;

-- @Q13 | How do customers pay, and how often do they use instalments?
SELECT
    payment_type,
    COUNT(*)                                                    AS orders,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)          AS pct_orders,
    ROUND(AVG(order_value), 2)                                  AS aov,
    ROUND(AVG(payment_installments), 1)                         AS avg_installments,
    ROUND(100.0 * AVG(CASE WHEN payment_installments > 1 THEN 1 ELSE 0 END), 1) AS pct_multi_installment
FROM mart.v_orders
WHERE is_valid_order = 1 AND payment_type IS NOT NULL
GROUP BY payment_type
ORDER BY orders DESC;

-- @Q14 | Which categories have the heaviest freight cost relative to price?
SELECT category, orders, avg_item_price, freight_to_price_pct, avg_review
FROM mart.v_category_performance
WHERE orders >= 200
ORDER BY freight_to_price_pct DESC
LIMIT 10;

-- @Q15 | When do customers shop (day of week)?
SELECT day_of_week, day_name,
       COUNT(*)                                           AS orders,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct_orders,
       ROUND(AVG(order_value), 2)                         AS aov
FROM mart.v_orders
WHERE is_valid_order = 1
GROUP BY day_of_week, day_name
ORDER BY day_of_week;
