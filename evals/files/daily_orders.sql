select date_trunc('day', o.created_at) as day, count(*)
from orders o
where o.created_at between '2026-01-01' and '2026-01-31'
and o.customer_id not in (select customer_id from test_accounts)
group by 1
