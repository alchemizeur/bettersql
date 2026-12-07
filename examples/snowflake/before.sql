with orders_raw as (
    select * from orders
),
orders_clean as (
    select * from orders_raw
),
customers_unused as (
    select customer_id, region from customers
),
ranked as (
    select
        customer_id,
        order_id,
        order_total,
        ordered_at,
        row_number() over (partition by customer_id order by ordered_at desc) as rn
    from orders_clean
)
select distinct
    customer_id,
    order_id,
    case when order_total is null then 0 else order_total end as order_total
from ranked
where rn = 1
union
select customer_id, order_id, order_total from archived_latest_orders
