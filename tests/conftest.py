from __future__ import annotations

import numpy as np
import pandas as pd
import pytest


@pytest.fixture
def hourly_demand() -> pd.Series:
    """Synthetic 6-week hourly demand with daily and weekly shape (MW, hour-beginning UTC)."""
    idx = pd.date_range("2024-01-01", periods=24 * 42, freq="h", tz="UTC")
    hours = idx.hour.to_numpy()
    dow = idx.day_of_week.to_numpy()
    values = 40_000 + 8_000 * np.sin(2 * np.pi * (hours - 6) / 24) - 3_000 * (dow >= 5)
    return pd.Series(values.astype(float), index=idx, name="demand_mw")
