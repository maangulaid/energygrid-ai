"""The two trained models. Both predict demand as a ratio of the recent demand level.

Predicting a ratio (not raw MW) lets a model trained on last year's grid keep working as
Texas demand grows.
"""

from __future__ import annotations

from typing import Any

import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost.sklearn import XGBRegressor

from energygrid.features.builder import FEATURES

SEED = 7
CATEGORICAL = ["hour_local", "dow_local", "lag_day_dow"]


def ridge(alpha: float = 10.0) -> Pipeline:
    numeric = [f for f in FEATURES if f not in CATEGORICAL]
    prep = ColumnTransformer(
        [
            ("num", make_pipeline(SimpleImputer(), StandardScaler()), numeric),
            ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
        ]
    )
    return Pipeline([("prep", prep), ("model", Ridge(alpha=alpha))])


def xgb(**params: Any) -> XGBRegressor:
    defaults: dict[str, Any] = {
        "n_estimators": 700,
        "learning_rate": 0.03,
        "max_depth": 6,
        "min_child_weight": 40,
        "subsample": 0.8,
        "colsample_bytree": 0.7,
        "reg_lambda": 5.0,
        "tree_method": "hist",
        "random_state": SEED,
        "n_jobs": 4,
    }
    return XGBRegressor(**{**defaults, **params})


def training_rows(table: pd.DataFrame, cutoff: pd.Timestamp) -> pd.DataFrame:
    """Rows whose label was already public at `cutoff` and that have every key input."""
    ok = (table["target_at"] <= cutoff) & table["actual_mw"].notna() & table["level_mw"].notna()
    return table[ok & table["temp_c"].notna() & table["lag_week_ratio"].notna()]


def fit(model: Any, table: pd.DataFrame, cutoff: pd.Timestamp) -> Any:
    rows = training_rows(table, cutoff)
    return model.fit(rows[FEATURES], rows["actual_mw"] / rows["level_mw"])


def predict(model: Any, table: pd.DataFrame) -> pd.Series:
    return pd.Series(model.predict(table[FEATURES]), index=table.index) * table["level_mw"]
