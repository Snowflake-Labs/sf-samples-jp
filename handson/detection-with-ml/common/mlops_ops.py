"""Deploy and run the pipeline (Task graph), compare, promote, and reset to the initial state for training."""

import json
import time
from pathlib import Path

import pandas as pd

from common import fraud_train as train
from common import i18n
from common import mlops_drift as drift
from common import mlops as ml
from common import registry

ROOT = Path(__file__).resolve().parents[1]

DB = "DETECTION_ML_STUDY"
NAME = "FRAUD_XGB"
DAG_TASKS = ["SCORE_BATCH", "ENQUEUE", "METRICS", "CHECK_DRIFT"]
DAG_EDGES = [
    ("SCORE_BATCH", "ENQUEUE"),
    ("SCORE_BATCH", "METRICS"),
    ("ENQUEUE", "CHECK_DRIFT"),
    ("METRICS", "CHECK_DRIFT"),
]


def deploy_dag(session):
    """Execute each statement of pipelines/fraud_dag.sql (Tasks stay SUSPENDED right after creation)."""
    text = (ROOT / "pipelines" / "fraud_dag.sql").read_text()
    for stmt in text.split("-- ;;")[1:]:
        if stmt.strip():
            session.sql(stmt.strip()).collect()


def suspend_dag(session):
    for t in reversed(DAG_TASKS):
        session.sql(f"ALTER TASK IF EXISTS {DB}.PIPELINES.{t} SUSPEND").collect()


def dag_state(session):
    rows = session.sql(f"SHOW TASKS IN SCHEMA {DB}.PIPELINES").collect()
    return {r["name"]: r["state"] for r in rows}


def run_dag(session, period, threshold=0.5, timeout=600, verbose=True):
    """Run the graph once with EXECUTE TASK and wait for all tasks to finish. Returns (state, seconds) per task."""
    try:
        return _run_dag(session, period, threshold, timeout, verbose)
    finally:
        suspend_dag(session)  # put child tasks back to SUSPEND on success, failure, or timeout


DAG_BAD_STATES = ("FAILED", "FAILED_AND_AUTO_SUSPENDED", "CANCELLED", "SKIPPED")


def dag_failures(latest):
    """{task: error message or state} for the tasks that ended without finishing the work (so waiting longer is pointless)."""
    return {k: (v["ERROR_MESSAGE"] or v["STATE"]) for k, v in latest.items() if v["STATE"] in DAG_BAD_STATES}


def _run_dag(session, period, threshold, timeout, verbose):
    t0 = time.time()
    for t in reversed(
        DAG_TASKS[1:]
    ):  # RESUME child tasks (the root stays SUSPENDED and is run with EXECUTE TASK)
        session.sql(f"ALTER TASK {DB}.PIPELINES.{t} RESUME").collect()
    start_ts = session.sql(
        "SELECT TO_VARCHAR(CURRENT_TIMESTAMP(), 'YYYY-MM-DD HH24:MI:SS TZHTZM')"
    ).collect()[0][0]
    cfg = json.dumps({"period": period, "threshold": threshold})
    session.sql(
        f"EXECUTE TASK {DB}.PIPELINES.SCORE_BATCH USING CONFIG = $${cfg}$$"
    ).collect()
    time.sleep(5)
    while True:
        h = session.sql(
            f"""SELECT NAME, STATE, ERROR_MESSAGE, DATEDIFF('second', QUERY_START_TIME, COMPLETED_TIME) AS SEC
FROM TABLE({DB}.INFORMATION_SCHEMA.TASK_HISTORY(SCHEDULED_TIME_RANGE_START => DATEADD('second', -5, TO_TIMESTAMP_LTZ('{start_ts}', 'YYYY-MM-DD HH24:MI:SS TZHTZM')),
  RESULT_LIMIT => 100))
WHERE SCHEMA_NAME = 'PIPELINES' AND NAME IN ('SCORE_BATCH','ENQUEUE','METRICS','CHECK_DRIFT') AND ROOT_TASK_ID IS NOT NULL
ORDER BY SCHEDULED_TIME DESC"""
        ).collect()
        latest = {}
        for r in h:
            latest.setdefault(r["NAME"], r)
        states = {k: v["STATE"] for k, v in latest.items()}
        if verbose:
            print(f"[{time.time() - t0:5.0f}s]", states)
        bad = dag_failures(latest)
        if bad:
            raise RuntimeError(bad)
        if len(states) == 4 and all(s == "SUCCEEDED" for s in states.values()):
            return {k: (v["STATE"], v["SEC"]) for k, v in latest.items()}
        if time.time() - t0 > timeout:
            raise TimeoutError(states)
        time.sleep(10)




