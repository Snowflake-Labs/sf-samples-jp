"""Pure MLOps functions (PSI, promotion decision). They do not depend on Snowflake, so pytest can verify them."""

import json

import numpy as np
import pandas as pd

from . import i18n
from . import metrics as M

PSI_WARN = 0.1
PSI_ALERT = 0.25


def psi(expected, actual, bins: int = 10, eps: float = 1e-4, edges=None) -> float:
    """Population Stability Index. Bins come from the quantiles of expected (the baseline), or from edges if given.

    Duplicate quantiles (when scores pile up near 0) are removed. Rule of thumb: <0.1 stable / 0.1-0.25 caution /
    >0.25 major shift.
    """
    e = np.asarray(expected, dtype=float)
    a = np.asarray(actual, dtype=float)
    if edges is None:
        edges = np.unique(np.quantile(e, np.linspace(0, 1, bins + 1)))
        if len(edges) < 3:
            return 0.0
        edges[0], edges[-1] = -np.inf, np.inf
    else:
        edges = np.asarray(edges, dtype=float)
    pe = np.histogram(e, bins=edges)[0] / len(e)
    pa = np.histogram(a, bins=edges)[0] / len(a)
    pe, pa = np.clip(pe, eps, None), np.clip(pa, eps, None)
    return float(np.sum((pa - pe) * np.log(pa / pe)))


def recall_at_precision(df: pd.DataFrame, label: str, score: str, min_p: float = 0.5):
    """Maximum Recall within the range where Precision >= min_p (checked by growing the count in descending score order).

    Only the end of each group of tied scores is a possible cut (a threshold takes all tied rows together), so many ties
    cannot inflate the Recall.
    """
    d = df.sort_values(score, ascending=False, kind="mergesort")
    y = d[label].to_numpy().astype(bool)
    if y.sum() == 0:
        return 0.0
    sc = d[score].to_numpy().astype(float)
    tp = np.cumsum(y)
    prec = tp / np.arange(1, len(y) + 1)
    ok = (prec >= min_p) & np.r_[sc[1:] != sc[:-1], True]
    return float(tp[ok].max() / y.sum()) if ok.any() else 0.0


def summarize(df: pd.DataFrame, label: str, score: str, threshold: float = 0.5) -> dict:
    """Metrics used for promotion decisions and experiment records (PR-AUC, Recall@Precision0.5, Recall at the threshold, expected cost)."""
    t = M.threshold_table(df, label, score, thresholds=[threshold]).iloc[0]
    return {
        "pr_auc": float(M.pr_auc(df, label, score)),
        "recall_at_p50": recall_at_precision(df, label, score, 0.5),
        "recall_at_th": float(t.recall),
        "precision_at_th": float(t.precision),
        "cost": float(t.cost),
        "alerts": int(t.alerts),
    }


# Segments with fewer frauds than this have large Recall fluctuation (about +/-10pt at 20 cases), so they are not used for pass/fail
MIN_SEGMENT_POSITIVES = 50


def segment_recall(
    df, label, score, seg_col, threshold=0.5, min_pos=MIN_SEGMENT_POSITIVES
) -> dict:
    out = {}
    for seg, g in df.groupby(seg_col):
        y = g[label].astype(bool)
        if y.sum() >= min_pos:
            out[seg] = float(((g[score] >= threshold) & y).sum() / y.sum())
    return out


def decide_promotion(
    champ: dict,
    chall: dict,
    champ_seg: dict | None = None,
    chall_seg: dict | None = None,
    min_recall_gain: float = 0.02,
    max_seg_drop: float = 0.05,
):
    """Promotion criteria (PR-AUC, Recall at Precision 0.5, expected cost, per-segment degradation).
    Returns (whether promotion is allowed, list of per-criterion results).

    If per-segment Recall is not passed, that criterion is "not evaluated" (always passes), and its name says so."""
    checks = [
        {
            "criterion": i18n.t("PR-AUC が Champion 以上", "PR-AUC is at least the Champion's"),
            "champion": champ["pr_auc"],
            "challenger": chall["pr_auc"],
            "pass": chall["pr_auc"] >= champ["pr_auc"],
        },
        {
            "criterion": i18n.t(
                f"Precision0.5 での Recall が +{min_recall_gain * 100:.0f}pt 以上",
                f"Recall at Precision 0.5 is higher by at least {min_recall_gain * 100:.0f}pt",
            ),
            "champion": champ["recall_at_p50"],
            "challenger": chall["recall_at_p50"],
            "pass": chall["recall_at_p50"] - champ["recall_at_p50"] >= min_recall_gain,
        },
        {
            "criterion": i18n.t("期待コストが小さい", "Expected cost is lower"),
            "champion": champ["cost"],
            "challenger": chall["cost"],
            "pass": chall["cost"] < champ["cost"],
        },
    ]
    worst, worst_seg = 0.0, None
    for seg, rc in (champ_seg or {}).items():
        drop = rc - (chall_seg or {}).get(seg, rc)
        if drop > worst:
            worst, worst_seg = drop, seg
    seg_note = (
        i18n.t(
            f"不正 {MIN_SEGMENT_POSITIVES} 件以上のセグメントのみ",
            f"only segments with at least {MIN_SEGMENT_POSITIVES} frauds",
        )
        if champ_seg
        else i18n.t(
            "セグメント別の Recall が渡されていないため未評価",
            "not evaluated: per-segment Recall was not provided",
        )
    )
    checks.append(
        {
            "criterion": i18n.t(
                f"劣化が {max_seg_drop * 100:.0f}pt を超えるセグメントがない（{seg_note}）",
                f"No segment degrades by more than {max_seg_drop * 100:.0f}pt ({seg_note})",
            ),
            "champion": 0.0,
            "challenger": worst,
            "detail": worst_seg,
            "pass": worst <= max_seg_drop,
        }
    )
    return all(c["pass"] for c in checks), checks


def should_retrain(psi_value: float, n_new_labels: int, label_threshold: int = 300):
    """Retraining trigger: drift (PSI >= 0.25) or at least N reviewed labels."""
    reasons = []
    if psi_value >= PSI_ALERT:
        reasons.append(
            i18n.t(
                f"ドリフト検知 (PSI={psi_value:.3f} >= {PSI_ALERT})",
                f"Drift detected (PSI={psi_value:.3f} >= {PSI_ALERT})",
            )
        )
    if n_new_labels >= label_threshold:
        reasons.append(
            i18n.t(
                f"確定ラベル {n_new_labels} 件 >= {label_threshold}",
                f"Confirmed labels: {n_new_labels} >= {label_threshold}",
            )
        )
    return bool(reasons), reasons


def comparison_to_rows(results: dict) -> list[dict]:
    """Turn promotion comparison results into rows for storage. results: {Challenger name: (promotable, checks, metrics)}."""
    return [
        {
            "CHALLENGER": name,
            "OK": bool(ok),
            "CHECKS": json.dumps(checks, ensure_ascii=False, default=float),
            "METRICS": json.dumps(metrics, ensure_ascii=False, default=float),
        }
        for name, (ok, checks, metrics) in results.items()
    ]


def rows_to_comparison(rows: list[dict]) -> dict:
    """Inverse of comparison_to_rows. Used to read back saved comparison results (PROMOTION_COMPARISON)."""
    return {
        r["CHALLENGER"]: (bool(r["OK"]), json.loads(r["CHECKS"]), json.loads(r["METRICS"]))
        for r in rows
    }
