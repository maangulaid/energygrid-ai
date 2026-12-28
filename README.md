<div align="center">

# ⚡ EnergyGrid AI

**Leakage-safe electricity demand forecasting and grid analytics for ERCOT, built end to end on public data.**

Ingestion → warehouse → ML → API → dashboard, benchmarked against the grid operator's own day-ahead forecast.

[![CI](https://github.com/maangulaid/energygrid-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/maangulaid/energygrid-ai/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Status](https://img.shields.io/badge/status-v1.0-blue)

</div>

![Dashboard: 72-hour Texas demand forecast](docs/screenshots/dashboard.png)

---

## Why this project exists

A regional energy analyst needs to answer three questions every morning:

1. **How much electricity will we need over the next 24–72 hours,** and how sure are we?
2. **How is the grid trending:** demand, generation mix, interchange?
3. **Was anything unusual,** and is it a data problem or something real?

EnergyGrid AI is a **decision-support** platform that answers them using public
[EIA-930](https://www.eia.gov/opendata/) hourly grid data and [Open-Meteo](https://open-meteo.com/) weather.
It is **not** a grid control system or a safety-critical operational forecast.

## What makes it rigorous

| Principle | How it's enforced |
|---|---|
| **No look-ahead leakage** | Every forecast is built "as of" its issue time: only demand up to 11 PM the evening before, only weather *forecasts issued before* that time (with 6 hours allowed for publishing), plus calendar data. |
| **Proven, not claimed** | A CI **time-travel test** scrambles all demand and unpublished weather after the cutoff and asserts that no model input changes. |
| **Real-world benchmark** | Models are compared to seasonal-naive baselines **and** to the balancing authority's own day-ahead forecast published by EIA. |
| **Honest evaluation** | Chronological train / validation / untouched test split, rolling-origin backtests, error by horizon and at peak hour, interval coverage. Results are published even where the model loses. |
| **Production hygiene** | Repeatable loads, DST-safe UTC timestamps, dbt data tests, typed code, CI. Accuracy is computed twice, in Python and in SQL, and the two must agree. |

## Architecture

```mermaid
flowchart LR
    EIA[EIA-930 public files<br/>hourly demand + generation] --> ING[Python ingestion]
    OM[Open-Meteo<br/>ECMWF forecasts as issued] --> ING
    ING --> FEAT[As-of feature builder]
    FEAT --> BT[Monthly refit + backtest]
    BT --> LIVE[72-hour forecast]
    ING --> PG[(PostgreSQL<br/>raw → staging → marts via dbt)]
    BT --> PG
    PG --> PBI[Power BI tables]
    LIVE --> API[FastAPI]
    LIVE --> WEB[Dashboard]
```

Nothing is trained inside an HTTP request. The API only reads published results.

## Forecasting setup

| | |
|---|---|
| Region | ERCOT (EIA respondent `ERCO`, region `TEX`) — more regions after v1.0 |
| Issue time | Daily, 09:00 America/Chicago |
| Horizon | Hourly, T+1 … T+72 h (24 h and 72 h products) |
| Baselines | Previous-day same hour · previous-week same hour · EIA day-ahead forecast (`DF`) |
| Models | Ridge regression · XGBoost (one model for all 72 hours, hours ahead is a feature) |
| Uncertainty | 80% range from the model's own errors over the previous 120 days |
| Metrics | MAE (MW), RMSE, WAPE, error by horizon, daily-peak error, interval coverage |
| Unusual hours | Robust (median/MAD) error score, tested with planted errors |

## Results

The design was chosen on July-December 2025 and committed **before** 2026 was scored
([729735c](https://github.com/maangulaid/energygrid-ai/commit/729735c)). 2026 is the untouched
test year: 358 daily forecasts from January 1 to December 24.

**All 72 hours ahead**

| Model | MAE (MW) | WAPE | Daily-peak MAE (MW) |
|---|---|---|---|
| Repeat last week | 4,377 | 7.5% | 5,303 |
| Repeat last day | 3,553 | 6.1% | 4,030 |
| Ridge regression | 3,104 | 5.3% | 3,378 |
| **XGBoost** | **1,610** | **2.8%** | **1,944** |

XGBoost's error is 55% lower than the best simple baseline. Its 80% range contained the real
value 81.1% of the time.

**Next calendar day, compared with ERCOT's own forecast**

| Model | MAE (MW) | WAPE | Daily-peak MAE (MW) |
|---|---|---|---|
| **ERCOT day-ahead** | **986** | **1.7%** | **1,188** |
| XGBoost | 1,581 | 2.7% | 2,098 |
| Repeat last day | 3,546 | 6.1% | 4,379 |

**ERCOT's forecast is better, and that is the expected result.** ERCOT has far more weather
stations, live meter data and knowledge of large customers. EIA also does not say what time
ERCOT's forecast was made, so it may have had newer information.

Numbers come from [`reports/metrics.json`](reports/metrics.json). Known limits are in the
[model card](docs/model_card.md).

## Quickstart

```bash
git clone https://github.com/maangulaid/energygrid-ai.git
cd energygrid-ai
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev,db,dbt,local-db]"

energygrid ingest grid                # hourly ERCOT data since 2024, no API key needed
energygrid ingest weather-forecasts   # forecasts as issued, 8 Texas cities
energygrid backtest                   # refit monthly, score 2025 and 2026 (about 1 minute)
energygrid detect                     # find unusual hours
energygrid predict                    # next 72 hours
energygrid dashboard                  # write the dashboard data

python scripts/local_warehouse.py     # PostgreSQL + dbt, no Docker needed
python -m http.server 8080 --directory docs        # dashboard at http://localhost:8080
uvicorn energygrid.api.main:app       # API docs at http://localhost:8000/docs
pytest                                # all tests
```

`energygrid refresh` later pulls the newest data and makes a new forecast.

## Repository layout

```
src/energygrid/
  sources/      EIA and Open-Meteo clients
  features/     as-of (issue-time) feature builder, calendar features
  models/       baselines, ridge, XGBoost, intervals
  evaluation/   metrics and the monthly-refit backtest
  anomaly/      unusual-hour detector
  api/          FastAPI service
  warehouse.py  PostgreSQL loader
dbt/energygrid/ staging and marts models with tests
migrations/     raw tables
powerbi/        mart tables as CSV, with a report guide
reports/        published metrics
docs/           dashboard, ADRs, data card, model card, runbook
tests/          unit, leakage and PostgreSQL + dbt integration tests
```

## Not built, on purpose

No Airflow, Spark, MLflow or deep learning. One region, one daily run and two models do not need
them. The original [master plan](docs/MASTER_PLAN.md) lists what was considered.

## Documentation

- [Master plan](docs/MASTER_PLAN.md)
- [Architecture](docs/architecture.md)
- [Architecture decision records](docs/decisions/)
- [Data card](docs/data_card.md)
- [Model card](docs/model_card.md)
- [Runbook](docs/runbook.md)
- [Power BI guide](powerbi/README.md)

## Data sources and attribution

- U.S. Energy Information Administration, [EIA-930 Hourly Electric Grid Monitor](https://www.eia.gov/electricity/gridmonitor/). Public domain U.S. government data.
- Weather data by [Open-Meteo.com](https://open-meteo.com/), licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Disclaimer

For analysis and education only. Forecasts are not operational guidance and must not be used
for grid control, trading or safety-critical decisions.

## How it was built

Built with Claude Code as a coding partner. Commits it helped write are marked.

## License

[MIT](LICENSE)