CATEGORY_SQL = (
    "CASE WHEN CAT_GROCERY = 1 THEN 'grocery' WHEN CAT_RESTAURANT = 1 THEN 'restaurant' "
    "WHEN CAT_TRAVEL = 1 THEN 'travel' WHEN CAT_ELECTRONICS = 1 THEN 'electronics' "
    "WHEN CAT_EC_DIGITAL = 1 THEN 'ec_digital' WHEN CAT_FUEL = 1 THEN 'fuel' "
    "WHEN CAT_LUXURY = 1 THEN 'luxury' ELSE 'other' END"
)


def eval_frame(session, period, versions):
    """pandas DataFrame of period scored with the SQL model function for the given versions (version names or aliases)."""
    import pandas as pd

    cols = ", ".join(train.FEATURES)
    frames = []
    for v in versions:
        frames.append(
            session.sql(
                f"""WITH f AS (SELECT TX_ID, TRUE_FRAUD, {train.feature_exprs()}
FROM {DB}.FEATURES.TX_FEATURES WHERE PERIOD = '{period}')
SELECT TX_ID, '{v}' AS MODEL_VERSION, TRUE_FRAUD, {CATEGORY_SQL} AS CATEGORY,
  MODEL({DB}.MODELS.{NAME}, {v})!PREDICT_PROBA({cols}):"output_feature_1"::FLOAT AS SCORE
FROM f"""
            ).to_pandas()
        )
    return pd.concat(frames, ignore_index=True)


COMPARISON_TABLE = f"{DB}.MONITORING.PROMOTION_COMPARISON"


def save_comparison(session, results):
    """Save promotion comparison results (re-creates the PROMOTION_COMPARISON table).

    results: {Challenger name: (promotable, checks, metrics)}
    """
    import pandas as pd

    rows = pd.DataFrame(ml.comparison_to_rows(results))
    rows["EVALUATED_AT"] = time.strftime("%Y-%m-%d %H:%M:%S")
    session.create_dataframe(rows).write.mode("overwrite").save_as_table(COMPARISON_TABLE)


def load_comparison(session):
    """Read the comparison results saved by save_comparison."""
    rows = session.table(COMPARISON_TABLE).to_pandas().to_dict("records")
    if not rows:
        raise RuntimeError(
            i18n.t(
                f"{COMPARISON_TABLE} が空です。先に save_comparison を実行してください",
                f"{COMPARISON_TABLE} is empty. Run save_comparison first",
            )
        )
    return ml.rows_to_comparison(rows)


RETRAIN_PERIODS = ("TRAIN", "PROD_1")  # the periods jobs/retrain.py trains on (labels of other periods are never used)


def n_new_labels(session):
    """Number of reviewed labels (of the periods the retraining job trains on) not used in training PRODUCTION.

    Labels of other periods (e.g. PROD_2_DRIFT, the evaluation period of the promotion gate) are not counted:
    the retraining job would never use them, so counting them would keep the trigger firing forever.
    """
    periods = ", ".join(f"'{p}'" for p in RETRAIN_PERIODS)
    total = session.sql(
        f"SELECT COUNT(*) FROM {DB}.REVIEW.LABELS l JOIN {DB}.FEATURES.TX_FEATURES f USING (TX_ID) "
        f"WHERE f.PERIOD IN ({periods})"
    ).collect()[0][0]
    prod = registry.alias_version(session, NAME, "PRODUCTION")
    mv = registry.get_registry(session).get_model(NAME).version(prod)
    used = int(mv.show_metrics().get("n_reviewed_labels", 0))
    return int(total) - used


def latest_drift(session):
    r = session.sql(
        f"SELECT PERIOD, MODEL_VERSION, PSI, RECALL, BASELINE_RECALL, RETRAIN_REQUESTED FROM {DB}.MONITORING.DRIFT_FLAG ORDER BY CHECKED_AT DESC LIMIT 1"
    ).collect()
    return r[0].as_dict() if r else None


def submit_retrain(session, version="AUTO", alias="CHALLENGER"):
    """Submit the retraining Job (jobs/retrain.py) that ingests HITL labels.

    With version="AUTO", registers under a new version name (V3, V4, ...). A version holding PRODUCTION is not replaced.
    """
    import shutil

    from common import hitl_retrain, jobs

    d = hitl_retrain.stage_dir()
    try:
        return jobs.submit(
            d,
            entrypoint="retrain.py",
            args=["--name", NAME, "--version", version, "--alias", alias],
            session=session,
            **jobs.pip_kwargs(session),
        )
    finally:
        shutil.rmtree(d, ignore_errors=True)  # the files have been uploaded to the stage by the time submit returns


