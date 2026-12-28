from __future__ import annotations

from typing import Any, ClassVar

import numpy as np
import pandas as pd
import pytest

from energygrid.evaluation.backtest import add_intervals, rolling_backtest, summarise
from energygrid.features.builder import FEATURES
from energygrid.models.intervals import apply_interval, error_quantiles

RNG = np.random.default_rng(5)


class Spy:
    """Records the newest label each fit was allowed to see."""

    seen: ClassVar[list[float]] = []

    def fit(self, x: pd.DataFrame, y: pd.Series) -> Spy:
        Spy.seen.append(float(y.max()))
        return self

    def predict(self, x: pd.DataFrame) -> Any:
        return np.ones(len(x))


def _table() -> pd.DataFrame:
    issues = pd.date_range("2025-01-01 15:00", "2025-03-31 15:00", freq="D", tz="UTC")
    t = pd.MultiIndex.from_product([issues, range(1, 73)], names=["issued_at", "horizon_h"])
    df = t.to_frame(index=False)
    df["target_at"] = df["issued_at"] + pd.to_timedelta(df["horizon_h"], unit="h")
    df["cutoff"] = df["issued_at"] - pd.Timedelta(hours=10)
    for f in FEATURES:
        if f not in df:
            df[f] = 1.0
    df["hour_local"] = df["target_at"].dt.hour
    df["level_mw"] = 1.0
    df["actual_mw"] = df["target_at"].astype("int64").astype(float)  # the label IS the time
    df["target_local_date"] = df["target_at"].dt.date
    return df


@pytest.mark.leakage
def test_monthly_refit_never_sees_labels_after_its_cutoff() -> None:
    Spy.seen = []
    table = _table()
    rolling_backtest(table, {"m": Spy}, "2025-02-01", "2025-03-31")
    cutoffs = [
        float(pd.Series([pd.Timestamp(c)]).astype(table["target_at"].dtype).astype("int64").iloc[0])
        for c in ("2025-02-01 05:00Z", "2025-03-01 05:00Z")
    ]
    assert Spy.seen == cutoffs


def test_summary_scores_every_model_on_the_same_hours() -> None:
    table = _table().iloc[:144].assign(actual_mw=100.0, a=110.0, b=90.0)
    table.loc[0, "b"] = np.nan
    s = summarise(table, ["a", "b"])
    assert s["hours"].tolist() == [143, 143]
    assert s["mae_mw"].tolist() == [10.0, 10.0]
    assert s["bias_mw"].tolist() == [10.0, -10.0]


def test_intervals_hit_their_target_coverage_on_stable_errors() -> None:
    table = _table()
    table["pred"] = 50_000.0
    table["actual_mw"] = 50_000 * (1 + RNG.normal(0, 0.03, len(table)))
    cutoff = pd.Timestamp("2025-03-01", tz="UTC")
    later = table[table["issued_at"] >= cutoff]
    band = apply_interval(later, "pred", error_quantiles(table, "pred", cutoff))
    inside = later["actual_mw"].between(band["lower_mw"], band["upper_mw"]).mean()
    assert inside == pytest.approx(0.80, abs=0.03)


def test_first_month_has_no_interval_and_later_months_do() -> None:
    table = _table().assign(pred=100.0, actual_mw=101.0)
    out = add_intervals(table, "pred")
    first = out["issued_at"] < pd.Timestamp("2025-02-01", tz="UTC")
    assert out.loc[first, "lower_mw"].isna().all()
    assert out.loc[~first, "lower_mw"].notna().all()
