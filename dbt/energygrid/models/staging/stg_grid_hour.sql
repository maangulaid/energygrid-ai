-- One row per hour with Texas local time and a plain-language quality flag.
select
    region_id,
    timestamp_utc,
    timestamp_utc at time zone 'America/Chicago' as local_time,
    (timestamp_utc at time zone 'America/Chicago')::date as local_date,
    extract(hour from timestamp_utc at time zone 'America/Chicago')::int as local_hour,
    demand_mw,
    eia_day_ahead_forecast_mw as ercot_forecast_mw,
    generation_mw,
    interchange_mw,
    gen_coal_mw, gen_gas_mw, gen_nuclear_mw, gen_hydro_mw,
    gen_solar_mw, gen_wind_mw, gen_battery_mw,
    case
        when demand_mw is null then 'missing'
        when demand_imputed_mw is not null then 'filled_by_eia'
        when demand_raw_mw is null then 'not_reported'
        else 'reported'
    end as quality_flag
from {{ source('raw', 'grid_hour') }}
