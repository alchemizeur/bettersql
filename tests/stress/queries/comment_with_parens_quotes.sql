select c.customer_id -- it's (weird) "really"
, c.name /* ) ( ' */
from customers c where c.customer_id = 1