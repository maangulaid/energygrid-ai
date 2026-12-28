# EnergyGrid AI — Master Build Plan

> **Historical document.** This was the plan on 2026-12-02. What was really built is in the README and ADR-0007.

> Source spec: `01_ENERGYGRID_AI.md` v1.0. This plan turns that spec into an executable, portfolio-grade build.
> Status: **Planned** · Plan date: 2026-12-02 · Owner: you · Pair: Claude Code

---

## 0. How to use this document

- Sections 1–3 are the **why and the decisions**. Read once, revisit when unsure.
- Sections 4–11 are the **engineering contract** (repo, data, models, API, UI, tests, ops).
- Section 12 is the **milestone-by-milestone task list** with a Definition of Done (DoD) per milestone. This is what we execute.
- Section 13–15 are **portfolio packaging, risks, and stretch goals**.
- Anything marked **[VERIFY-M1]** is a fact about an external source that must be confirmed against live docs/data in Milestone 1 before code depends on it. Record the answer in `docs/decisions/`.

---

## 1. What "maximum potential" means for this project

A recruiter spends ~60 seconds; a senior engineer spends ~15 minutes. The project must win both.

**60-second test (recruiter / hiring manager):**
1. A live URL with a polished dashboard showing a real ERCOT 72h forecast, issued today, with intervals.
2. A README hero: one GIF, one results table ("beats best baseline by X% MAE on untouched 2025-26 test year"), one architecture diagram.
3. A 3-minute video.

**15-minute test (senior DS / ML engineer):** they will look for and must find:
- **No leakage.** Forecasts only use information available at issue time — including *weather forecasts as they were issued*, and *EIA's real reporting delay*. Proven by an automated "time-travel" test.
- **Honest evaluation.** Rolling-origin backtests, untouched test set, error by horizon, peak-hour error, interval coverage, results published even where the model loses.
- **A real external benchmark.** Compare against the balancing authority's own day-ahead forecast published through EIA (the `DF` series). Few portfolio projects do this; it is the single strongest credibility signal.
- **Production hygiene.** Idempotent ingestion, revisions handled, quarantine instead of silent drops, DST-safe timestamps, CI, typed code, model registry, runbook.
- **Judgment.** ADRs explaining what was *not* built (Spark, deep learning, Kafka) and why.

**Positioning line (for README/resume):**
*"End-to-end, leakage-safe electricity demand forecasting platform for ERCOT: ingestion → warehouse → ML → registry → API → dashboard, benchmarked against the grid operator's own day-ahead forecast."*

---

## 2. Spec deltas and clarifications (decided up front)

| # | Spec says | Plan decision | Why |
|---|---|---|---|
| D1 | ERCOT = EIA region code `TEX` | Use **balancing authority respondent `ERCO`**; `TEX` is the EIA-930 *region* that contains it. Store both in `dim_region`. **[VERIFY-M1]** | EIA-930 distinguishes BAs from regions; demand/forecast series are keyed by respondent. |
| D2 | "Historical forecast weather may be unavailable" | Use **Open-Meteo Historical Forecast / Previous Runs APIs** for weather-*as-forecast*; Open-Meteo archive (ERA5) for observed weather; NOAA as a cross-check only. **[VERIFY-M1]** coverage start dates & terms (non-commercial / attribution). | Enables a genuinely leakage-safe weather model for at least part of history. Observed-weather experiments are labelled *retrospective*. |
| D3 | Region weather mapping "documented" | ERCOT weather = **population-weighted average of ~8 load-centre cities** (Houston, Dallas, Fort Worth, San Antonio, Austin, El Paso*, Corpus Christi, Midland, Lubbock). Weights from Census county populations, fixed and versioned. (*El Paso is mostly not ERCOT → exclude; verify list.) | Single-point weather for Texas is wrong; a weighted index is standard practice and explainable. |
| D4 | 24 and 72 h horizons | One **daily issuance** at a fixed local time (default **09:00 America/Chicago**), producing hours +1…+72 from issue. 24h and 72h products are views over the same run. | Mirrors day-ahead operations; simplifies backtests and the API. |
| D5 | "Lag 24/48/168" | Lags are **relative to the latest hour actually available at issue time**, not to the target. Horizon-aware feature builder. | A target 60h ahead cannot use its own t-24 value. This is the #1 leakage trap. |
| D6 | Baselines: previous day / previous week | Keep both (issue-time-feasible versions) **plus EIA `DF` day-ahead forecast as external benchmark** (where present). | Strongest credibility signal. |
| D7 | Models: ridge, XGBoost | Ridge + **XGBoost (global direct model, horizon as a feature)**; LightGBM optional; SARIMA/DL only as stretch after baselines. | Spec-compliant; global direct is simpler and avoids recursive error compounding. |
| D8 | Next.js dashboard / Power BI | **Next.js is the primary UI.** Power BI is a stretch item (a `.pbix` reading marts) only if targeting BI roles. | One excellent UI beats two mediocre ones. |
| D9 | Airflow "once repeatable" | **M2–M5: Typer CLI jobs + cron/compose scheduler. M6: Airflow DAGs** behind a docker-compose profile, with an ADR. | Matches spec; avoids premature complexity. |
| D10 | Data window ≥ 2 years | Ingest **2019-01-01 → present** (≈6 years) for grid data; weather-as-forecast from whenever Open-Meteo coverage begins. | More seasons, includes Winter Storm Uri (Feb 2021) as a documented case study. |
| D11 | Units | EIA hourly values are MWh per hour = average MW over the hour. Store as `*_mw`, document equivalence. EIA hours are **hour-ending** → convert to hour-beginning UTC `timestamp_utc` consistently. **[VERIFY-M1]** | Off-by-one-hour bugs are the classic failure here. |

