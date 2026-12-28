"""End-to-end steps behind the CLI: features -> backtest -> report -> live forecast."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from energygrid.anomaly.detector import THRESHOLD, injection_test, score
from energygrid.datasets import load_weights, region_weather
from energygrid.evaluation.backtest import (
    add_intervals,
    coverage,
    rolling_backtest,
    summarise,
)
from energygrid.features.builder import build_features, issue_times
from energygrid.models.intervals import apply_interval, error_quantiles
from energygrid.models.learners import fit, predict, ridge, training_rows, xgb

# Design locked on the validation period before 2026 was scored (see docs/model_card.md).
CHAMPION = "xgboost"
MODELS: dict[str, Callable[[], Any]] = {"ridge": ridge, CHAMPION: xgb}
FIRST_ISSUE = date(2024, 3, 12)
VALIDATION_START = "2025-07-01"
TEST_START = "2026-01-01"
BASELINES = {"naive_day_mw": "naive_day", "naive_week_mw": "naive_week"}
ALL = ["naive_day", "naive_week", *MODELS]
OPERATOR = "ercot_day_ahead"


def load_inputs(data_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    processed = data_dir / "processed"
    weather = pd.read_parquet(processed / "weather.parquet")
    return pd.read_parquet(processed / "grid.parquet"), region_weather(weather, load_weights())


def last_full_issue(grid: pd.DataFrame) -> date:
    """Newest issue day whose whole 72 h window has already happened."""
    last = grid.index[grid["demand_mw"].notna()].max()
    day: date = (last - pd.Timedelta(hours=72 + 15)).date()
    return day


def run_backtest(data_dir: Path, end: date | None = None) -> pd.DataFrame:
    grid, weather = load_inputs(data_dir)
    stop = end or last_full_issue(grid)
    table = build_features(grid["demand_mw"], weather, issue_times(FIRST_ISSUE, stop))
    scored = rolling_backtest(table, MODELS, VALIDATION_START, stop.isoformat())
    scored = add_intervals(scored, CHAMPION).rename(columns=BASELINES)
    scored[OPERATOR] = (
        grid["eia_day_ahead_forecast_mw"].reindex(pd.DatetimeIndex(scored["target_at"])).to_numpy()
    )
    issue_day = pd.DatetimeIndex(scored["issued_at"]).tz_convert("America/Chicago").date
    scored["is_next_day"] = [
        t - i == timedelta(days=1)
        for t, i in zip(scored["target_local_date"], issue_day, strict=True)
    ]
    scored.to_parquet(data_dir / "processed" / "backtest.parquet")
    return scored


def _table(frame: pd.DataFrame) -> dict[str, Any]:
    out: dict[str, Any] = json.loads(frame.round(4).to_json(orient="index"))
    return out


def report(scored: pd.DataFrame, start: str, end: str | None = None) -> dict[str, Any]:
    """Every published number for one period, computed from the stored predictions."""
    rows = scored[scored["issued_at"] >= pd.Timestamp(start, tz="UTC")]
    if end:
        rows = rows[rows["issued_at"] < pd.Timestamp(end, tz="UTC")]
    rows = rows.dropna(subset=["actual_mw"])
    err = (rows[CHAMPION] - rows["actual_mw"]).abs()
    month = pd.DatetimeIndex(rows["issued_at"]).strftime("%Y-%m")
    by_h = {c: (rows[c] - rows["actual_mw"]).abs().groupby(rows["horizon_h"]).mean() for c in ALL}
    next_day = rows[rows["is_next_day"]]
    return {
        "first_issue": str(rows["issued_at"].min()),
        "last_issue": str(rows["issued_at"].max()),
        "issues": int(rows["issued_at"].nunique()),
        "all_horizons": _table(summarise(rows, ALL)),
        "next_day_vs_operator": _table(summarise(next_day, [*ALL, OPERATOR])),
        "interval_coverage_80": round(coverage(rows), 4),
        "interval_mean_width_mw": round(float((rows["upper_mw"] - rows["lower_mw"]).mean()), 1),
        "mae_by_horizon": {k: v.round(1).tolist() for k, v in by_h.items()},
        "champion_mae_by_month": err.groupby(month).mean().round(1).to_dict(),
    }


def next_day_series(scored: pd.DataFrame) -> pd.DataFrame:
    rows = scored[scored["is_next_day"]].set_index("target_at").sort_index()
    return rows[["actual_mw", CHAMPION]].asfreq("h")


def run_detection(data_dir: Path) -> pd.DataFrame:
    s = next_day_series(pd.read_parquet(data_dir / "processed" / "backtest.parquet"))
    z = score(s["actual_mw"], s[CHAMPION])
    out = s.assign(score=z)[z.abs() >= THRESHOLD].reset_index()
    out.columns = pd.Index(["timestamp_utc", "actual_mw", "expected_mw", "score"])
    out.to_parquet(data_dir / "processed" / "anomalies.parquet")
    return out


def write_report(data_dir: Path, out: Path) -> dict[str, Any]:
    scored = pd.read_parquet(data_dir / "processed" / "backtest.parquet")
    s = next_day_series(scored)
    planted = {
        f"{size:.0%}": injection_test(s["actual_mw"], s[CHAMPION], size)
        for size in (0.05, 0.1, 0.2, 0.3)
    }
    result = {
        "champion": CHAMPION,
        "anomaly_threshold": THRESHOLD,
        "anomaly_share_of_planted_errors_caught": planted,
        "validation": report(scored, VALIDATION_START, TEST_START),
        "test": report(scored, TEST_START),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def live_forecast(data_dir: Path, issue: datetime) -> pd.DataFrame:
    """Train on everything public at `issue` and forecast the next 72 hours."""
    grid, weather = load_inputs(data_dir)
    days = pd.Timestamp(issue).tz_convert("America/Chicago").date()
    table = build_features(grid["demand_mw"], weather, issue_times(FIRST_ISSUE, days))
    block = table[table["issued_at"] == table["issued_at"].max()].copy()
    cutoff = block["cutoff"].iloc[0]
    if grid.index[grid["demand_mw"].notna()].max() < cutoff:
        raise ValueError(f"grid data ends before the cutoff {cutoff}: run `ingest grid` first")
    block["predicted_mw"] = predict(fit(xgb(), table, cutoff), block)
    scored = pd.read_parquet(data_dir / "processed" / "backtest.parquet")
    band = apply_interval(block, "predicted_mw", error_quantiles(scored, CHAMPION, cutoff))
    out: pd.DataFrame = block[
        ["issued_at", "target_at", "horizon_h", "cutoff", "temp_c", "predicted_mw"]
    ]
    out = out.join(band).assign(training_rows=len(training_rows(table, cutoff)))
    out.to_parquet(data_dir / "processed" / "live_forecast.parquet")
    return out
