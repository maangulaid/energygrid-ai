select
    a.timestamp_utc, g.local_time, g.local_date, g.local_hour,
    a.actual_mw, a.expected_mw, a.actual_mw - a.expected_mw as gap_mw, a.score, g.quality_flag
from {{ source('raw', 'demand_anomaly') }} as a
join {{ ref('stg_grid_hour') }} as g using (timestamp_utc)