---

## 3. Architecture

### 3.1 Logical flow

```
                ┌──────────────┐   ┌─────────────────────┐
                │ EIA API v2   │   │ Open-Meteo (archive,│
                │ (EIA-930)    │   │ hist-forecast, fcst)│
                └──────┬───────┘   └─────────┬───────────┘
                       │  Python ingestion (httpx + tenacity, watermarks)
                       ▼
        raw zone: gzip JSON payload + Parquet (local FS or MinIO)
        partitioned by source/route/ingest_date, + manifest w/ sha256
                       │
                       ▼  validate (pandera) → quarantine bad rows
        PostgreSQL  raw.*  ──dbt──▶ staging.* ──dbt──▶ marts.*
                       │                                  │
                       ▼                                  ▼
            features (Python, as-of-issue-time)     API reads marts + forecasts
                       │
                       ▼
     train / backtest job ──▶ MLflow (params, metrics, artifacts, data fingerprint)
                       │                └─ model registry: staging → production
                       ▼
     batch inference job (daily) ──▶ marts.forecast + forecast_run
     scoring job (when actuals land) ──▶ marts.forecast_error, drift metrics
     anomaly job ──▶ marts.anomaly
                       │
                       ▼
          FastAPI (read-only DB role, cached) ──▶ Next.js dashboard
```

### 3.2 Runtime components (docker-compose services)

| Service | Image / tech | Profile |
|---|---|---|
| `postgres` | postgres:16 | default |
| `minio` | minio/minio | `objectstore` (local FS is default) |
| `mlflow` | mlflow server, Postgres backend, artifact store = FS/MinIO | default |
| `api` | FastAPI + uvicorn | default |
| `web` | Next.js | default |
| `jobs` | same Python image, runs CLI commands | default (one-shot) |
| `scheduler` | supercronic running the CLI on schedule | `scheduler` |
| `airflow-*` | Airflow (M6) | `airflow` |

### 3.3 Key non-functional rules
- Training never happens inside an HTTP request. API is **read-only** (separate DB role with SELECT only).
- All timestamps stored as `timestamptz` in UTC. Local time is derived only for features and display.
- Every output (API, CSV, chart) carries **units, issue time, model version, data cutoff**.
- No fabricated values: missing → `null` + explicit status, never interpolated silently in outputs.

---

## 4. Tech stack (pinned choices)

**Python 3.12**, managed by **uv** (lockfile committed).

| Concern | Choice |
|---|---|
| HTTP + retries | `httpx`, `tenacity` |
| DataFrames | `polars` for ingestion/transforms, `pandas` where libs need it |
| Validation | `pandera` (Python side), dbt tests + `dbt-expectations` (SQL side) |
| Storage | Parquet via `pyarrow`; `s3fs` for MinIO |
| DB | PostgreSQL 16, `SQLAlchemy 2` + `psycopg 3`, `alembic` for non-dbt tables |
| Transform | `dbt-postgres` |
| ML | `scikit-learn`, `xgboost`, `statsmodels` (stretch SARIMA), `shap` |
| Tracking | `mlflow` |
| CLI | `typer` |
| Config | `pydantic-settings` + `.env` (never committed) |
| Logging | `structlog` (JSON logs) |
| API | `FastAPI`, `pydantic v2`, `cachetools`/Redis optional |
| Quality | `ruff` (lint+format), `mypy --strict` on `src/`, `pytest`, `hypothesis`, `pytest-cov`, `respx`, `schemathesis`, `pre-commit` |
| Load test | `locust` (or `k6`) |
| Frontend | Next.js (App Router) + TypeScript strict, Tailwind, shadcn/ui, **Apache ECharts** (good for dense time series + bands), TanStack Query, `openapi-typescript` generated client, Playwright e2e, Vitest |
| CI | GitHub Actions |
| Notebooks | Jupyter + `jupytext` (paired `.py` for clean diffs), executed in CI via `nbmake` on sample data |

