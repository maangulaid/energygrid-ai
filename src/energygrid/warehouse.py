"""Load the processed files into PostgreSQL. Each table is replaced in one transaction, so a
rerun gives the same rows and a failure leaves the previous load in place."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import psycopg
from psycopg import sql

GRID = "grid_hour"
TABLES = (GRID, "weather_forecast_hour", "backtest_prediction", "demand_anomaly")


def frames(data_dir: Path, region_id: str = "ERCO") -> dict[str, pd.DataFrame]:
    p = data_dir / "processed"
    grid = pd.read_parquet(p / "grid.parquet").reset_index()
    grid.insert(0, "region_id", region_id)
    scored = pd.read_parquet(p / "backtest.parquet")
    keep = [
        "issued_at",
        "target_at",
        "horizon_h",
        "is_next_day",
        "naive_day",
        "naive_week",
        "ridge",
        "xgboost",
        "ercot_day_ahead",
        "lower_mw",
        "upper_mw",
    ]
    return dict(
        zip(
            TABLES,
            (
                grid,
                pd.read_parquet(p / "weather.parquet"),
                scored[keep],
                pd.read_parquet(p / "anomalies.parquet"),
            ),
            strict=True,
        )
    )


def load(conninfo: str, data: dict[str, pd.DataFrame], migrations: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    with psycopg.connect(conninfo) as conn, conn.cursor() as cur:
        for path in sorted(migrations.glob("*.sql")):
            cur.execute(path.read_bytes())
        for name, df in data.items():
            table = sql.Identifier("raw", name)
            cur.execute(sql.SQL("TRUNCATE {}").format(table))
            cols = sql.SQL(", ").join(map(sql.Identifier, df.columns))
            copy = sql.SQL("COPY {} ({}) FROM STDIN (FORMAT csv)").format(table, cols)
            with cur.copy(copy) as stream:
                stream.write(df.to_csv(index=False, header=False))
            cur.execute(
                "INSERT INTO ops.load_run (table_name, row_count) VALUES (%s, %s)", (name, len(df))
            )
            counts[name] = len(df)
    return counts
