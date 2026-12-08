select /* lead */ c.customer_id, -- the id
 c.name /* name, here */ , c.region -- region (west)
from customers c -- table
/* where 1 = 0 */ where c.customer_id < 5 -- small
order by 1