---

## 5. Repository layout

```
energygrid-ai/
├─ README.md                    # hero GIF, results table, quickstart, links
├─ Makefile / justfile          # one-word commands: up, ingest, backfill, train, serve, test
├─ docker-compose.yml
├─ .env.example                 # EIA_API_KEY=, DB URLs, etc. (no secrets)
├─ pyproject.toml / uv.lock
├─ .github/workflows/{ci.yml, nightly.yml}
├─ docs/
│  ├─ architecture.md + diagrams/ (mermaid + exported PNG/SVG)
│  ├─ decisions/ADR-000x-*.md   # one per major decision (see §2)
│  ├─ data_card.md              # sources, coverage, gaps, licences, revision policy
│  ├─ model_card.md
│  ├─ runbook.md                # how to run, recover, backfill, rotate keys
│  ├─ evaluation_report.md      # auto-generated from MLflow + backtests
│  ├─ benchmark.md              # API latency, hardware, load profile
│  └─ screenshots/
├─ src/energygrid/
│  ├─ config.py
│  ├─ timeutils.py              # UTC/local, hour-ending conversion, DST helpers
│  ├─ sources/{eia.py, openmeteo.py, noaa.py}
│  ├─ ingest/{runner.py, watermark.py, raw_store.py, loaders.py}
│  ├─ validate/{schemas.py, quarantine.py}
│  ├─ features/{asof.py, calendar.py, lags.py, weather.py, builder.py}
│  ├─ models/{baselines.py, linear.py, gbm.py, intervals.py, registry.py}
│  ├─ evaluation/{splits.py, backtest.py, metrics.py, report.py}
│  ├─ anomaly/{detector.py, injection.py}
│  ├─ jobs/{ingest.py, train.py, predict.py, score.py, detect.py, drift.py}
│  ├─ api/{main.py, routers/, schemas.py, deps.py, cache.py, errors.py}
│  └─ cli.py
├─ dbt/energygrid/ (models/staging, models/marts, tests, macros, seeds/region_weights.csv)
├─ migrations/                  # alembic: raw.*, ops.* tables
├─ notebooks/{01_source_exploration, 02_eda, 03_baselines, 04_modeling, 05_anomalies}.py
├─ web/                         # Next.js app
├─ tests/{unit, integration, leakage, api, fixtures/}
└─ ops/{airflow/dags, scheduler/crontab, locust/}
```

---

## 6. Data sources & contracts

### 6.1 EIA Open Data API v2 (EIA-930 Hourly Electric Grid Monitor)
- Routes **[VERIFY-M1]**: `electricity/rto/region-data` (types: `D` demand, `DF` day-ahead demand forecast, `NG` net generation, `TI` total interchange), `electricity/rto/fuel-type-data` (generation by fuel), `electricity/rto/interchange-data` (BA-to-BA flows).
- Facets: `respondent=ERCO`, `frequency=hourly` (UTC) vs `local-hourly` — **use UTC**.
- Pagination: `offset` + `length` (max rows per call ~5000 **[VERIFY-M1]**). Chunk requests by month.
- API key: user registers at eia.gov/opendata (you do this yourself; key goes in `.env` only).
- Known issues to measure, not assume: reporting lag (hours to ~a day), **revisions** of recent hours, gaps, implausible spikes, EIA's own imputed values flags **[VERIFY-M1]**.
- **Contract (staging):** `respondent`, `period_utc_hour_ending`, `type`, `value`, `value_units`, `ingested_at`, `payload_sha256`. Reject if units ≠ MWh, if period not parseable, if respondent unknown.

### 6.2 Open-Meteo
- **Archive API** (ERA5-based observed/reanalysis) → `fact_weather_hour` (observed, retrospective only).
- **Historical Forecast API / Previous Runs API** → `fact_weather_forecast_hour (location_id, issued_at, valid_at, lead_hours, temperature_c, dewpoint_c, rh_pct, wind_mps, cloud_pct)`. This is what production-faithful features use. **[VERIFY-M1]** coverage start, available lead days, model used, rate limits, licence (CC BY 4.0 attribution, non-commercial free tier).
- **Forecast API** → live daily inference weather.

### 6.3 NOAA NCEI (optional cross-check)
- Hourly observations (ISD/LCD) for 2–3 airports to validate Open-Meteo observed series. Requires NOAA token. Not on the critical path.

### 6.4 Calendar
- `holidays` package (US + Texas-specific), ERCOT-relevant: Thanksgiving Friday, Christmas week bridging days. Features computed in `America/Chicago`.
- Cyclical: sin/cos of hour-of-day, day-of-week, day-of-year.

