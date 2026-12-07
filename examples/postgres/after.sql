-- one row per customer: their latest order, plus every archived latest order
(SELECT DISTINCT ON (customer_id)
    customer_id
    , order_id
    , COALESCE(order_total, 0) AS order_total
FROM orders
ORDER BY customer_id, ordered_at DESC)
-- archived_latest_orders never shares rows with orders, so UNION ALL can't add duplicates
UNION ALL
SELECT
    customer_id
    , order_id
    , order_total
FROM archived_latest_orders
