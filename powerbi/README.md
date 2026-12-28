# Power BI report guide

The tables in `data/` are the dbt marts. They are ready to load, with no cleaning needed.

## 1. Load
Get data > Text/CSV, and load `dim_date`, `fct_day`, `fct_next_day_forecast`, `fct_generation_day`,
`fct_accuracy`. Check that `date` and `local_date` have the type Date.

## 2. Relationships (Model view)
Drag `dim_date[date]` to `local_date` in `fct_day`, `fct_next_day_forecast` and `fct_generation_day`.
Each one should be one-to-many with a single filter direction. Leave `fct_accuracy` unconnected.
Mark `dim_date` as the date table.

## 3. Measures
```DAX
Average Miss MW = AVERAGE ( fct_next_day_forecast[abs_error_mw] )

Miss % of Demand =
DIVIDE ( SUM ( fct_next_day_forecast[abs_error_mw] ), SUM ( fct_next_day_forecast[actual_mw] ) )

Model Miss MW =
CALCULATE ( [Average Miss MW], fct_next_day_forecast[model] = "xgboost" )

ERCOT Miss MW =
CALCULATE ( [Average Miss MW], fct_next_day_forecast[model] = "ercot_day_ahead" )

Peak Demand MW = MAX ( fct_day[peak_mw] )

Demand GWh = SUM ( fct_day[demand_gwh] )

Demand GWh Last Year =
CALCULATE ( [Demand GWh], SAMEPERIODLASTYEAR ( dim_date[date] ) )

Demand Growth % = DIVIDE ( [Demand GWh] - [Demand GWh Last Year], [Demand GWh Last Year] )
```

## 4. Pages
1. **Overview:** cards for Peak Demand, Demand Growth %, Model Miss, ERCOT Miss. Line of demand by month.
2. **Accuracy:** bar chart of Miss % of Demand by `model`. Slicers for `period` and month.
3. **Generation:** stacked column of `generation_gwh` by month and `fuel`.

## 5. Check it
Set `period` to `test`. Model Miss should show about 1,581 MW and ERCOT Miss about 986 MW, the same as
the README. If not, a relationship or a filter is wrong.
