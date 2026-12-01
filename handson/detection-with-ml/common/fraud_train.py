"""Fraud detection model training (used in module 02 and reused by the retraining Jobs of modules 05 / 06)."""

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

SEED = 42
FEATURES = [
    "LOG_AMOUNT",
    "AMOUNT_RATIO",
    "HOUR",
    "IS_NIGHT",
    "IS_FOREIGN",
    "DEVICE_NEW",
    "CHANNEL_EC",
    "CAT_GROCERY",
    "CAT_RESTAURANT",
    "CAT_TRAVEL",
    "CAT_ELECTRONICS",
    "CAT_EC_DIGITAL",
    "CAT_FUEL",
    "CAT_LUXURY",
    "CAT_OTHER",
    "CNT_1H",
    "CNT_24H",
    "SUM_24H",
    "DAYS_SINCE_SIGNUP",
]
LABEL = "IS_FRAUD"
XGB_PARAMS = {
    "n_estimators": 200,
    "max_depth": 5,
    "learning_rate": 0.1,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "eval_metric": "aucpr",
    "random_state": SEED,
    "n_jobs": -1,
}


def stable_order(df: pd.DataFrame, key: str = "TX_ID") -> pd.DataFrame:
    """Fix the row order of the training data.

    The row order of to_pandas() varies between runs, which shifts XGBoost's subsample / colsample and
    mini-batch order, so the model changes even with the same seed. Sorting by the key keeps runs reproducible.
    """
    return df.sort_values(key, kind="mergesort").reset_index(drop=True)


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """Select FEATURES and convert them to float64 (boolean / object columns go through float). Column names stay upper-case."""
    out = df[FEATURES].copy()
    for c in out.columns:
        out[c] = (
            out[c].astype(float)
            if out[c].dtype == bool or out[c].dtype == object
            else out[c]
        )
    return out.astype("float64")


def train_logreg(x: pd.DataFrame, y) -> object:
    m = make_pipeline(
        StandardScaler(), LogisticRegression(max_iter=1000, class_weight="balanced")
    )
    return m.fit(x, np.asarray(y).astype(int))


def train_xgb(x: pd.DataFrame, y, params: dict | None = None) -> XGBClassifier:
    y = np.asarray(y).astype(int)
    spw = float((y == 0).sum() / max((y == 1).sum(), 1))
    p = {**XGB_PARAMS, **(params or {}), "scale_pos_weight": spw}
    return XGBClassifier(**p).fit(x, y)


def feature_importance(model) -> pd.DataFrame:
    return (
        pd.DataFrame({"feature": FEATURES, "importance": model.feature_importances_})
        .sort_values("importance", ascending=False)
        .reset_index(drop=True)
    )


BOOL_COLS = [
    "IS_NIGHT",
    "IS_FOREIGN",
    "DEVICE_NEW",
    "CHANNEL_EC",
    "CAT_GROCERY",
    "CAT_RESTAURANT",
    "CAT_TRAVEL",
    "CAT_ELECTRONICS",
    "CAT_EC_DIGITAL",
    "CAT_FUEL",
    "CAT_LUXURY",
    "CAT_OTHER",
]


def feature_exprs() -> str:
    """SELECT clause for inference (BOOLEAN becomes a 0/1 DOUBLE so types match on the Snowflake side)."""
    return ", ".join(
        f"IFF({c}, 1, 0)::DOUBLE AS {c}" if c in BOOL_COLS else f"{c}::DOUBLE AS {c}"
        for c in FEATURES
    )
