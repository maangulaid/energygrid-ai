<div align="center">

# ⚡ EnergyGrid AI

**Leakage-safe electricity demand forecasting and grid analytics for ERCOT, built end to end on public data.**

Ingestion → warehouse → ML → model registry → API → dashboard, benchmarked against the grid operator's own day-ahead forecast.

[![CI](https://github.com/maangulaid/energygrid-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/maangulaid/energygrid-ai/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Status](https://img.shields.io/badge/status-M1%20foundations-orange)

</div>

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
| **No look-ahead leakage** | Every forecast is built "as of" its issue time: only demand already *published* by EIA (measured reporting lag), only weather *forecasts issued before* that time, plus calendar data. |
| **Proven, not claimed** | A CI **time-travel test** scrambles all data after the cutoff and asserts the forecast doesn't change by a single bit. |
| **Real-world benchmark** | Models are compared to seasonal-naive baselines **and** to the balancing authority's own day-ahead forecast published by EIA. |
| **Honest evaluation** | Chronological train / validation / untouched test split, rolling-origin backtests, error by horizon and at peak hour, interval coverage. Results are published even where the model loses. |
| **Production hygiene** | Append-only raw zone, idempotent upserts with revision tracking, quarantine instead of silent drops, DST-safe UTC timestamps, typed code, CI. |

## Architecture

```mermaid
flowchart LR
    EIA[EIA API v2<br/>EIA-930 hourly] --> ING[Python ingestion<br/>retries · watermarks]
    OM[Open-Meteo<br/>observed + as-issued forecasts] --> ING
    ING --> RAW[(Raw zone<br/>gzip JSON + manifest)]
    RAW --> VAL{Validate<br/>pandera}
    VAL -- bad rows --> Q[(Quarantine)]
    VAL --> PG[(PostgreSQL<br/>raw → staging → marts via dbt)]
    PG --> FEAT[As-of feature builder]
    FEAT --> TRAIN[Train + backtest] --> MLF[(MLflow<br/>registry)]
    MLF --> PRED[Daily batch inference]
    PRED --> PG
    PG --> API[FastAPI<br/>read-only] --> WEB[Next.js dashboard]
```

Training never runs inside an HTTP request. The API uses a read-only database role.

## Forecasting setup

| | |
|---|---|
| Region | ERCOT (EIA respondent `ERCO`, region `TEX`) — more regions after v1.0 |
| Issue time | Daily, 09:00 America/Chicago |
| Horizon | Hourly, T+1 … T+72 h (24 h and 72 h products) |
| Baselines | Previous-day same hour · previous-week same hour · EIA day-ahead forecast (`DF`) |
| Models | Ridge regression · XGBoost global direct model (horizon as a feature) |
| Uncertainty | Conformal / residual-quantile intervals by horizon, with empirical coverage reported |
| Metrics | MAE (MW), RMSE, WAPE, error by horizon, peak-hour error, skill vs best baseline |
| Anomalies | Robust residual (MAD) scores, evaluated on injected anomalies |

## Results

> 🚧 **Not yet available.** Results are published here once the untouched test year has been
> evaluated (milestone M4). No numbers are shown until they are real.

| Model | MAE (MW) | WAPE | Peak-hour MAE | 80% PI coverage |
|---|---|---|---|---|
| Seasonal naive (day) | — | — | — | — |
| Seasonal naive (week) | — | — | — | — |
| EIA day-ahead forecast | — | — | — | — |
| Ridge | — | — | — | — |
| XGBoost | — | — | — | — |

## Quickstart

```bash
git clone https://github.com/maangulaid/energygrid-ai.git
cd energygrid-ai
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env          # then add your free EIA API key
pytest                        # unit, DST and leakage tests
energygrid info
energygrid ingest eia-sample --days 7        # pull a week of ERCOT data into ./data/raw
energygrid ingest weather-sample --days 7
uvicorn energygrid.api.main:app --reload     # http://localhost:8000/docs
```

Full local stack (Postgres + MLflow + API):

```bash
docker compose up -d --build
```

## Repository layout

```
src/energygrid/
  sources/      EIA + Open-Meteo clients (retries, pagination, no secrets in logs)
  ingest/       append-only raw store + manifest
  features/     as-of (issue-time) feature builder, calendar features
  models/       baselines, linear, gradient boosting, intervals
  evaluation/   metrics, splits, rolling-origin backtests
  api/          FastAPI service
dbt/energygrid/ staging and marts models + tests
migrations/     database schema
notebooks/      source exploration, EDA, modelling (jupytext .py)
docs/           master plan, ADRs, data card, model card, runbook
tests/          unit, leakage and integration tests
web/            Next.js dashboard (M5)
```

## Roadmap

- [x] **M1** Foundations: repo, tooling, CI, source clients, DST and leakage tests
- [ ] **M2** Incremental ingestion and backfill, validation, warehouse, idempotency
- [ ] **M3** EDA, leakage-safe features, baselines, rolling-origin evaluation
- [ ] **M4** Ridge + XGBoost, intervals, MLflow registry, batch inference, test-set results
- [ ] **M5** FastAPI endpoints and Next.js dashboard
- [ ] **M6** Orchestration, benchmark, deployment, demo video

Full plan: [docs/MASTER_PLAN.md](docs/MASTER_PLAN.md) · Decisions: [docs/decisions/](docs/decisions/)

## Documentation

- [Master plan](docs/MASTER_PLAN.md)
- [Architecture](docs/architecture.md)
- [Architecture decision records](docs/decisions/)
- [Data card](docs/data_card.md)
- [Model card](docs/model_card.md)
- [Runbook](docs/runbook.md)

## Data sources and attribution

- U.S. Energy Information Administration, [Open Data API](https://www.eia.gov/opendata/) (EIA-930 Hourly Electric Grid Monitor). Public domain U.S. government data.
- Weather data by [Open-Meteo.com](https://open-meteo.com/), licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Disclaimer

For analysis and education only. Forecasts are not operational guidance and must not be used
for grid control, trading or safety-critical decisions.

## License

[MIT](LICENSE)