### 6.5 Raw storage contract
- Path: `raw/{source}/{route}/{ingest_date=YYYY-MM-DD}/{request_hash}.json.gz` + same-name `.parquet`.
- `manifest.parquet`: request params, URL (no key), HTTP status, row_count, sha256, fetched_at.
- Raw is **append-only**; never edited. Revisions are new raw files.

---

## 7. Data model (PostgreSQL)

Schemas: `raw` (loaded as-is), `staging` (dbt, typed/cleaned), `marts` (dbt, business tables), `ops` (pipeline metadata), `ml` (forecasts/anomalies written by jobs).

### 7.1 Tables (spec tables + additions marked ★)

```sql
-- marts
dim_region(region_id PK, name, eia_respondent, eia_region, timezone, source_code, active)
★ dim_weather_location(location_id PK, name, lat, lon, region_id FK, weight, weight_version)

fact_grid_hour(region_id, timestamp_utc, demand_mw, generation_mw, interchange_mw,
               eia_day_ahead_forecast_mw ★, source_updated_at, revision_count ★,
               quality_flag ★)                         -- UNIQUE(region_id, timestamp_utc)
fact_generation_hour(region_id, timestamp_utc, fuel_type, generation_mw, source_updated_at)
                                                        -- UNIQUE(region_id, timestamp_utc, fuel_type)
fact_weather_hour(location_id, timestamp_utc, temperature_c, humidity_pct, dewpoint_c ★, wind_mps, source)
★ fact_weather_forecast_hour(location_id, issued_at, valid_at, temperature_c, humidity_pct, wind_mps, source)
★ region_weather_hour (view: population-weighted per region, observed + as-forecast)

-- ml
★ forecast_run(run_id PK, region_id, issued_at, data_cutoff_utc, model_name, model_version,
               mlflow_run_id, status, created_at)
forecast(region_id, issued_at, target_at, horizon_h ★, model_version, predicted_mw, lower_mw, upper_mw,
         interval_level ★, run_id FK ★)                -- UNIQUE(region_id, issued_at, target_at, model_version)
★ forecast_error(run_id, target_at, actual_mw, abs_error_mw, scored_at)
anomaly(region_id, timestamp_utc, score, method_version, status ENUM('flagged','reviewed','dismissed','confirmed_incident'),
        reason, expected_mw, actual_mw ★)

-- ops
ingestion_run(run_id PK, source, route, started_at, finished_at, row_count, rows_quarantined ★,
              status, watermark, error ★)
★ quarantine(id, source, payload_ref, row_json, rule, detected_at, resolved_at)
★ data_freshness (view: latest timestamp per source/region vs now, SLA status)
★ drift_metric(region_id, computed_at, feature, metric, value, threshold, breached)
```

### 7.2 Rules
- **Idempotent upserts** (`INSERT … ON CONFLICT DO UPDATE` only when value changed; bump `revision_count`, set `source_updated_at`).
- Validation checks: uniqueness, units, valid region, monotonic time per series, **missing-interval detection** (generate expected hourly spine, left-join), range checks (demand 0 < x < 2× historical max), step-change checks. Violations → `quarantine` + `quality_flag`, never silent drop.
- **Winter Storm Uri (Feb 2021):** observed demand was suppressed by load shed. Flag the window `quality_flag='load_shed_event'`; train with and without it; document in model card.
- DST: hourly spine in UTC has no gaps/duplicates by construction; local features handle 23h/25h days. Tested explicitly.

---

## 8. Data science methodology

### 8.1 Forecast problem definition (the contract everything else obeys)
- Issue time `T` = 09:00 America/Chicago daily (configurable).
- **Data cutoff** `C(T)` = latest hour whose EIA value had actually been published by `T`. In backtests, simulate with an empirically measured reporting lag `L` (from `source_updated_at` history, use a conservative quantile e.g. p90) → `C(T) = T − L`. **[Measure in M2.]**
- Targets: hourly demand for `T+1 … T+72` hours (UTC hour-beginning).
- Allowed inputs: demand ≤ `C(T)`; weather **forecasts issued ≤ T** for valid times in the window; calendar (fully known).
- Forbidden: any actual demand > `C(T)`; observed weather > `T` (except clearly labelled retrospective experiments).

### 8.2 EDA (notebook 02) — questions to answer with plots
1. Coverage & gaps per series; revision frequency & magnitude; reporting lag distribution.
2. Daily/weekly/annual seasonality; load duration curve; growth trend (Texas load growth is strong — matters for drift).
3. Temperature–demand curve (the "U/hockey-stick"), by season and hour; cooling vs heating degree hours.
4. Weekday/holiday effects; DST transitions.
5. Generation mix trends (solar growth, wind), net load (demand − wind − solar) as context.
6. EIA `DF` forecast accuracy vs actuals (the benchmark to beat).
7. Extreme events: Uri 2021, summer peaks 2023–2025.

