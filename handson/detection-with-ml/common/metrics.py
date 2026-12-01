"""Common evaluation functions (pandas-based). Cost assumption: FN = 50,000 JPY, FP = 1,000 JPY."""

import numpy as np
import pandas as pd

COST_FN = 50_000
COST_FP = 1_000


def _arr(df, col):
    return df[col].to_numpy()


def _labels(df, col) -> np.ndarray:
    """Label column as a boolean array. Missing labels raise instead of being silently counted as True/False."""
    ser = df[col]
    if ser.isna().any():
        raise ValueError(
            f"Label column '{col}' has {int(ser.isna().sum())} missing value(s). "
            "Drop or resolve them first (a missing label is neither fraud nor legitimate)."
        )
    return ser.to_numpy().astype(bool)


def confusion(df: pd.DataFrame, label: str, pred: str) -> dict:
    y = _labels(df, label)
    p = _arr(df, pred).astype(bool)
    return {
        "TP": int((y & p).sum()),
        "FP": int((~y & p).sum()),
        "FN": int((y & ~p).sum()),
        "TN": int((~y & ~p).sum()),
    }


def prf(df: pd.DataFrame, label: str, pred: str, beta: float = 1.0) -> dict:
    c = confusion(df, label, pred)
    tp, fp, fn = c["TP"], c["FP"], c["FN"]
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    b2 = beta**2
    f = (
        (1 + b2) * precision * recall / (b2 * precision + recall)
        if precision + recall
        else 0.0
    )
    return {
        "precision": precision,
        "recall": recall,
        "f1" if beta == 1.0 else f"f{beta:g}": f,
        **c,
    }


def _pr_points(y, s):
    order = np.argsort(-s, kind="mergesort")
    y = y[order]
    s = s[order]
    tp = np.cumsum(y)
    fp = np.cumsum(~y)
    # for tied scores, keep only the last position
    last = np.r_[s[1:] != s[:-1], True]
    tp, fp = tp[last], fp[last]
    pos = y.sum()
    precision = tp / (tp + fp)
    recall = tp / pos if pos else np.zeros_like(tp, dtype=float)
    return precision, recall, s[last]


def pr_curve(df: pd.DataFrame, label: str, score: str):
    """Return (precision, recall, thresholds), in ascending recall order with (1, 0) prepended.

    precision / recall are one element longer than thresholds because of the leading (1, 0)
    (same as sklearn's precision_recall_curve).
    """
    y = _labels(df, label)
    s = _arr(df, score).astype(float)
    p, r, t = _pr_points(y, s)
    return np.r_[1.0, p], np.r_[0.0, r], t


def pr_auc(df: pd.DataFrame, label: str, score: str) -> float:
    """Average precision (step-wise approximation). NaN if there is no positive label (undefined)."""
    y = _labels(df, label)
    if y.sum() == 0:
        return float("nan")
    p, r, _ = _pr_points(y, _arr(df, score).astype(float))
    r0 = np.r_[0.0, r]
    return float(np.sum((r0[1:] - r0[:-1]) * p))


def roc_auc(df: pd.DataFrame, label: str, score: str) -> float:
    """ROC-AUC (rank-sum form). NaN if only one class is present (undefined; 0.0 would read as 'perfectly reversed')."""
    y = _labels(df, label)
    s = _arr(df, score).astype(float)
    n_pos, n_neg = int(y.sum()), int((~y).sum())
    if n_pos == 0 or n_neg == 0:
        return float("nan")
    ranks = pd.Series(s).rank(method="average").to_numpy()
    return float((ranks[y].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))


def roc_curve(df: pd.DataFrame, label: str, score: str):
    y = _labels(df, label)
    s = _arr(df, score).astype(float)
    order = np.argsort(-s, kind="mergesort")
    y, s = y[order], s[order]
    tp, fp = np.cumsum(y), np.cumsum(~y)
    last = np.r_[s[1:] != s[:-1], True]
    return np.r_[0.0, fp[last] / max((~y).sum(), 1)], np.r_[
        0.0, tp[last] / max(y.sum(), 1)
    ]


def threshold_table(
    df: pd.DataFrame,
    label: str,
    score: str,
    thresholds=None,
    cost_fn: float = COST_FN,
    cost_fp: float = COST_FP,
) -> pd.DataFrame:
    """Per-threshold TP/FP/FN/TN, Precision/Recall/F1, alert count, and cost."""
    if thresholds is None:
        thresholds = np.round(np.arange(0.05, 1.0, 0.05), 2)
    y = _labels(df, label)
    s = _arr(df, score).astype(float)
    rows = []
    for th in thresholds:
        p = s >= th
        tp, fp = int((y & p).sum()), int((~y & p).sum())
        fn, tn = int((y & ~p).sum()), int((~y & ~p).sum())
        pre = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * pre * rec / (pre + rec) if pre + rec else 0.0
        rows.append(
            {
                "threshold": float(th),
                "TP": tp,
                "FP": fp,
                "FN": fn,
                "TN": tn,
                "precision": pre,
                "recall": rec,
                "f1": f1,
                "alerts": tp + fp,
                "cost": fn * cost_fn + fp * cost_fp,
            }
        )
    return pd.DataFrame(rows)