def compare(
    session, champion, challenger, period="PROD_2_DRIFT", threshold=0.5, df=None
):
    """Compare Champion and Challenger on the evaluation period. Returns (promotable, checks, metrics).

    If df is the result of eval_frame, no re-scoring is done.
    """
    if df is None:
        df = eval_frame(session, period, [champion, challenger])
    out, seg = {}, {}
    for v in (champion, challenger):
        d = df[df.MODEL_VERSION == v].copy()
        d["TRUE_FRAUD"] = d.TRUE_FRAUD.astype(bool)
        out[v] = ml.summarize(d, "TRUE_FRAUD", "SCORE", threshold)
        seg[v] = ml.segment_recall(d, "TRUE_FRAUD", "SCORE", "CATEGORY", threshold)
    ok, checks = ml.decide_promotion(
        out[champion], out[challenger], seg[champion], seg[challenger]
    )
    return ok, checks, out


def promote_if_ok(
    session,
    challenger,
    champion,
    period="PROD_2_DRIFT",
    reason_prefix="",
    sync_monitor=True,
):
    ok, checks, metrics = compare(session, champion, challenger, period)
    summary = "; ".join(
        f"{'OK' if c['pass'] else 'NG'}:{c['criterion']}" for c in checks
    )
    if ok:
        registry.promote(
            session,
            NAME,
            challenger,
            i18n.t(
                f"{reason_prefix}基準を満たした（{period}）: {summary}",
                f"{reason_prefix}Criteria met ({period}): {summary}",
            ),
        )
        if sync_monitor:
            sync_monitor_to_production(session)
    return ok, checks, metrics


def _reset_aliases(session, caller):
    """PRODUCTION=V1 / CHALLENGER=V2. Any move is recorded in PROMOTION_LOG (action RESET), like promote / rollback."""
    reason = i18n.t(
        f"ハンズオンの開始/終了状態に戻す（{caller}）", f"Reset to the hands-on start / end state ({caller})"
    )
    registry.set_alias_logged(session, NAME, "V1", "PRODUCTION", reason)
    registry.set_alias_logged(session, NAME, "V2", "CHALLENGER", reason)


def reset_demo_state(session, full=False):
    """Reset to the starting state of module 06: PRODUCTION=V1, CHALLENGER=V2. All Tasks are SUSPENDED (Model Monitor is untouched).

    full=False: delete only the results of the period run in the notebook (PROD_2_DRIFT). TEST / PROD_1 results are kept.
    full=True : delete all inference logs, metrics, drift, and band thresholds (then re-run TEST / PROD_1 with baseline_periods()).
    Reviewed queue rows are not deleted (only OPEN rows inserted by the Task graph).
    """
    deploy_dag(session)  # a fresh environment has no DRIFT_FLAG etc., so create them first (idempotent; Tasks stay SUSPENDED)
    suspend_dag(session)
    _reset_aliases(session, "reset_demo_state")
    cond = "" if full else " WHERE PERIOD = 'PROD_2_DRIFT'"
    for t in ("RESULTS.INFERENCE_LOG", "MONITORING.METRIC_HISTORY", "MONITORING.DRIFT_FLAG"):
        where = cond
        if t == "MONITORING.METRIC_HISTORY":  # module 07 also writes here (MODEL_VERSION 'JUDGE_INQUIRY_PROD...@...'): keep its rows
            where += (" AND " if where else " WHERE ") + "MODEL_VERSION NOT LIKE 'JUDGE_INQUIRY%'"
        session.sql(f"DELETE FROM {DB}.{t}{where}").collect()
    if full:
        session.sql(f"DELETE FROM {DB}.MONITORING.BAND_CONFIG").collect()
    session.sql(
        f"DELETE FROM {DB}.REVIEW.QUEUE WHERE STATUS = 'OPEN' AND REASON LIKE 'FRAUD_DAG:%'"
        + ("" if full else " AND REASON LIKE 'FRAUD_DAG:PROD_2_DRIFT%'")
    ).collect()
    return {
        v: registry.alias_version(session, NAME, v)
        for v in ("PRODUCTION", "CHALLENGER")
    }


