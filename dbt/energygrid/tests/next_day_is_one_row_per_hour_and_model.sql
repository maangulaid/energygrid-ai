select target_at, model, count(*)
from {{ ref('fct_next_day_forecast') }}
group by target_at, model
having count(*) > 1
