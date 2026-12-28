"""Everything the static dashboard shows, in one JSON file built from the pipeline's outputs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from energygrid.pipeline import CHAMPION, OPERATOR, TEST_START

TZ = "America/Chicago"
FUELS = {"gas": "Gas", "wind": "Wind", "solar": "Solar", "coal": "Coal", "nuclear": "Nuclear"}


def _ints(s: pd.Series) -> list[int | None]:
    return [None if pd.isna(v) else round(float(v)) for v in s]


def _iso(index: pd.Series | pd.Index) -> list[str]:
    return [t.strftime("%Y-%m-%dT%H:%MZ") for t in pd.DatetimeIndex(index)]


def build(data_dir: Path, metrics: Path) -> dict[str, Any]:
    p = data_dir / "processed"
    grid = pd.read_parquet(p / "grid.parquet")
    live = pd.read_parquet(p / "live_forecast.parquet")
    scored = pd.read_parquet(p / "backtest.parquet")
    unusual = pd.read_parquet(p / "anomalies.parquet")

    recent = grid["demand_mw"].iloc[-72:]
    nd = scored[scored["is_next_day"] & (scored["issued_at"] >= pd.Timestamp(TEST_START, tz="UTC"))]
    days = {
        str(day): {
            "t": _iso(g["target_at"]),
            "actual": _ints(g["actual_mw"]),
            "model": _ints(g[CHAMPION]),
            "ercot": _ints(g[OPERATOR]),
            "lo": _ints(g["lower_mw"]),
            "hi": _ints(g["upper_mw"]),
        }
        for day, g in nd.dropna(subset=["actual_mw"]).groupby("target_local_date")
    }

    gen = grid[[f"gen_{f}_mw" for f in FUELS]].copy()
    local = pd.DatetimeIndex(gen.index).tz_convert(TZ)
    gen["month"] = local.strftime("%Y-%m")
    monthly = gen.groupby("month").sum() / 1e6  # MWh -> TWh
    full = gen.groupby("month").size() >= 24 * 25

    return {
        "issued_at": _iso(live["issued_at"].iloc[:1])[0],
        "data_through": _iso(grid.index[-1:])[0],
        "recent": {"t": _iso(recent.index), "actual": _ints(recent)},
        "forecast": {
            "t": _iso(live["target_at"]),
            "model": _ints(live["predicted_mw"]),
            "lo": _ints(live["lower_mw"]),
            "hi": _ints(live["upper_mw"]),
        },
        "days": days,
        "generation_twh": {
            "months": monthly.index[full].tolist(),
            **{
                name: monthly.loc[full, f"gen_{f}_mw"].round(2).tolist()
                for f, name in FUELS.items()
            },
        },
        "unusual": [
            {"t": when, "actual": actual, "expected": expected, "score": round(float(z), 1)}
            for when, actual, expected, z in zip(
                _iso(unusual["timestamp_utc"]),
                _ints(unusual["actual_mw"]),
                _ints(unusual["expected_mw"]),
                unusual["score"],
                strict=True,
            )
        ],
        "metrics": json.loads(metrics.read_text(encoding="utf-8")),
    }
