# Architecture

| Step | Command | Reads | Writes |
|---|---|---|---|
| Grid data | `energygrid ingest grid` | EIA-930 six-month files | `data/processed/grid.parquet` |
| Weather | `energygrid ingest weather-forecasts` | Open-Meteo previous runs (ECMWF) | `weather.parquet` |
| Backtest | `energygrid backtest` | both files | `backtest.parquet`, `reports/metrics.json` |
| Unusual hours | `energygrid detect` | `backtest.parquet` | `anomalies.parquet` |
| Forecast | `energygrid predict` | both files + recent errors | `live_forecast.parquet` |
| Warehouse | `energygrid load-warehouse` + `dbt build` | processed files | PostgreSQL `raw`, `staging`, `marts` |
| Publish | `energygrid dashboard` | all of the above | `docs/data/dashboard.json` |

## Boundaries
- **`features/builder.py` is the only path from data to a model.** It enforces the cutoff.
- **Models train from Parquet; the warehouse serves analysis.** dbt recomputes the accuracy table in
  SQL and `scripts/local_warehouse.py` stops if it differs from Python.
- **The API and the dashboard read one published file.** They never train or query raw data.
- **The dashboard is a snapshot.** It changes when the pipeline is run and the file is published.
