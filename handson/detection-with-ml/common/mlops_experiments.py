"""Recording runs in Experiment Tracking (FRAUD_DETECTION_EXP) and annotating Registry versions."""

import time

from snowflake.ml.experiment import ExperimentTracking

from common import fraud_train as train
from common import mlops as ml
from common import mlops_feature_store as fs_setup

DB = "DETECTION_ML_STUDY"
EXP = "FRAUD_DETECTION_EXP"

# (run name, training periods, whether to use REVIEW.LABELS, XGBoost override parameters)
RUNS = [
    ("V1_like", ["TRAIN"], False, {}),
    ("V1_like_depth3", ["TRAIN"], False, {"max_depth": 3}),
    ("V2_like_hitl", ["TRAIN", "PROD_1"], True, {}),
]


def _load_set(session, fs, base, agg, periods):
    ps = ",".join(f"'{p}'" for p in periods)
    ts = fs_setup.training_set(session, fs, base, agg, f"PERIOD IN ({ps})")
    return ts.to_pandas()


def run_all(session, fs, base, agg, threshold=0.5):
    """Execute the three runs and record metrics in the Experiment (re-created on every call). Returns a DataFrame of the metrics.

    The training / evaluation sets are pulled into pandas (about 0.23M rows in total) because the XGBoost training and the
    promotion metrics run in this process; everything else stays in Snowflake.
    """
    import pandas as pd

    exp = ExperimentTracking(session, database_name=DB, schema_name="MODELS")
    try:
        exp.delete_experiment(EXP)  # avoid run-name collisions on re-run
    except Exception as e:  # noqa: BLE001
        if not any(m in str(e).lower() for m in ("does not exist", "not found")):  # a missing experiment is fine; a privilege error is not
            raise
    exp.set_experiment(EXP)
    labels = session.table(f"{DB}.REVIEW.LABELS").to_pandas()
    lab = dict(zip(labels.TX_ID, labels.IS_FRAUD.astype(bool)))
    ev = {p: _load_set(session, fs, base, agg, [p]) for p in ("TEST", "PROD_2_DRIFT")}
    cache = {}
    rows = []
    for name, periods, use_labels, params in RUNS:
        key = tuple(periods)
        if key not in cache:  # the Feature Store load is paid once per set of periods and is not part of train_sec
            cache[key] = _load_set(session, fs, base, agg, periods)
        t0 = time.time()
        df = train.stable_order(cache[key])
        if use_labels:
            df["IS_FRAUD"] = [lab.get(t, y) for t, y in zip(df.TX_ID, df.IS_FRAUD)]
        y = df.IS_FRAUD.astype(bool)
        model = train.train_xgb(train.prepare(df), y, params)
        res = {}
        for p, e in ev.items():
            e = e.copy()
            e["SCORE"] = model.predict_proba(train.prepare(e))[:, 1]
            e["TRUE_FRAUD"] = e.TRUE_FRAUD.astype(bool)
            res[p] = ml.summarize(e, "TRUE_FRAUD", "SCORE", threshold)
        sec = time.time() - t0
        with exp.start_run(name):
            exp.log_params(
                {
                    **{
                        k: v
                        for k, v in train.XGB_PARAMS.items()
                        if k not in ("n_jobs", "eval_metric")
                    },
                    **params,
                    "train_periods": "+".join(periods),
                    "use_review_labels": use_labels,
                    "n_train": len(df),
                    "n_train_fraud": int(y.sum()),
                    "feature_source": "FEATURE_STORE(TX_BASE_FV,CUSTOMER_AGG_FV)",
                    "threshold": threshold,
                }
            )
            exp.log_metrics(
                {
                    "pr_auc_test": res["TEST"]["pr_auc"],
                    "pr_auc_drift": res["PROD_2_DRIFT"]["pr_auc"],
                    "recall_at_p50_drift": res["PROD_2_DRIFT"]["recall_at_p50"],
                    "recall_at_th_drift": res["PROD_2_DRIFT"]["recall_at_th"],
                    "cost_drift_jpy": res["PROD_2_DRIFT"]["cost"],
                    "train_sec": sec,
                }
            )
        rows.append(
            {
                "run": name,
                "train": "+".join(periods) + ("+review" if use_labels else ""),
                "max_depth": params.get("max_depth", train.XGB_PARAMS["max_depth"]),
                "pr_auc_test": res["TEST"]["pr_auc"],
                "pr_auc_drift": res["PROD_2_DRIFT"]["pr_auc"],
                "recall_p50_drift": res["PROD_2_DRIFT"]["recall_at_p50"],
                "recall_th_drift": res["PROD_2_DRIFT"]["recall_at_th"],
                "cost_man_drift": res["PROD_2_DRIFT"]["cost"] / 1e4,
                "sec": sec,
            }
        )
    return pd.DataFrame(rows)


def annotate_version(
    session, name, version, approver, eval_period, eval_metrics, train_period
):
    """Record the training period, evaluation metrics, approver, etc. on a Registry version as metrics (metadata)."""
    from common.registry import get_registry

    mv = get_registry(session).get_model(name).version(version)
    for k, v in {
        "train_period": train_period,
        "eval_period": eval_period,
        "approved_by": approver,
        **{
            f"eval_{k}": float(v)
            for k, v in eval_metrics.items()
            if k in ("pr_auc", "recall_at_p50", "cost")
        },
    }.items():
        mv.set_metric(k, v)
    return mv.show_metrics()