def baseline_periods(session, periods=("TEST", "PROD_1")):
    """Create TEST / PROD_1 inference logs and metrics via the DAG if they are missing."""
    ver = registry.alias_version(session, NAME, "PRODUCTION")
    for p in periods:
        n = session.sql(
            f"SELECT COUNT(*) FROM {DB}.MONITORING.METRIC_HISTORY WHERE PERIOD = '{p}' AND MODEL_VERSION = '{ver}'"
        ).collect()[0][0]
        if n == 0:
            run_dag(session, p, verbose=False)


def rollback_to(session, version, reason, demote=None, sync_monitor=True):
    """Put PRODUCTION back on version and re-attach the displaced version as demote (e.g. V2) to CHALLENGER."""
    prev = registry.rollback(session, NAME, version, reason)
    if demote:
        registry.set_alias(session, NAME, demote, "CHALLENGER")
    if sync_monitor:
        sync_monitor_to_production(session)
    return prev


def monitor_perf(session, metric):
    """Model Monitor performance metric (daily). metric: RECALL / PRECISION / F1_SCORE / ROC_AUC, etc."""
    return session.sql(
        f"SELECT EVENT_TIMESTAMP AS DAY, METRIC_VALUE, COUNT_USED FROM TABLE({DB}.MONITORING.MODEL_MONITOR_PERFORMANCE_METRIC('{DB}.MONITORING.FRAUD_MONITOR', '{metric}', '1 DAY')) ORDER BY 1"
    ).to_pandas()


def monitor_drift(session, column, metric="JENSEN_SHANNON"):
    """Model Monitor drift metric (daily, relative to the baseline)."""
    return session.sql(
        f"SELECT EVENT_TIMESTAMP AS DAY, METRIC_VALUE FROM TABLE({DB}.MONITORING.MODEL_MONITOR_DRIFT_METRIC('{DB}.MONITORING.FRAUD_MONITOR', '{metric}', '{column}', '1 DAY')) ORDER BY 1"
    ).to_pandas()


DRIFT_COLUMNS = {  # the 7 monitored columns: expression on RESULTS.INFERENCE_LOG (BASELINE_TEST already holds numbers)
    "SCORE": "SCORE",
    "AMOUNT_RATIO": "AMOUNT_RATIO",
    "HOUR": "HOUR::FLOAT",
    "CNT_1H": "CNT_1H::FLOAT",
    "CNT_24H": "CNT_24H::FLOAT",
    "IS_NIGHT": "IFF(IS_NIGHT, 1, 0)",
    "CHANNEL_EC": "IFF(CHANNEL_EC, 1, 0)",
}


def monitor_drift_table(session, columns, period="PROD_2_DRIFT", min_days=drift.MIN_MONITOR_DAYS):
    """Drift of each column against the baseline: (table with COLUMN / JS_DISTANCE / SOURCE, note or None).

    Source MODEL_MONITOR: the mean of the Model Monitor daily Jensen-Shannon distance. If the Monitor has no daily metrics
    (outside its retention, still backfilling, not created) or fewer than min_days days, the distances are computed directly
    from MONITORING.BASELINE_TEST and RESULTS.INFERENCE_LOG of the period (source BASELINE_VS_LOG, with a PSI column) and
    the note says so. Raises RuntimeError if that data is empty too.
    """
    unknown = [c for c in columns if c not in DRIFT_COLUMNS]
    if unknown:
        raise ValueError(f"unknown columns: {unknown}")
    daily, why = {}, None
    try:
        daily = {c: monitor_drift(session, c) for c in columns}
    except Exception as e:  # noqa: BLE001  the Monitor may not exist or may not be readable
        why = i18n.t(f"読めませんでした（{type(e).__name__}）", f"could not be read ({type(e).__name__})")
    if why is None and not drift.needs_fallback(daily.values(), min_days):
        table = pd.DataFrame(
            {"COLUMN": list(columns), "JS_DISTANCE": [float(daily[c]["METRIC_VALUE"].mean()) for c in columns], "SOURCE": "MODEL_MONITOR"}
        )
        return table, None
    if why is None:
        n_days = min(len(f) for f in daily.values())
        why = (
            i18n.t("空です", "is empty")
            if n_days == 0
            else i18n.t(f"{n_days} 日分しかありません（{min_days} 日未満）", f"has only {n_days} days (fewer than {min_days})")
        )
    ver = registry.alias_version(session, NAME, "PRODUCTION")
    cur_cols = ", ".join(f"{DRIFT_COLUMNS[c]} AS {c}" for c in columns)
    base = session.sql(f"SELECT {', '.join(columns)} FROM {DB}.MONITORING.BASELINE_TEST").to_pandas()
    cur = session.sql(
        f"SELECT {cur_cols} FROM {DB}.RESULTS.INFERENCE_LOG WHERE MODEL_VERSION = '{ver}' AND PERIOD = '{period}'"
    ).to_pandas()
    if base.empty or cur.empty:
        raise RuntimeError(
            i18n.t(
                f"Model Monitor の日次指標が使えず（{why}）、代替の計算もできません。BASELINE_TEST と RESULTS.INFERENCE_LOG（{ver}・{period}）が空です。先に Task グラフ（2-1）を実行してください",
                f"The Model Monitor daily metrics are not usable ({why}) and the fallback has no data: BASELINE_TEST or RESULTS.INFERENCE_LOG ({ver}, {period}) is empty. Run the Task graph (2-1) first",
            )
        )
    table = drift.drift_table(base, cur, columns).assign(SOURCE="BASELINE_VS_LOG")
    note = i18n.t(
        f"注意: Model Monitor の日次指標が{why}。保持期間外、バックフィル中、または Monitor が無い可能性があります。"
        f"代わりに BASELINE_TEST と RESULTS.INFERENCE_LOG（{ver}・{period}）から JS 距離と PSI を直接計算しました。"
        "期間全体とベースラインの比較で、日次の平均ではないため、値の大きさは Model Monitor と一致するとは限りません（列の順位で読んでください）",
        f"Note: the Model Monitor daily metrics {why}. They may be outside the retention period, still backfilling, or the Monitor may not exist. "
        f"The JS distance and the PSI were computed directly from BASELINE_TEST and RESULTS.INFERENCE_LOG ({ver}, {period}) instead. "
        "This compares the whole period with the baseline instead of averaging daily values, so the magnitudes need not match the Model Monitor (read the ranking of the columns)",
    )
    return table, note


