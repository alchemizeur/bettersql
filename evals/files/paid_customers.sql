select c.id, c.name, sum(p.amount) as total
from customers c
left join payments p on p.customer_id = c.id
where p.status = 'paid' and c.email != null
group by c.id, c.name
order by 3 desc
