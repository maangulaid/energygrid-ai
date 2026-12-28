-- Clock changes give 23 and 25 hour days. Anything else means a time zone bug.
-- The first and last day can be partial.
select local_date, count(*) as n
from {{ ref('fct_demand_hour') }}
where local_date > (select min(local_date) from {{ ref('fct_demand_hour') }})
  and local_date < (select max(local_date) from {{ ref('fct_demand_hour') }})
group by local_date
having count(*) not in (23, 24, 25)
