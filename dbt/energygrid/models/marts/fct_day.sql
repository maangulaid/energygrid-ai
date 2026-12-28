-- One row per Texas day: energy, peak and when the peak happened.
with ranked as (
    select
        *,
        row_number() over (partition by local_date order by demand_mw desc nulls last) as peak_rank
    from {{ ref('stg_grid_hour') }}
)
select
    local_date,
    sum(demand_mw) / 1000.0 as demand_gwh,
    max(demand_mw) as peak_mw,
    max(local_hour) filter (where peak_rank = 1) as peak_hour_local,
    count(demand_mw) as hours_reported,
    max(gen_wind_mw + gen_solar_mw) as max_wind_solar_mw,
    sum(gen_wind_mw + gen_solar_mw) / nullif(sum(demand_mw), 0) as wind_solar_share_of_demand
from ranked
group by local_date
