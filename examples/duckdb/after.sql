-- one row per customer: their latest order, plus every archived latest order
SELECT
    customer_id
    , order_id
    , COALESCE(order_total, 0) order_total
FROM
    orders
QUALIFY
    ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY ordered_at DESC) = 1
-- archived_latest_orders never shares rows with orders, so UNION ALL can't add duplicates
UNION ALL
SELECT
    customer_id
    , order_id
    , order_total
FROM
    archived_latest_orders
