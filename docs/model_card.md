# Model card: ERCOT hourly demand forecaster

> Template. Filled in during M4 with real results only.

- **Intended use:** decision support for analysts; next 24–72 hourly demand with intervals.
- **Out of scope:** grid control, dispatch, trading, safety-critical operations.
- **Inputs:** demand available at the data cutoff; weather forecasts issued at or before issue time; calendar.
- **Training data:** _date range, row count, data fingerprint (MLflow)._
- **Evaluation:** _validation and untouched test results by horizon, peak hour, season; interval coverage._
- **Baselines:** seasonal naive (day, week), EIA day-ahead forecast.
- **Limitations:** extreme events (e.g. Uri 2021), load growth drift, data revisions.
- **Monitoring:** rolling MAE vs expected; feature drift (PSI); data freshness.
- **Version history:** _registry aliases and promotion decisions._
