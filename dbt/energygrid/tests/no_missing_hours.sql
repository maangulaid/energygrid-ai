-- Fails if any hour is absent between the first and last hour.
select t
from generate_series(
    (select min(timestamp_utc) from {{ ref('fct_demand_hour') }}),
    (select max(timestamp_utc) from {{ ref('fct_demand_hour') }}),
    interval '1 hour'
) as t
left join {{ ref('fct_demand_hour') }} as f on f.timestamp_utc = t
where f.timestamp_utc is null
