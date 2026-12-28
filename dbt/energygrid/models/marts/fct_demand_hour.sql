select
    timestamp_utc, local_time, local_date, local_hour,
    demand_mw, ercot_forecast_mw, generation_mw, interchange_mw, quality_flag,
    demand_mw - lag(demand_mw, 24) over (order by timestamp_utc) as change_vs_prior_day_mw
from {{ ref('stg_grid_hour') }}
