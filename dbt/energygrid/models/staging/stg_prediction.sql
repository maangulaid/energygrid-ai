-- Predictions reshaped to one row per model, joined to what really happened.
select
    p.issued_at,
    p.target_at,
    p.horizon_h,
    p.is_next_day,
    m.model,
    m.predicted_mw,
    case when m.model = 'xgboost' then p.lower_mw end as lower_mw,
    case when m.model = 'xgboost' then p.upper_mw end as upper_mw,
    g.demand_mw as actual_mw,
    g.local_date,
    g.local_hour,
    {{ period_name('p.issued_at') }} as period
from {{ source('raw', 'backtest_prediction') }} as p
cross join lateral (
    values
        ('naive_day', p.naive_day),
        ('naive_week', p.naive_week),
        ('ridge', p.ridge),
        ('xgboost', p.xgboost),
        ('ercot_day_ahead', p.ercot_day_ahead)
) as m (model, predicted_mw)
join {{ ref('stg_grid_hour') }} as g on g.timestamp_utc = p.target_at