def best_threshold(tbl: pd.DataFrame, criterion: str = "cost", min_recall: float = 0.8):
    """criterion: 'cost' (minimum expected cost) / 'recall' (maximum Precision subject to Recall >= min_recall)."""
    if criterion == "cost":
        return float(tbl.loc[tbl.cost.idxmin(), "threshold"])
    if criterion != "recall":
        raise ValueError(f"Unknown criterion: {criterion!r} (use 'cost' or 'recall')")
    ok = tbl[tbl.recall >= min_recall]
    if ok.empty:
        raise ValueError(
            f"No threshold in the table reaches Recall >= {min_recall} (max Recall is {tbl.recall.max():.3f}). "
            "Lower min_recall or extend the thresholds."
        )
    return float(ok.loc[ok.precision.idxmax(), "threshold"])


def precision_at_k(df: pd.DataFrame, label: str, score: str, k: int = 240) -> dict:
    """Precision / Recall among the top-k scores.

    Rows tied with the k-th score are shared proportionally (expected value), so the result does not depend on row
    order. If k exceeds the number of rows, all rows are used (the denominator is the number of rows).
    """
    y = _labels(df, label)
    s = df[score].to_numpy().astype(float)
    n = len(s)
    total = int(y.sum())
    k_eff = min(int(k), n)
    if k_eff <= 0:
        return {"k": k, "precision_at_k": 0.0, "recall_at_k": 0.0}
    kth = np.sort(s)[::-1][k_eff - 1]
    above = s > kth
    tied = s == kth
    need = k_eff - int(above.sum())
    tp = float(y[above].sum()) + float(y[tied].sum()) * need / int(tied.sum())
    return {
        "k": k,
        "precision_at_k": tp / k_eff,
        "recall_at_k": tp / total if total else 0.0,
    }


def sql_confusion_matrix(
    table: str,
    label_col: str,
    score_col: str,
    threshold: float,
    where: str | None = None,
) -> str:
    """Return SQL text that computes the confusion matrix and P/R/F1 inside Snowflake.

    Rows whose label is NULL (not confirmed yet) fit none of TP / FP / FN / TN; they are counted in NULL_LABELS so that
    TP + FP + FN + TN + NULL_LABELS equals the number of rows."""
    w = f"\nWHERE {where}" if where else ""
    return f"""WITH c AS (
  SELECT
    SUM(IFF({label_col} AND {score_col} >= {threshold}, 1, 0)) AS TP,
    SUM(IFF(NOT {label_col} AND {score_col} >= {threshold}, 1, 0)) AS FP,
    SUM(IFF({label_col} AND {score_col} < {threshold}, 1, 0)) AS FN,
    SUM(IFF(NOT {label_col} AND {score_col} < {threshold}, 1, 0)) AS TN,
    SUM(IFF({label_col} IS NULL, 1, 0)) AS NULL_LABELS
  FROM {table}{w}
)
SELECT TP, FP, FN, TN, NULL_LABELS,
  TP / NULLIF(TP + FP, 0) AS PRECISION,
  TP / NULLIF(TP + FN, 0) AS RECALL,
  2 * TP / NULLIF(2 * TP + FP + FN, 0) AS F1
FROM c"""


def tau_high(
    df: pd.DataFrame, label: str, score: str, floor: float = 0.9, min_n: int = 10
):
    """Lower bound tau_h of the HIGH band: the lowest score at which the cumulative Precision is at least floor.

    Rows with the same score are always taken together (``score >= tau_h`` selects all of them), so the Precision of
    the rows at or above the returned score is guaranteed to be >= floor. Candidates with fewer than min_n rows at or
    above the score are excluded. Returns None if nothing qualifies. Same definition as MONITORING.BAND_CONFIG
    (the ENQUEUE SQL).
    """
    d = df.sort_values([score], ascending=False, kind="mergesort").reset_index(
        drop=True
    )
    y = _labels(d, label)
    s = d[score].to_numpy().astype(float)
    n = np.arange(1, len(y) + 1)
    prec = np.cumsum(y) / n
    last_of_tie = np.r_[s[1:] != s[:-1], True]
    ok = np.where((prec >= floor) & (n >= min_n) & last_of_tie)[0]
    return float(s[ok.max()]) if len(ok) else None


def band_of(score, tau_h: float, tau_l: float) -> str:
    """Assign a score to a band (HIGH / MID / LOW)."""
    return "HIGH" if score >= tau_h else ("MID" if score >= tau_l else "LOW")
