"""Real PostgreSQL + dbt on a small synthetic dataset. Skipped where the extras are missing."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
import pandas as pd
import pytest

pgserver = pytest.importorskip("pixeltable_pgserver")
psycopg = pytest.importorskip("psycopg")
pytest.importorskip("dbt.adapters.postgres")

from energygrid.datasets import load_weights  # noqa: E402
from energygrid.sources.eia_bulk import CORE, FUELS  # noqa: E402
from energygrid.warehouse import load  # noqa: E402

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def uri(tmp_path: Path) -> Iterator[str]:
    server = pgserver.get_server(tmp_path / "pg")
    yield server.get_uri()
    server.cleanup()


def _data() -> dict[str, pd.DataFrame]:
    idx = pd.date_range("2025-12-20", periods=24 * 30, freq="h", tz="UTC")
    grid = pd.DataFrame({"region_id": "ERCO", "timestamp_utc": idx})
    for col in CORE.values():
        grid[col] = 50_000.0
    grid["demand_imputed_mw"] = np.nan
    for fuel in FUELS:
        grid[f"gen_{fuel}_mw"] = 1_000.0
    cities = load_weights(ROOT / "dbt/energygrid/seeds/weather_locations.csv").index
    weather = pd.MultiIndex.from_product(
        [cities, idx[:24], [1, 2, 3, 4]], names=["location_id", "valid_at", "lead_days"]
    ).to_frame(index=False)
    weather = weather.assign(temp_c=20.0, dew_c=10.0, wind_mps=3.0)
    issue = pd.Timestamp("2026-01-05T15:00Z")
    pred = pd.DataFrame({"issued_at": issue, "horizon_h": range(1, 73)})
    pred.insert(1, "target_at", issue + pd.to_timedelta(pred["horizon_h"], unit="h"))
    pred["is_next_day"] = pred["horizon_h"].between(15, 38)
    # Each model is wrong by a known amount, so the SQL metrics have a known answer.
    wrong = {"naive_day": 4_000, "naive_week": 5_000, "ridge": 3_000, "xgboost": 1_000}
    for col, miss in {**wrong, "ercot_day_ahead": 500}.items():
        pred[col] = 50_000.0 + miss
    pred["lower_mw"], pred["upper_mw"] = 49_000.0, 52_000.0
    odd = pd.DataFrame(
        {"timestamp_utc": idx[:1], "actual_mw": 5e4, "expected_mw": 4e4, "score": 6.0}
    )
    return {
        "grid_hour": grid,
        "weather_forecast_hour": weather,
        "backtest_prediction": pred,
        "demand_anomaly": odd,
    }


def test_load_is_repeatable_and_dbt_gives_known_answers(uri: str) -> None:
    first = load(uri, _data(), ROOT / "migrations")
    assert load(uri, _data(), ROOT / "migrations") == first
    url = urlsplit(uri)
    env = {
        **os.environ,
        "PGHOST": url.hostname or "",
        "PGPORT": str(url.port or 5432),
        "POSTGRES_USER": url.username or "",
        "POSTGRES_PASSWORD": url.password or "unused",
        "POSTGRES_DB": url.path.lstrip("/"),
        "DBT_SEND_ANONYMOUS_USAGE_STATS": "false",
        "PYTHONUTF8": "1",
    }
    run = subprocess.run(
        [str(Path(sys.executable).with_name("dbt")), "build", "--profiles-dir", "ci"],
        cwd=ROOT / "dbt" / "energygrid",
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert run.returncode == 0, run.stdout[-3000:]
    with psycopg.connect(uri) as conn:
        assert conn.execute("select count(*) from raw.grid_hour").fetchone() == (720,)
        rows = conn.execute(
            "select model, mae_mw, hours from marts.fct_accuracy where scope = 'next_day'"
        ).fetchall()
    assert dict((m, mae) for m, mae, _ in rows) == {
        "naive_day": 4_000,
        "naive_week": 5_000,
        "ridge": 3_000,
        "xgboost": 1_000,
        "ercot_day_ahead": 500,
    }
    assert {n for *_, n in rows} == {24}
