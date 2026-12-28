# Data card

Checked 2026-12-28.

| Source | What | Grain | Licence |
|---|---|---|---|
| EIA-930 `EIA930_BALANCE` six-month files | ERCOT demand, day-ahead forecast, generation by fuel, interchange | hourly | US public domain |
| Open-Meteo previous-runs API, `ecmwf_ifs025` | temperature, dew point, wind forecast 1-4 days ahead | hourly, 8 cities | CC BY 4.0 |
| US Census Vintage 2024 county population | weights for the 8 cities | yearly | US public domain |

## Coverage
- Grid: 26,208 hours, 2024-01-01 to 2026-12-27 (Texas time), no missing timestamps. 24 of them have
  no demand value. They stay empty and are not scored.
- 24 hours carry a value filled in by EIA (`quality_flag = filled_by_eia`).
- Weather: complete from 2024-03-04, except 131 hours of 1-day-ahead dew point.

## Time
- EIA labels the **end** of the hour in UTC (`UTC Time at End of Hour`). Everything here is stored as
  the **beginning** of the hour in UTC. Local time is used only for features and display.
- dbt tests that every Texas day has 23, 24 or 25 hours, so a clock-change bug fails the build.

## Things to know
- **Demand is the corrected series** (`Demand (MW) (Adjusted)`). A live system would see the first
  published value, which can differ slightly. This makes the backtest a little kinder than real life.
- **Reporting lag is an assumption.** At 09:00 only demand up to 23:00 the evening before is used.
- **One weather model is pinned.** Open-Meteo's default mixes models: its 1-day forecasts were about
  1.7 degC cooler than its 2-day forecasts for the same hours. ECMWF showed no such jump.
- EIA split solar and wind into "with" and "without battery" columns in mid-2024. They are added up.

## City weights
County population of each city's main county, in
[`weather_locations.csv`](../dbt/energygrid/seeds/weather_locations.csv).
