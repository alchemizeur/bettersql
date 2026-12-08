-- one row per customer: their latest order, plus every archived latest order

WITH
latest_order_per_customer AS ( -- one row per customer: their most recent order
SELECT DISTINCT ON (customer_id)
    customer_id
    , order_id
    , COALESCE(order_total, 0) order_total
FROM
    orders
ORDER BY
    customer_id
    , ordered_at DESC
)
SELECT
    customer_id
    , order_id
    , order_total
FROM
    latest_order_per_customer
-- archived_latest_orders never shares rows with orders, so UNION ALL can't add duplicates
UNION ALL
SELECT
    customer_id
    , order_id
    , order_total
FROM
    archived_latest_orders
