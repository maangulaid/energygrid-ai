-- Accuracy recomputed in SQL. tests/ checks it against the numbers Python published.
with fair as (
    -- keep only hours that every model in the comparison has
    select
        *,
        count(predicted_mw) over (partition by issued_at, target_at) as models_present,
        count(predicted_mw) filter (where model <> 'ercot_day_ahead')
            over (partition by issued_at, target_at) as own_models_present
    from {{ ref('stg_prediction') }}
    where actual_mw is not null
)
select
    period,
    'all_72_hours' as scope,
    model,
    count(*) as hours,
    avg(abs(predicted_mw - actual_mw)) as mae_mw,
    sum(abs(predicted_mw - actual_mw)) / sum(actual_mw) as wape,
    avg(predicted_mw - actual_mw) as bias_mw,
    avg((actual_mw between lower_mw and upper_mw)::int)::float as interval_coverage
from fair
where model <> 'ercot_day_ahead' and own_models_present = 4
group by period, model
union all
select
    period, 'next_day', model, count(*),
    avg(abs(predicted_mw - actual_mw)),
    sum(abs(predicted_mw - actual_mw)) / sum(actual_mw),
    avg(predicted_mw - actual_mw),
    avg((actual_mw between lower_mw and upper_mw)::int)::float
from fair
where is_next_day and models_present = 5
group by period, model
