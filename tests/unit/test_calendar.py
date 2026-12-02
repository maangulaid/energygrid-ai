from __future__ import annotations

import pandas as pd

from energygrid.features.calendar import calendar_features


def test_calendar_features_local_time_and_holidays() -> None:
    idx = pd.date_range("2024-07-04T05:00Z", periods=24, freq="h", tz="UTC")
    df = calendar_features(idx, "America/Chicago")
    assert df.loc[idx[0], "hour_local"] == 0  # 05:00Z = 00:00 CDT
    assert df["is_holiday"].all()  # Independence Day, local date
    assert df[["hour_sin", "hour_cos"]].abs().max().max() <= 1.0