### 8.3 Splits
- **Train:** 2019-01-01 → 2023-12-31 (adjust to weather-forecast coverage).
- **Validation:** 2024-01-01 → 2024-12-31 (tuning, interval calibration).
- **Test (untouched):** 2025-01-01 → 2025-12-31 (or latest full 12 months). Opened **once**, after model selection is frozen; result committed with a git tag.
- **Rolling-origin backtest:** daily issues across validation (and later test), expanding window, retrain monthly. Report mean and distribution.

### 8.4 Baselines (all issue-time feasible)
- **B1 Seasonal-naive-day:** target hour-of-day value from the most recent *available* day.
- **B2 Seasonal-naive-week:** same hour, same weekday, most recent available week.
- **B3 EIA DF** (external; day-ahead horizons only, where published).
- (Optional) **B4 climatology:** mean by hour × weekday × month over training.

### 8.5 Candidate models
- **M1 Ridge** on calendar + lags + weather-forecast features (with spline/hinge temperature terms, hour×temp interactions).
- **M2 XGBoost global direct model:** one row per (issue, horizon); features include `horizon_h`, target-time calendar, lags anchored at `C(T)`, rolling stats ending at `C(T)`, weather forecast at target time (+ lead), degree-hours, and recent-error terms.
- Tuning: Optuna (≤ 50 trials) on validation rolling-origin MAE. Early stopping.
- Variant tracks (clearly labelled in results):
  - `calendar+lags` (no weather) — always valid,
  - `+weather_forecast` — production-faithful,
  - `+weather_observed` — **retrospective upper bound only**.

### 8.6 Metrics (reported overall, by horizon bucket 1–24 / 25–48 / 49–72, by season, peak hours)
- MAE (MW), RMSE (MW), WAPE = Σ|e| / Σ|y| (guard Σ|y|=0 → null), MAPE only as secondary.
- **Peak-hour performance:** error at daily peak hour; peak-timing error (hours); peak magnitude error.
- Skill score vs best baseline: `1 − MAE_model / MAE_best_baseline`. Target ≥ 10% (goal, not promise).
- Statistical check: Diebold–Mariano test vs best baseline (nice rigor signal).

### 8.7 Uncertainty
- **Split-conformal / residual quantiles by horizon bucket** (and optionally by season) from validation residuals → 80% and 95% intervals.
- Report **empirical coverage** and mean interval width on test; calibration plot. Stretch: XGBoost quantile objective, compare.

### 8.8 Anomaly detection
- Method v1: robust residual score — residual = actual − short-horizon (nowcast-style, h≤6) forecast; score = |residual − rolling median| / (1.4826·MAD) over trailing 28 days; flag if score > k.
- Separate **data-quality anomalies** (spikes, flatlines, missing) from **behavioural anomalies** (demand unusual given weather/calendar).
- **Evaluation:** inject synthetic anomalies (spikes, level shifts, ramps, flatlines of known size) into a held-out period → precision/recall/F1 vs k; choose k with a documented false-positive budget (e.g., ≤ 2 flags/week). Real events (Uri, record heat days) shown as qualitative case studies, **not** labels.
- Status workflow: `flagged → reviewed → dismissed | confirmed_incident` (UI can only display; status changes via CLI in v1).

### 8.9 MLflow discipline
- Log: params, metrics (overall + per horizon), feature list, git SHA, **data fingerprint** (sha256 of training frame + date range + row count), conformal quantiles, plots (residuals, coverage, error by horizon), serialized model + signature.
- Registry: `energygrid-ercot-demand` with aliases `challenger` / `champion`.
- **Promotion gate** (scripted, `energygrid promote`): challenger beats champion on validation MAE and peak-hour MAE, coverage within ±3 pts of nominal, tests green → move alias; else record rejection reason.

### 8.10 Monitoring
- Scoring job joins forecasts with actuals as they arrive → rolling 7/30-day MAE by horizon vs backtest expectation.
- Drift: PSI on key features (temperature, lagged demand) monthly vs training; demand-level drift (trend).
- Alerts (v1 = flags in DB + dashboard badges): stale data > SLA, error > 1.5× expected for 7 days, drift breach.

---

## 9. API specification (FastAPI, `/v1` prefix)

