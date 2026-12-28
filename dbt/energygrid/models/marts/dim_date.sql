select
    d::date as date,
    extract(year from d)::int as year,
    extract(month from d)::int as month_number,
    to_char(d, 'Mon') as month_name,
    to_char(d, 'YYYY-MM') as year_month,
    extract(isodow from d)::int as weekday_number,
    to_char(d, 'Dy') as weekday_name,
    extract(isodow from d) >= 6 as is_weekend
from generate_series(
    (select min(local_date) from {{ ref('stg_grid_hour') }}),
    (select max(local_date) from {{ ref('stg_grid_hour') }}),
    interval '1 day'
) as d
