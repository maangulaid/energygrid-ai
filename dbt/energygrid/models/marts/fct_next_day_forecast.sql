-- The next calendar day, forecast at 09:00 the morning before. One row per hour and model.
select
    issued_at, target_at, local_date, local_hour, period, model,
    predicted_mw, lower_mw, upper_mw, actual_mw,
    predicted_mw - actual_mw as error_mw,
    abs(predicted_mw - actual_mw) as abs_error_mw
from {{ ref('stg_prediction') }}
where is_next_day and actual_mw is not null and predicted_mw is not null
