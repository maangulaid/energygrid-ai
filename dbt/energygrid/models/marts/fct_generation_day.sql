-- Energy by fuel per day. Battery can be negative because charging counts against it.
select
    g.local_date,
    f.fuel,
    sum(f.mw) / 1000.0 as generation_gwh,
    count(f.mw) as hours_reported
from {{ ref('stg_grid_hour') }} as g
cross join lateral (
    values
        ('Gas', g.gen_gas_mw), ('Coal', g.gen_coal_mw), ('Nuclear', g.gen_nuclear_mw),
        ('Wind', g.gen_wind_mw), ('Solar', g.gen_solar_mw), ('Hydro', g.gen_hydro_mw),
        ('Battery', g.gen_battery_mw)
) as f (fuel, mw)
where f.mw is not null
group by g.local_date, f.fuel