| Endpoint | Purpose | Key params | Notes |
|---|---|---|---|
| `GET /health` | liveness + DB ping + data freshness summary | — | `200` / `503` |
| `GET /v1/regions` | list regions | — | includes timezone, latest data time |
| `GET /v1/demand` | historical hourly demand/gen/interchange | `region`, `start`, `end`, `cursor`, `limit≤1000` | ISO-8601 with offset required; `end-start ≤ 90d` |
| `GET /v1/generation-mix` | fuel mix | `region`, `start`, `end`, `resolution=hour|day` | |
| `GET /v1/forecasts` | a forecast run | `region`, `issued_at` (default=latest), `horizon=24|72` | returns `issued_at`, `data_cutoff`, `model_version`, `units:"MW"`, points w/ `lower/upper`, `interval_level`; actuals joined when known |
| `GET /v1/forecasts/runs` | list runs | `region`, `start`, `end` | |
| `GET /v1/anomalies` | anomalies | `region`, `start`, `end`, `status` | |
| `GET /v1/models/metrics` | champion/challenger metrics, by horizon | `region` | from backtest + live scoring |
| `GET /v1/freshness` | per-source freshness & SLA | — | |
| `GET /v1/export/*.csv` | CSV of any of the above | same | headers include units & issue time |

Conventions:
- Errors: RFC 9457 `application/problem+json` with stable `type` codes.
- Pagination: opaque cursor (keyset on `timestamp_utc`).
- Caching: TTL cache keyed by normalized query (5 min for historical, until next run for forecasts) + `ETag`/`Cache-Control`.
- Missing data returned as `null` with `quality_flag`, never interpolated.
- OpenAPI schema committed and used to generate the TS client; contract test fails CI if the schema changes without regeneration.
- Security: read-only DB role, CORS allow-list, rate limiting (slowapi) on public deploy, no secrets in responses/logs.

---

## 10. Dashboard (Next.js)

Global controls: region selector, date range, horizon toggle (24/72), timezone toggle (Local/UTC). Global **freshness banner** (green/amber/red) and "As of / issued at / model vX" chips on every chart.

| Page | Content |
|---|---|
| **Overview** | Latest 72h forecast fan chart with today's actuals overlaid; KPIs: next-24h peak (MW, hour), forecast MAE last 30d vs baseline, data freshness, open anomalies. |
| **Historical demand** | Zoomable hourly series, daily peak line, temperature overlay, heatmap (hour × day) of demand. |
| **Forecasts** | Pick any past issue time → forecast vs actual with intervals; compare champion vs baselines vs EIA DF; error by horizon chart. Clear "HISTORICAL BACKTEST" vs "LIVE FORECAST" labelling. |
| **Generation mix** | Stacked area by fuel; share donut; net load. |
| **Anomaly explorer** | Table + timeline; click → context chart (actual, expected, band, weather), reason, method version, status. |
| **Model monitoring** | Rolling MAE vs expected, coverage tracking, drift indicators, model registry history (version, promoted at, gate results). |
| **About / Methodology** | Short explainer, data licences/attribution, limitations ("decision support, not grid control"). |

Quality bar: responsive, dark/light, keyboard accessible, Lighthouse ≥ 90, skeleton loaders, explicit empty/error/stale states, CSV download on every chart.

---

## 11. Testing strategy (mapped to acceptance criteria)

| Area | Tests |
|---|---|
| **Timestamps / DST** | hour-ending → hour-beginning conversion; spring-forward (23h local day) & fall-back (25h) spines; `hypothesis` property tests: UTC↔local roundtrip, no duplicate UTC keys. |
| **Leakage (headline test)** | *Time-travel test*: build features for issue `T`; then randomly corrupt all demand > `C(T)` and all weather forecasts issued > `T`; rebuild; assert features byte-identical. Plus assertion inside builder: `max(source_ts) ≤ cutoff`. Runs in CI. |
| **Schema / data** | pandera schemas on every loader; dbt `unique`, `not_null`, `accepted_values`, `relationships`, custom `hourly_spine_complete`, range tests. |
| **Idempotency** | Ingest fixture twice → identical row counts & business keys; ingest a revised fixture → value updated, `revision_count` +1, raw keeps both. |
| **Retries / failure** | `respx`-mocked 429/500/timeouts → tenacity backoff; partial failure leaves watermark unchanged; rerun resumes. |
| **Metrics** | Hand-computed fixtures for MAE/RMSE/WAPE incl. zero-denominator; conformal coverage on synthetic data. |
| **Model serialization** | Save → load → identical predictions; MLflow signature enforced. |
| **API** | Pydantic validation (bad timestamps, range too large, unknown region → 422/404 problem+json); `schemathesis` fuzzing of OpenAPI; pagination correctness. |
| **Frontend** | Vitest for formatters/time handling; Playwright smoke: each page loads, stale banner appears when API says stale. |
| **Performance** | Locust: 50 concurrent users, mixed endpoints, cached; report p50/p95/p99 + hardware; target p95 < 500 ms local. |
| **Notebooks** | Executed in CI on a small fixture dataset (`nbmake`). |

Coverage target: ≥ 85% on `src/energygrid` (excluding notebooks/UI).

---

## 12. Milestones (execution plan)

Estimates assume ~12–15 focused hours/week. Total ≈ 12–14 weeks. Each milestone ends with a tagged release (`v0.1` … `v1.0`) and a short changelog entry.

