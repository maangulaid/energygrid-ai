# Runbook

## First-time setup
1. `cp .env.example .env` and add `EIA_API_KEY`.
2. `pip install -e ".[dev]"` (or `make install`).
3. `docker compose up -d --build` → Postgres :5432, MLflow :5000, API :8000.

## Daily operations (target state)
| Step | Command | On failure |
|---|---|---|
| Ingest grid data | `energygrid ingest eia --incremental` (M2) | Watermark is unchanged; rerun is safe. |
| Ingest weather | `energygrid ingest weather --incremental` (M2) | Rerun; raw files are content-addressed. |
| Transform | `make dbt-build` | Fix failing test; quarantined rows in `ops.quarantine`. |
| Predict | `energygrid predict --region ERCO` (M4) | Previous run stays served; API shows stale badge. |
| Score + detect | `energygrid score` / `energygrid detect` (M4) | Safe to rerun. |

## Recovery
- **Bad model promoted:** move the `champion` alias back to the previous version in MLflow.
- **Bad source data:** rows are quarantined, never deleted; fix rule or source, then reprocess from raw.
- **Leaked key:** revoke at eia.gov/opendata, update `.env`; keys are never logged or committed.
