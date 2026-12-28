select timestamp_utc, demand_mw from {{ ref('fct_demand_hour') }}
where demand_mw not between 20000 and 120000