### M1 — Foundations & source verification (week 1–2) → `v0.1`
Tasks
- [ ] Create GitHub repo, licence (MIT), branch protection, `.gitignore`, `.env.example`.
- [ ] uv project, ruff, mypy, pytest, pre-commit; Makefile/justfile; CI skeleton (lint+type+test).
- [ ] docker-compose: postgres, mlflow; health checks.
- [ ] **You:** register EIA API key (and optional NOAA token); put in `.env`.
- [ ] Notebook 01 (source exploration): hit EIA routes for ERCO, confirm respondent/region codes, units, hour-ending convention, page size, data start, `DF` availability; Open-Meteo coverage & lead times; licences.
- [ ] Write ADRs 0001–0006 (region code, weather source, issuance time, global direct model, Next.js over Power BI, CLI before Airflow).
- [ ] `data_card.md` v0; alembic migration for `raw` + `ops` schemas; `dim_region`, `dim_weather_location` seeds (with population weights + source).
- [ ] `timeutils.py` + DST tests (first real tests).
DoD: `make up && make test` green on a fresh clone; every **[VERIFY-M1]** item answered in an ADR or data card.

### M2 — Ingestion, warehouse, idempotency (week 3–4) → `v0.2`
- [ ] EIA client: chunked, paginated, retrying, watermark-based incremental + `backfill --start --end`.
- [ ] Open-Meteo clients: archive (observed), historical forecast/previous runs, live forecast.
- [ ] Raw store + manifest; loaders into `raw.*`; pandera validation → quarantine.
- [ ] dbt project: staging models (typed, hour-beginning UTC), marts (`fact_grid_hour`, `fact_generation_hour`, weather facts, `region_weather_hour`), tests, docs site.
- [ ] Revision handling (upsert, revision_count) + **reporting-lag measurement** (store `source_updated_at` history; compute lag distribution).
- [ ] `ingestion_run` logging; `data_freshness` view.
- [ ] Full backfill 2019→now; coverage & gap report into `data_card.md`.
- [ ] Integration test: fixture pipeline run twice = idempotent.
DoD: backfill completes; re-run creates 0 duplicate keys; quarantine populated on injected bad rows; coverage documented.

### M3 — EDA, baselines, leakage-safe features, evaluation harness (week 5–7) → `v0.3`
- [ ] Notebook 02 EDA answering §8.2 questions (publication-quality charts; these become README/blog images).
- [ ] `features/asof.py`: issue-time snapshot builder with cutoff enforcement; calendar, lags, rolling, weather-forecast features.
- [ ] **Time-travel leakage test** in CI.
- [ ] `evaluation/`: splits, rolling-origin backtest engine, metrics module, per-horizon/peak reports, DM test.
- [ ] Baselines B1, B2, B3 (EIA DF), B4 → backtest on validation; log to MLflow.
- [ ] Notebook 03 baselines.
DoD: one command `energygrid backtest --model seasonal_naive_week --split validation` produces an MLflow run + report; leakage test green.

### M4 — Models, uncertainty, registry, batch inference (week 7–9) → `v0.4`
- [ ] Ridge + XGBoost (three feature tracks: no-weather / weather-forecast / weather-observed-retrospective).
- [ ] Optuna tuning on validation; SHAP global importance.
- [ ] Conformal intervals by horizon; coverage report.
- [ ] Registry + promotion gate script.
- [ ] **Freeze selection → run untouched test once → commit `evaluation_report.md` + tag `test-eval-v1`** (results published whatever they are).
- [ ] Batch inference job writing `forecast_run` + `forecast`; scoring job; anomaly job v1 + injection evaluation.
- [ ] Notebooks 04 modeling, 05 anomalies; `model_card.md`.
DoD: champion model registered; daily job produces 72 hourly points with intervals and metadata; test-set results published.

### M5 — API & dashboard (week 9–12) → `v0.5`
- [ ] FastAPI endpoints per §9, problem+json errors, pagination, caching, read-only role, OpenAPI committed.
- [ ] API tests + schemathesis.
- [ ] Next.js app: all pages per §10, generated client, freshness banner, CSV export, dark mode.
- [ ] Playwright smoke tests; Lighthouse pass.
- [ ] Monitoring page wired to scoring/drift tables; drift job.
DoD: `make up` → dashboard at localhost shows real ERCOT data, latest forecast, anomalies, monitoring; all states (stale/missing/error) visibly handled.

