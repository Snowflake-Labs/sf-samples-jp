"""Retraining job that incorporates HITL review results (runs as an ML Job on Container Runtime in a Compute Pool).

Train on TRAIN + PROD_1; for PROD_1, IS_FRAUD is overwritten by REVIEW.LABELS where a label exists.
The result is registered in the Model Registry with the alias CHALLENGER (it is not promoted to PRODUCTION).
With --no-hitl, REVIEW.LABELS is not used and a comparison (ablation) model is built (no alias).
With --version AUTO, a new version name (V3, V4, ...) is used. If a version with the same name already exists,
only that version is re-registered (other versions are not deleted). Replacing a version that holds PRODUCTION is refused.
TEST is evaluated with the true label TRUE_FRAUD (known because the data is synthetic).

Usage: python retrain.py --name FRAUD_XGB --version V2 --alias CHALLENGER
       python retrain.py --name FRAUD_XGB --version V2_NOHITL --alias NONE --no-hitl
Submit it together with fraud_train.py, registry.py and metrics.py (all in common/) placed in the same directory.
"""

import argparse
import json
import random
import time

import fraud_train as train
import registry
from metrics import pr_auc

DB = "DETECTION_ML_STUDY"


def get_session():
    from snowflake.snowpark import Session

    try:
        from snowflake.snowpark.context import get_active_session

        return get_active_session()
    except Exception:  # noqa: BLE001
        from snowflake.ml.utils.connection_params import SnowflakeLoginOptions

        return Session.builder.configs(SnowflakeLoginOptions()).create()


def load(session, use_hitl=True):
    cols = ", ".join(f"f.{c}" for c in train.FEATURES)
    labels = (
        f"{DB}.REVIEW.LABELS"
        if use_hitl
        else f"(SELECT * FROM {DB}.REVIEW.LABELS WHERE FALSE)"
    )
    df = session.sql(f"""
SELECT f.TX_ID, f.PERIOD, {cols}, f.TRUE_FRAUD,
       COALESCE(l.IS_FRAUD, f.IS_FRAUD) AS IS_FRAUD, (l.TX_ID IS NOT NULL) AS REVIEWED,
       (l.TX_ID IS NOT NULL AND l.IS_FRAUD <> f.IS_FRAUD) AS FLIPPED, f.IS_FRAUD AS BASE_LABEL
FROM {DB}.FEATURES.TX_FEATURES f
LEFT JOIN {labels} l USING (TX_ID)
WHERE f.PERIOD IN ('TRAIN', 'PROD_1', 'TEST')
ORDER BY f.TX_ID""").to_pandas()
    return train.stable_order(df)


def main(argv=None, session=None):
    """Passing argv / session lets the notebook process run the same logic in-process (RUN_MODE=LIGHT)."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="FRAUD_XGB")
    ap.add_argument("--version", default="V2")
    ap.add_argument("--alias", default="CHALLENGER")
    ap.add_argument("--no-hitl", action="store_true")
    a = ap.parse_args(argv)
    t0 = time.time()
    session = session or get_session()
    session.use_database(DB)
    if a.version.upper() == "AUTO":
        a.version = registry.next_version_name(registry.list_versions(session, a.name))
    elif registry.has_version(session, a.name, a.version) and registry.holds_alias(
        session, a.name, a.version, "PRODUCTION"
    ):
        raise SystemExit(f"{a.version} holds PRODUCTION and is not replaced. Use --version AUTO to create a new version")
    df = load(session, use_hitl=not a.no_hitl)
    tr = df[df.PERIOD.isin(["TRAIN", "PROD_1"])]
    te = df[df.PERIOD == "TEST"].copy()
    x_tr, y_tr = train.prepare(tr), tr.IS_FRAUD.astype(bool)
    model = train.train_xgb(x_tr, y_tr)
    te["SCORE"] = model.predict_proba(train.prepare(te))[:, 1]
    te["TRUE_FRAUD"] = te.TRUE_FRAUD.astype(bool)
    m = {
        "pr_auc_test": float(pr_auc(te, "TRUE_FRAUD", "SCORE")),
        "use_review_labels": not a.no_hitl,
        "train_period": "TRAIN+PROD_1",
        "n_train": len(tr),
        "n_train_fraud": int(y_tr.sum()),
        "n_reviewed_labels": int(tr.REVIEWED.sum()),
        "n_labels_flipped_by_review": int(tr.FLIPPED.sum()),
        "feature_importance": {
            r.feature: float(r.importance)
            for r in train.feature_importance(model).itertuples()
        },
    }
    comment = (
        "Retrained on TRAIN+PROD_1 WITHOUT review labels (ablation)"
        if a.no_hitl
        else "Retrained on TRAIN+PROD_1 with REVIEW.LABELS applied (HITL feedback)"
    )
    # When the V2 and V2_NOHITL jobs register to the same model at the same time, SHOW VERSIONS can be briefly empty and fail.
    # Wait a little and retry (each attempt can safely re-register via log_or_replace).
    for attempt in range(1, 5):
        try:
            registry.log_or_replace(
                session,
                model,
                a.name,
                a.version,
                x_tr.head(100),
                replace=True,
                metrics=m,
                comment=comment,
            )
            break
        except Exception as e:
            if attempt == 4:
                raise
            print(f"registration retry {attempt}: {type(e).__name__}: {str(e)[:120]}")
            time.sleep(5 * attempt + random.random() * 5)
    if a.alias and a.alias.upper() != "NONE":
        registry.set_alias(session, a.name, a.version, a.alias)
        registry.log_challenger_registered(
            session,
            a.name,
            a.version,
            f"HITL retraining (reviewed labels={m['n_reviewed_labels']})",
        )
    m.pop("feature_importance")
    m["version"], m["alias"], m["elapsed_sec"] = (
        a.version,
        a.alias,
        round(time.time() - t0, 1),
    )
    print("RETRAIN_RESULT " + json.dumps(m, ensure_ascii=False))


if __name__ == "__main__":
    main()