def create_monitor_and_alert(session, version=None):
    """A Monitor is per version. If version is omitted, use the PRODUCTION version (an existing one is re-created). RUNNING right after creation."""
    version = version or registry.alias_version(session, NAME, "PRODUCTION")
    if not version.replace("_", "").isalnum():
        raise ValueError(version)
    for f in ("monitor.sql", "alert.sql"):
        for stmt in (ROOT / "monitoring" / f).read_text().split("-- ;;")[1:]:
            if stmt.strip():
                session.sql(stmt.strip().replace("{version}", version)).collect()
    return version


def sync_monitor_to_production(session, suspend=True):
    """Call after promotion / rollback: re-create the Monitor on the PRODUCTION version (the previous Monitor is replaced).

    If the new version's TEST scores (the baseline) are not in INFERENCE_LOG, run TEST through the DAG first.
    """
    ver = registry.alias_version(session, NAME, "PRODUCTION")
    n = session.sql(
        f"SELECT COUNT(*) FROM {DB}.RESULTS.INFERENCE_LOG WHERE PERIOD = 'TEST' AND MODEL_VERSION = '{ver}'"
    ).collect()[0][0]
    if n == 0:
        run_dag(session, "TEST", verbose=False)
    create_monitor_and_alert(session, ver)
    if suspend:
        suspend_monitoring(session)
    return ver


def suspend_monitoring(session):
    session.sql(
        f"ALTER ALERT IF EXISTS {DB}.MONITORING.RECALL_DROP_ALERT SUSPEND"
    ).collect()
    session.sql(
        f"ALTER MODEL MONITOR IF EXISTS {DB}.MONITORING.FRAUD_MONITOR SUSPEND"
    ).collect()


def finalize(session):
    """Set the end state of module 06: PRODUCTION=V1 / CHALLENGER=V2, with Task, Alert, and Monitor SUSPENDED."""
    _reset_aliases(session, "finalize")
    suspend_dag(session)
    suspend_monitoring(session)
    return {
        "aliases": {
            v: registry.alias_version(session, NAME, v)
            for v in ("PRODUCTION", "CHALLENGER")
        },
        "tasks": dag_state(session),
    }


def last_run_times(session):
    """How many seconds each task took in the most recent Task graph run."""
    rows = session.sql(
        f"""SELECT NAME, DATEDIFF('second', QUERY_START_TIME, COMPLETED_TIME) AS SEC
FROM TABLE({DB}.INFORMATION_SCHEMA.TASK_HISTORY(RESULT_LIMIT => 100))
WHERE SCHEMA_NAME = 'PIPELINES' AND STATE = 'SUCCEEDED' AND NAME IN ('SCORE_BATCH','ENQUEUE','METRICS','CHECK_DRIFT')
ORDER BY SCHEDULED_TIME DESC"""
    ).collect()
    out = {}
    for r in rows:
        out.setdefault(r["NAME"], r["SEC"])
    return out
