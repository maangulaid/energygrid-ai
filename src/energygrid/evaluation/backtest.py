"""Rolling-origin backtest: refit on the 1st of each month, forecast every day of that month."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

import pandas as pd

from energygrid.evaluation.metrics import interval_coverage, mae, rmse, wape
from energygrid.models.intervals import apply_interval, error_quantiles
from energygrid.models.learners import fit, predict

ModelFactory = Callable[[], Any]


def rolling_backtest(
    table: pd.DataFrame, models: Mapping[str, ModelFactory], start: str, end: str
) -> pd.DataFrame:
    """Out-of-sample predictions for issues in [start, end], by UTC month."""
    out = []
    for month in pd.date_range(start, end, freq="MS", tz="UTC"):
        block = table[
            (table["issued_at"] >= month) & (table["issued_at"] < month + pd.offsets.MonthBegin(1))
        ]
        block = block[block["issued_at"] < pd.Timestamp(end, tz="UTC") + pd.Timedelta(days=1)]
        if block.empty:
            continue
        # The model for a month may only learn from labels public at that month's first issue.
        cutoff = block["cutoff"].min()
        preds = {name: predict(fit(make(), table, cutoff), block) for name, make in models.items()}
        out.append(block.assign(**preds))
    return pd.concat(out, ignore_index=True)


def add_intervals(scored: pd.DataFrame, column: str, level: float = 0.8) -> pd.DataFrame:
    """Monthly recalibrated intervals. The first month has no history, so it stays missing."""
    parts = []
    for _, block in scored.groupby(scored["issued_at"].dt.strftime("%Y-%m")):
        q = error_quantiles(scored, column, block["cutoff"].min(), level)
        parts.append(apply_interval(block, column, q))
    return scored.join(pd.concat(parts))


def summarise(scored: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """One row per model. Only hours where every model has a value count, so it is a fair race."""
    rows = scored.dropna(subset=["actual_mw", *columns])
    day = rows["target_local_date"]
    peak = rows.loc[rows.groupby(["issued_at", day])["actual_mw"].idxmax()]
    out = []
    for c in columns:
        out.append(
            {
                "model": c,
                "hours": len(rows),
                "mae_mw": mae(rows["actual_mw"], rows[c]),
                "rmse_mw": rmse(rows["actual_mw"], rows[c]),
                "wape": wape(rows["actual_mw"], rows[c]),
                "peak_hour_mae_mw": mae(peak["actual_mw"], peak[c]),
                "bias_mw": float((rows[c] - rows["actual_mw"]).mean()),
            }
        )
    return pd.DataFrame(out).set_index("model")


def coverage(scored: pd.DataFrame) -> float:
    return interval_coverage(scored["actual_mw"], scored["lower_mw"], scored["upper_mw"])