### M6 — Hardening, orchestration, deploy, portfolio (week 12–14) → `v1.0`
- [ ] Airflow DAGs (ingest → validate → dbt → predict → score → detect) behind compose profile + ADR; or keep scheduler and document why.
- [ ] Failure-recovery drills documented in runbook (API outage, bad data, failed training, rollback model alias).
- [ ] Locust benchmark → `benchmark.md` (hardware, load, p50/p95/p99).
- [ ] CI complete: lint, types, unit, integration (postgres service), dbt build, notebooks, frontend build/tests, docker build; coverage badge.
- [ ] **Public deployment** (see §13.3).
- [ ] Portfolio package (§13).
DoD: all acceptance criteria in §14 ticked with evidence links.

---

## 13. Portfolio packaging

### 13.1 README structure
1. Title + one-line pitch + badges (CI, coverage, licence, live demo).
2. Hero GIF (overview page, 10s).
3. **Results table** (test year, MAE/WAPE/peak-hour MAE/coverage: B1, B2, EIA DF, Ridge, XGBoost). Real numbers only.
4. Architecture diagram.
5. "What makes this rigorous" — 5 bullets (issue-time features, time-travel test, external benchmark, conformal coverage, idempotent revisions).
6. Quickstart (3 commands).
7. Links: model card, data card, evaluation report, runbook, ADRs, video, blog.
8. Limitations & disclaimer (decision support, not operational forecast; data licences & attribution).

### 13.2 Supporting assets
- 3-minute video: problem (20s) → live demo (80s) → rigor: leakage test & evaluation (50s) → architecture (20s) → results & lessons (10s).
- Blog/case study: "Beating the naive forecast (and benchmarking against the grid operator) without cheating."
- Resume bullets: written **after** results, quantified with actual numbers (template: "Built … reducing MAE X% vs best baseline on untouched 2025 test year; p95 API latency Y ms").
- Screenshots of every page + MLflow + dbt docs lineage graph.

### 13.3 Public demo deployment (decide in M6)
Recommended low-cost setup: **Vercel** (Next.js) + **managed Postgres** (e.g., Neon/Supabase free tier) + **API on Fly.io/Render** + **GitHub Actions nightly workflow** running ingest → predict → score → detect against the hosted DB. MLflow stays local; champion model artifact published to the repo release/object storage. Expected cost ≈ $0–10/month. Confirm data-licence attribution is on the site.

---

## 14. Acceptance criteria checklist (spec §9, with evidence)

- [ ] ≥ 2 years hourly data ingested; coverage & gaps documented → `data_card.md`.
- [ ] Re-run = no duplicate business keys; invalid data quarantined → integration test + screenshot.
- [ ] ≥ 2 baselines + ≥ 2 candidate models on untouched chronological test data; published regardless of outcome; 10% MAE target reported → `evaluation_report.md`.
- [ ] Forecast API returns 24/72 hourly points with issue time, model version, units; missing explicit → API tests + OpenAPI.
- [ ] Tests: timestamp/DST, leakage, schema, retries, API validation, model serialization → CI badge.
- [ ] p95 latency vs 500 ms local cached target, with hardware & load → `benchmark.md`.
- [ ] Architecture diagram, notebooks, model card, runbook, screenshots, demo video → `docs/`.

---

## 15. Risks & mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| EIA codes/units/convention differ from assumptions | wrong data silently | M1 verification + ADRs + unit/convention tests |
| Open-Meteo historical-forecast coverage shorter than needed | weather model only evaluable on recent years | Keep no-weather track as primary claim; evaluate weather track on covered period; label clearly |
| EIA API rate limits / outages | stalled backfill | chunking, backoff, resumable watermarks, raw cache |
| Revisions change past actuals | metrics shift | score against a frozen "as-of" snapshot + latest; document |
| Uri / load-shed periods distort training | biased model | flag & ablate; model card |
| Strong Texas load growth → drift | test error > val error | expanding-window retrain; trend features; monitor drift |
| Scope creep (multi-region, DL, Kafka) | never ships | stretch list gated behind v1.0 |
| Free-tier hosting limits | demo down | static fallback snapshot page; health monitoring |

---

## 16. Stretch goals (only after v1.0)

1. Multi-region global model (PJM, MISO, CAISO, NYISO) — cross-region generalisation results.
2. Probabilistic upgrade: quantile XGBoost / LightGBM vs conformal; CRPS / pinball loss.
3. Net-load forecasting (demand − wind − solar) — highly relevant to ERCOT.
4. Per-forecast SHAP explanations in the UI ("why is tomorrow's peak high?").
5. Deep learning comparison (N-HiTS / TFT via Darts) — reported honestly vs XGBoost.
6. Power BI report over marts (if targeting BI roles).
7. LLM "analyst brief" summarising the daily forecast from structured data (grounded, cites numbers).

---

## 17. Immediate next actions

1. Decide repo location/name (suggest `energygrid-ai`) and confirm weekly time budget.
2. Register the EIA API key yourself (eia.gov/opendata) and keep it out of chat/git.
3. Start **M1**: scaffold repo, tooling, compose, and the source-verification notebook.
