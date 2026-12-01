"""Per-column drift between a baseline and a monitored period (pure functions, no Snowflake dependency).

Used by common.mlops_ops.monitor_drift_table when the Model Monitor has no usable daily metrics. The binning follows
common.mlops.psi: bins from the quantiles of the baseline, probabilities clipped at EPS. Columns with few distinct values
(flags, hour of day) get one bin per value.
"""

import numpy as np
import pandas as pd

EPS = 1e-4  # same clipping as common.mlops.psi
MAX_CATEGORIES = 30  # a baseline column with at most this many distinct values is treated as discrete
MIN_MONITOR_DAYS = 7  # fewer daily Model Monitor values than this are not a usable average


def _clean(values) -> np.ndarray:
    out = pd.to_numeric(pd.Series(values), errors="coerce").dropna().to_numpy(dtype=float)
    if len(out) == 0:
        raise ValueError("no values to compare")
    return out


def binned_probs(baseline, current, bins: int = 10, max_categories: int = MAX_CATEGORIES):
    """Bin probabilities (baseline, current) of one column on the same bins."""
    b, c = _clean(baseline), _clean(current)
    values = np.unique(b)
    if len(values) <= max_categories:
        cats = np.union1d(values, np.unique(c))
        pb = np.array([(b == v).mean() for v in cats])
        pc = np.array([(c == v).mean() for v in cats])
        return pb, pc
    edges = np.unique(np.quantile(b, np.linspace(0, 1, bins + 1)))
    edges[0], edges[-1] = -np.inf, np.inf
    return np.histogram(b, bins=edges)[0] / len(b), np.histogram(c, bins=edges)[0] / len(c)


def psi_from_probs(pb, pc, eps: float = EPS) -> float:
    """PSI of two probability vectors (the same formula as common.mlops.psi)."""
    pb, pc = np.clip(pb, eps, None), np.clip(pc, eps, None)
    return float(np.sum((pc - pb) * np.log(pc / pb)))


def js_distance(pb, pc) -> float:
    """Jensen-Shannon distance (square root of the divergence, log base 2): 0 = same distribution, 1 = disjoint."""
    p, q = np.asarray(pb, dtype=float), np.asarray(pc, dtype=float)
    m = 0.5 * (p + q)

    def kl(x, y):
        k = x > 0
        return float(np.sum(x[k] * np.log2(x[k] / y[k])))

    return float(np.sqrt(max(0.0, 0.5 * kl(p, m) + 0.5 * kl(q, m))))


def drift_table(baseline: pd.DataFrame, current: pd.DataFrame, columns) -> pd.DataFrame:
    """One row per column: COLUMN, JS_DISTANCE, PSI (baseline vs. current)."""
    rows = []
    for col in columns:
        pb, pc = binned_probs(baseline[col], current[col])
        rows.append({"COLUMN": col, "JS_DISTANCE": js_distance(pb, pc), "PSI": psi_from_probs(pb, pc)})
    return pd.DataFrame(rows)


def needs_fallback(daily_frames, min_days: int = MIN_MONITOR_DAYS) -> bool:
    """True if the Model Monitor daily metrics are missing (no frame, an empty frame) or cover fewer than min_days days."""
    frames = list(daily_frames)
    return not frames or any(f is None or len(f) < min_days for f in frames)
