"""Load the warehouse and run dbt without Docker.

Starts a throwaway PostgreSQL 16 from the `pixeltable-pgserver` wheel, loads the processed
files, runs `dbt build`, compares SQL accuracy with reports/metrics.json, and exports the marts.
With Docker or your own server, set DATABASE_URL and use `make warehouse` instead.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd
import pixeltable_pgserver
import psycopg

from energygrid.warehouse import frames, load

ROOT = Path(__file__).resolve().parents[1]
DBT = ROOT / "dbt" / "energygrid"
MARTS = [
    "dim_date",
    "fct_demand_hour",
    "fct_day",
    "fct_generation_day",
    "fct_next_day_forecast",
    "fct_accuracy",
    "fct_unusual_hour",
]


def check_against_python(conn: psycopg.Connection) -> None:
    """The same metric computed twice, in Python and in SQL, has to agree."""
    published = json.loads((ROOT / "reports" / "metrics.json").read_text())
    scopes = {"all_72_hours": "all_horizons", "next_day": "next_day_vs_operator"}
    rows = conn.execute("select period, scope, model, hours, mae_mw from marts.fct_accuracy")
    n = 0
    for period, scope, model, hours, mae in rows:
        want = published[period][scopes[scope]][model]
        if hours != want["hours"] or abs(mae - want["mae_mw"]) > 0.01:
            raise SystemExit(f"MISMATCH {period}/{scope}/{model}: SQL {mae}, Python {want}")
        n += 1
    print(f"SQL and Python agree on all {n} accuracy numbers")


def main() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        server = pixeltable_pgserver.get_server(tmp)
        try:
            uri = server.get_uri()
            for name, n in load(uri, frames(ROOT / "data"), ROOT / "migrations").items():
                print(f"raw.{name}: {n:,}")
            url = urlsplit(uri)
            env = {
                **os.environ,
                "PGHOST": url.hostname or "",
                "PGPORT": str(url.port),
                "POSTGRES_USER": url.username or "",
                "POSTGRES_PASSWORD": url.password or "x",
                "POSTGRES_DB": url.path.lstrip("/"),
                "DBT_SEND_ANONYMOUS_USAGE_STATS": "false",
            }
            dbt = Path(sys.executable).with_name("dbt")
            subprocess.run(
                [str(dbt), "build", "--profiles-dir", "ci"], cwd=DBT, env=env, check=True
            )
            with psycopg.connect(uri) as conn:
                check_against_python(conn)
                out = ROOT / "powerbi" / "data"
                out.mkdir(parents=True, exist_ok=True)
                for mart in MARTS:
                    cur = conn.execute(f"select * from marts.{mart} order by 1, 2")
                    cols = [c.name for c in cur.description or []]
                    df = pd.DataFrame(cur.fetchall(), columns=cols)
                    for c in df.select_dtypes("float"):
                        df[c] = df[c].round(
                            4
                            if c in ("wape", "interval_coverage", "wind_solar_share_of_demand")
                            else 1
                        )
                    df.to_csv(out / f"{mart}.csv", index=False)
                    print(f"{mart}.csv: {len(df):,}")
        finally:
            server.cleanup()


if __name__ == "__main__":
    main()
