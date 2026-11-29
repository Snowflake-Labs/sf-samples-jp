"""Common evaluation functions (pandas-based). Cost assumption: FN = 50,000 JPY, FP = 1,000 JPY."""

import numpy as np
import pandas as pd

COST_FN = 50_000
COST_FP = 1_000


def _arr(df, col):
    return df[col].to_numpy()


def confusion(df: pd.DataFrame, label: str, pred: str) -> dict:
    y = _arr(df, label).astype(bool)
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
    y = _arr(df, label).astype(bool)
    s = _arr(df, score).astype(float)
    p, r, t = _pr_points(y, s)
    return np.r_[1.0, p], np.r_[0.0, r], t


def pr_auc(df: pd.DataFrame, label: str, score: str) -> float:
    """Average precision (step-wise approximation)."""
    y = _arr(df, label).astype(bool)
    if y.sum() == 0:
        return 0.0
    p, r, _ = _pr_points(y, _arr(df, score).astype(float))
    r0 = np.r_[0.0, r]
    return float(np.sum((r0[1:] - r0[:-1]) * p))


def roc_auc(df: pd.DataFrame, label: str, score: str) -> float:
    y = _arr(df, label).astype(bool)
    s = _arr(df, score).astype(float)
    n_pos, n_neg = int(y.sum()), int((~y).sum())
    if n_pos == 0 or n_neg == 0:
        return 0.0
    ranks = pd.Series(s).rank(method="average").to_numpy()
    return float((ranks[y].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))


def roc_curve(df: pd.DataFrame, label: str, score: str):
    y = _arr(df, label).astype(bool)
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
    y = _arr(df, label).astype(bool)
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
    ok = tbl[tbl.recall >= min_recall]
    if ok.empty:
        return float(tbl.loc[tbl.recall.idxmax(), "threshold"])
    return float(ok.loc[ok.precision.idxmax(), "threshold"])


def precision_at_k(df: pd.DataFrame, label: str, score: str, k: int = 240) -> dict:
    top = df.nlargest(k, score)
    y = top[label].astype(bool)
    total = int(df[label].astype(bool).sum())
    return {
        "k": k,
        "precision_at_k": float(y.mean()) if len(top) else 0.0,
        "recall_at_k": float(y.sum() / total) if total else 0.0,
    }


def sql_confusion_matrix(
    table: str,
    label_col: str,
    score_col: str,
    threshold: float,
    where: str | None = None,
) -> str:
    """Return SQL text that computes the confusion matrix and P/R/F1 inside Snowflake."""
    w = f"\nWHERE {where}" if where else ""
    return f"""WITH c AS (
  SELECT
    SUM(IFF({label_col} AND {score_col} >= {threshold}, 1, 0)) AS TP,
    SUM(IFF(NOT {label_col} AND {score_col} >= {threshold}, 1, 0)) AS FP,
    SUM(IFF({label_col} AND {score_col} < {threshold}, 1, 0)) AS FN,
    SUM(IFF(NOT {label_col} AND {score_col} < {threshold}, 1, 0)) AS TN
  FROM {table}{w}
)
SELECT TP, FP, FN, TN,
  TP / NULLIF(TP + FP, 0) AS PRECISION,
  TP / NULLIF(TP + FN, 0) AS RECALL,
  2 * TP / NULLIF(2 * TP + FP + FN, 0) AS F1
FROM c"""


def tau_high(
    df: pd.DataFrame, label: str, score: str, floor: float = 0.9, min_n: int = 10
):
    """Lower bound tau_h of the HIGH band: the minimum score at the largest count where cumulative Precision
    (in descending score order) is at least floor.

    Counts below the top min_n rows are excluded. Returns None if nothing qualifies. Same definition as
    MONITORING.BAND_CONFIG (the ENQUEUE SQL).
    """
    d = df.sort_values([score], ascending=False, kind="mergesort").reset_index(
        drop=True
    )
    y = d[label].to_numpy().astype(bool)
    prec = np.cumsum(y) / np.arange(1, len(y) + 1)
    ok = np.where((prec >= floor) & (np.arange(1, len(y) + 1) >= min_n))[0]
    return float(d[score].iloc[ok.max()]) if len(ok) else None


def band_of(score, tau_h: float, tau_l: float) -> str:
    """Assign a score to a band (HIGH / MID / LOW)."""
    return "HIGH" if score >= tau_h else ("MID" if score >= tau_l else "LOW")
