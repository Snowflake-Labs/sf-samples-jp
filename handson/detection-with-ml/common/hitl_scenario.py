"""Synthesize a review-result scenario for REVIEW (called by module 05).

For n items of the queue (HIGH / MID; all items if None), each reviewer makes the same judgement as the true
label (TRUE_FRAUD) with probability acc. FRAUD judgements and scores of 0.4-0.6 are confirmed by a second
reviewer, and if the judgements differ a manager decides (the manager is also correct with probability acc
and can be wrong).
"""

import numpy as np
import pandas as pd

from . import i18n


def generate_decisions(
    queue_mid: pd.DataFrame,
    truth: pd.DataFrame,
    n: int | None = 300,
    seed: int = 42,
    acc: float = 0.95,
):
    """queue_mid: TX_ID, SCORE. truth: TX_ID, IS_FRAUD. Returns a DataFrame in DECISIONS format."""
    rng = np.random.default_rng(seed)
    df = queue_mid.merge(truth, on="TX_ID")
    df = df.sample(
        n=len(df) if n is None else min(n, len(df)), random_state=seed
    ).reset_index(drop=True)

    def judge(is_fraud):
        ok = rng.random() < acc
        return (
            ("FRAUD" if is_fraud else "LEGIT")
            if ok
            else ("LEGIT" if is_fraud else "FRAUD")
        )

    rows = []
    base = pd.Timestamp("2026-11-02 09:00:00")
    for i, r in df.iterrows():
        d1 = judge(r.IS_FRAUD)
        t = base + pd.Timedelta(minutes=int(i))
        rows.append((r.TX_ID, "reviewer_a", d1, 1, "", t))
        if d1 == "FRAUD" or 0.4 <= r.SCORE <= 0.6:
            d2 = judge(r.IS_FRAUD)
            if d2 != d1:
                rows.append(
                    (
                        r.TX_ID,
                        "reviewer_b",
                        d2,
                        2,
                        i18n.t("判定が分かれたため保留", "Held because judgements differed"),
                        t + pd.Timedelta(minutes=30),
                    )
                )
                rows.append(
                    (
                        r.TX_ID,
                        "manager",
                        judge(r.IS_FRAUD),
                        2,
                        i18n.t("上長判断", "Manager decision"),
                        t + pd.Timedelta(hours=2),
                    )
                )
            else:
                rows.append(
                    (r.TX_ID, "reviewer_b", d2, 2, "", t + pd.Timedelta(minutes=30))
                )
    out = pd.DataFrame(
        rows,
        columns=[
            "TX_ID",
            "REVIEWER",
            "DECISION",
            "REVIEW_ROUND",
            "COMMENT",
            "DECIDED_AT",
        ],
    )
    return out
