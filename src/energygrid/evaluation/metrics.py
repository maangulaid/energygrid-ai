"""Forecast error metrics. Units: MW unless stated. NaNs are excluded pairwise."""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

ArrayLike = npt.ArrayLike


def _pair(y_true: ArrayLike, y_pred: ArrayLike) -> tuple[npt.NDArray[np.float64], ...]:
    t = np.asarray(y_true, dtype=float)
    p = np.asarray(y_pred, dtype=float)
    if t.shape != p.shape:
        raise ValueError(f"shape mismatch {t.shape} vs {p.shape}")
    mask = ~(np.isnan(t) | np.isnan(p))
    return t[mask], p[mask]


def mae(y_true: ArrayLike, y_pred: ArrayLike) -> float:
    t, p = _pair(y_true, y_pred)
    return float(np.mean(np.abs(t - p))) if t.size else float("nan")


def rmse(y_true: ArrayLike, y_pred: ArrayLike) -> float:
    t, p = _pair(y_true, y_pred)
    return float(np.sqrt(np.mean((t - p) ** 2))) if t.size else float("nan")


def wape(y_true: ArrayLike, y_pred: ArrayLike) -> float | None:
    """Weighted absolute percentage error; None when the denominator is zero."""
    t, p = _pair(y_true, y_pred)
    denom = float(np.sum(np.abs(t)))
    if denom == 0.0:
        return None
    return float(np.sum(np.abs(t - p)) / denom)


def skill_score(mae_model: float, mae_reference: float) -> float:
    """1 - MAE_model / MAE_reference. Positive = better than the reference."""
    if mae_reference == 0:
        raise ZeroDivisionError("reference MAE is zero")
    return 1.0 - mae_model / mae_reference


def interval_coverage(y_true: ArrayLike, lower: ArrayLike, upper: ArrayLike) -> float:
    t = np.asarray(y_true, dtype=float)
    lo = np.asarray(lower, dtype=float)
    hi = np.asarray(upper, dtype=float)
    mask = ~(np.isnan(t) | np.isnan(lo) | np.isnan(hi))
    if not mask.any():
        return float("nan")
    return float(np.mean((t[mask] >= lo[mask]) & (t[mask] <= hi[mask])))
