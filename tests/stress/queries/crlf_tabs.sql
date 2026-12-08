select	c.customer_id,
	c.name
from customers c
where c.customer_id < 4
order by 1
