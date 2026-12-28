# Runbook

| Need | Do |
|---|---|
| First run | Follow the README quickstart |
| New forecast | `energygrid refresh`, then commit `docs/data/dashboard.json` |
| New accuracy numbers | `energygrid backtest`, `detect`, `dashboard` |
| Rebuild the warehouse | `python scripts/local_warehouse.py`, or `make warehouse` with `DATABASE_URL` set |

| Problem | Cause and fix |
|---|---|
| `grid data ends before the cutoff` | EIA has not published yesterday yet. Try again later in the day. |
| Weather request fails with 429 | Free-tier limit. Wait an hour. |
| `MISMATCH` from the warehouse script | SQL and Python disagree. Do not publish until it is explained. |
| API returns 503 | `docs/data/dashboard.json` is missing. Run `energygrid dashboard`. |
