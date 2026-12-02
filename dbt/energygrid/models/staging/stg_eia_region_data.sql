-- Typed EIA region data: hour-ending label -> hour-beginning UTC; latest revision per key.
with ranked as (
    select
        respondent,
        (to_timestamp(period, 'YYYY-MM-DD"T"HH24') at time zone 'UTC') - interval '1 hour'
            as timestamp_utc,
        type,
        value::numeric as value_mwh,
        value_units,
        ingested_at,
        row_number() over (
            partition by respondent, period, type order by ingested_at desc
        ) as rn,
        count(*) over (partition by respondent, period, type) as versions_seen
    from {{ source('raw', 'eia_region_data') }}
)
select respondent, timestamp_utc, type, value_mwh, value_units, ingested_at, versions_seen
from ranked
where rn = 1
