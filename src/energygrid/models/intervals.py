"""Prediction intervals from the model's own recent, already-scored errors."""

from __future__ import annotations

import numpy as np
import pandas as pd


def error_quantiles(
    scored: pd.DataFrame, column: str, cutoff: pd.Timestamp, level: float = 0.8, days: int = 120
) -> pd.DataFrame:
    """Signed relative-error quantiles by forecast day (1-3) and 4-hour block of the day.

    `scored` must hold out-of-sample predictions. Only targets at or before `cutoff` are used.
    """
    recent = scored[
        (scored["target_at"] <= cutoff) & (scored["target_at"] > cutoff - pd.Timedelta(days=days))
    ]
    if recent.empty:  # no scored history yet, so no honest interval
        names = ["day", "block"]
        empty = pd.MultiIndex.from_arrays([[], []], names=names)
        return pd.DataFrame({"lo": [], "hi": []}, index=empty, dtype="float64")
    err = (recent["actual_mw"] - recent[column]) / recent[column]
    keys = [(recent["horizon_h"] - 1) // 24, recent["hour_local"] // 4]
    tail = (1 - level) / 2
    q = err.groupby(keys).quantile(np.array([tail, 1 - tail])).unstack()
    q.columns = ["lo", "hi"]
    q.index.names = ["day", "block"]
    return q


def apply_interval(table: pd.DataFrame, column: str, q: pd.DataFrame) -> pd.DataFrame:
    key = pd.MultiIndex.from_arrays([(table["horizon_h"] - 1) // 24, table["hour_local"] // 4])
    band = q.reindex(key).to_numpy()
    pred = table[column].to_numpy()
    return pd.DataFrame(
        {"lower_mw": pred * (1 + band[:, 0]), "upper_mw": pred * (1 + band[:, 1])},
        index=table.index,
    ).astype(np.float64)
