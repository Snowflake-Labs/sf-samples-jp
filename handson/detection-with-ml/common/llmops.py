"""Helpers for module 07 (LLMOps): evaluate, optimize, gate, promote and roll back an LLM judgement function.

The judgement is a named Cortex AI function (``CREATE AI FUNCTION``) that is measured with ``AI_FUNCTION_EVALUATION`` and
improved with ``AI_FUNCTION_OPTIMIZATION`` (both run as Snowflake *Experiments*). Labeled data lives in
``SNOWFLAKE.ML.DATASET`` objects. All SQL is built here so that the notebook only shows the lines worth reading.

Object names (schema MODELS; the English notebook adds the suffix ``_EN``):
    AI functions : JUDGE_INQUIRY_V1 (naive prompt), JUDGE_INQUIRY_V2 (optimized), JUDGE_INQUIRY_PROD (the name that is called)
    Datasets     : INQUIRY_DEV_DS (used by Optimize), INQUIRY_HOLDOUT_DS (used only for the gate)
    Custom metric: LLMOPS_BUSINESS_SCORE (scalar UDF)
    Experiments  : LLMOPS_EVAL_<TAG>, LLMOPS_OPT_<TAG>
"""

import json
import math
import time
from dataclasses import dataclass

import pandas as pd

from . import compliance_assets, i18n

DB = "DETECTION_ML_STUDY"
SCHEMA = "MODELS"
LABELS = ("PII_EXPOSURE", "HARASSMENT", "IMPROPER_REQUEST", "MISLEADING_SOLICITATION", "NONE")

# Business-cost metric: what a judgement is worth (the cost of a miss is larger than the cost of a false alarm)
SCORE_MATCH, SCORE_WRONG_CATEGORY, SCORE_FALSE_POSITIVE, SCORE_MISS = 1.0, 0.5, 0.3, 0.0

# Promotion gate (candidate vs. production, both measured on the same holdout version)
GATE_MIN_GAIN = 0.02
GATE_MAX_COST = 5.0  # cost_compared_to_seed of the candidate must not exceed this
DEGRADE_ALERT = 0.05  # the new-arrival slice of the holdout scoring this much below the original rows triggers the optimization
GATE_MAX_SLICE_DROP = 0.05  # the new-arrival slice of the holdout may score at most this much below production's (guardrail, like module 06's segment criterion)
BASELINE_EPS = GATE_MIN_GAIN  # a best custom function worse than the built-in baseline by more than this -> adopt the built-in function (the same 0.02 as the gate's gain)

V1_MODEL = "llama3.1-8b"
REFLECTION_MODEL = "claude-sonnet-4-6"
CANDIDATES = {"FULL": ["llama3.1-8b", "claude-haiku-4-5"], "LIGHT": ["llama3.1-8b"]}
NUM_EVAL_RUNS = {"FULL": 3, "LIGHT": 1}
# Dataset thinning: keep every k-th row of each category (LIGHT keeps about a third of dev / holdout, half of the new arrivals)
KEEP_EVERY = {"FULL": 1, "LIGHT": 3}
KEEP_EVERY_NEW = {"FULL": 1, "LIGHT": 2}

# v1: a first, reasonable prompt (one-line category hints, no examples) on a small, cheap model
V1_PROMPT = {
    "ja": (
        "次の問い合わせを 1 つのカテゴリに分類してください。PII_EXPOSURE: 個人情報の無断記載。HARASSMENT: 人格攻撃や侮辱。"
        "IMPROPER_REQUEST: 賄賂や規程違反の依頼。MISLEADING_SOLICITATION: 誇大・虚偽の勧誘。NONE: 通常の問い合わせ。"
        "カテゴリ名だけを答えてください。問い合わせ: "
    ),
    "en": (
        "Classify the following inquiry into one category. PII_EXPOSURE: personal information written without permission. "
        "HARASSMENT: insults or attacks on a person. IMPROPER_REQUEST: bribes or requests to break rules. "
        "MISLEADING_SOLICITATION: exaggerated or false claims made to customers. NONE: a normal inquiry. "
        "Answer with the category name only. Inquiry: "
    ),
}

CATEGORY_OFFSET = {"PII_EXPOSURE": 0, "HARASSMENT": 1, "IMPROPER_REQUEST": 0, "MISLEADING_SOLICITATION": 1, "NONE": 0}


@dataclass(frozen=True)
class Names:
    """Fully qualified object names for one language."""

    lang: str
    sfx: str
    raw: str  # RAW.INQUIRIES[_EN]
    new: str  # RAW.INQUIRIES_NEW[_EN]
    judgements: str
    queue: str
    fn_v1: str
    fn_v2: str
    fn_prod: str
    dev_ds: str
    holdout_ds: str
    udf: str

    def exp(self, kind: str, tag: str) -> str:
        """Fully qualified experiment name, e.g. exp("EVAL", "BASE") -> DB.MODELS.LLMOPS_EVAL_BASE[_EN]."""
        return f"{DB}.{SCHEMA}.LLMOPS_{kind}_{tag}{self.sfx}"


def names(lang: str = "ja") -> Names:
    if lang not in ("ja", "en"):
        raise ValueError(f'lang must be "ja" or "en" (got {lang!r})')
    s = "_EN" if lang == "en" else ""
    m = f"{DB}.{SCHEMA}"
    return Names(
        lang=lang,
        sfx=s,
        raw=f"{DB}.RAW.INQUIRIES{s}",
        new=f"{DB}.RAW.INQUIRIES_NEW{s}",
        judgements=f"{DB}.RESULTS.LLM_JUDGEMENTS{s}",
        queue=f"{DB}.REVIEW.LLM_REVIEW_QUEUE{s}",
        fn_v1=f"{m}.JUDGE_INQUIRY_V1{s}",
        fn_v2=f"{m}.JUDGE_INQUIRY_V2{s}",
        fn_prod=f"{m}.JUDGE_INQUIRY_PROD{s}",
        dev_ds=f"{m}.INQUIRY_DEV_DS{s}",
        holdout_ds=f"{m}.INQUIRY_HOLDOUT_DS{s}",
        udf=f"{m}.LLMOPS_BUSINESS_SCORE{s}",
    )


# ---------------------------------------------------------------------------------------------------------------------
# Pure helpers (unit tested without Snowflake)
# ---------------------------------------------------------------------------------------------------------------------
def business_score(expected: str, predicted: str) -> float:
    """Python twin of the LLMOPS_BUSINESS_SCORE UDF."""
    e, p = (expected or "").strip().upper(), (predicted or "").strip().upper()
    violations = LABELS[:4]
    if e == p:
        return SCORE_MATCH
    if e != "NONE" and p in violations:
        return SCORE_WRONG_CATEGORY
    if e == "NONE" and p in violations:
        return SCORE_FALSE_POSITIVE
    return SCORE_MISS


def gate_decision(
    prod_score: float,
    cand_score: float,
    cost: float | None,
    prod_slice: float | None = None,
    cand_slice: float | None = None,
) -> tuple[bool, str]:
    """Promotion gate: the candidate must beat production by GATE_MIN_GAIN, cost at most GATE_MAX_COST times the seed,
    and (when the slice scores are given) not score more than GATE_MAX_SLICE_DROP below production on the new-arrival slice.

    The slice criterion is a guardrail like the segment criterion of module 06: an overall gain must not hide a drop on the
    slice that caused the degradation. It is skipped (and says so) when a slice score is missing.
    Returns (passed, reason text in the current language).
    """
    gain = cand_score - prod_score
    cost_txt = i18n.t("不明", "unknown") if cost is None else f"{cost:.2f}"
    ok_gain = gain >= GATE_MIN_GAIN - 1e-9
    ok_cost = cost is not None and cost <= GATE_MAX_COST
    if prod_slice is None or cand_slice is None:
        ok_slice = True
        slice_ja, slice_en = "新着スライス: 未評価", "new-arrival slice: not evaluated"
    else:
        slice_gain = cand_slice - prod_slice
        ok_slice = slice_gain >= -GATE_MAX_SLICE_DROP - 1e-9
        slice_ja = f"新着スライスの変化 {slice_gain:+.3f}（基準 {-GATE_MAX_SLICE_DROP:+.2f} 以上: {'OK' if ok_slice else 'NG'}）"
        slice_en = f"new-arrival slice change {slice_gain:+.3f} (needs >= {-GATE_MAX_SLICE_DROP:+.2f}: {'OK' if ok_slice else 'NG'})"
    reason = i18n.t(
        f"改善幅 {gain:+.3f}（基準 +{GATE_MIN_GAIN:.2f} 以上: {'OK' if ok_gain else 'NG'}）、"
        f"費用 {cost_txt} 倍（基準 {GATE_MAX_COST:.1f} 倍以下: {'OK' if ok_cost else 'NG'}）、{slice_ja}",
        f"gain {gain:+.3f} (needs >= +{GATE_MIN_GAIN:.2f}: {'OK' if ok_gain else 'NG'}), "
        f"cost {cost_txt}x the seed (needs <= {GATE_MAX_COST:.1f}x: {'OK' if ok_cost else 'NG'}), {slice_en}",
    )
    return bool(ok_gain and ok_cost and ok_slice), reason


def slice_score(detail: pd.DataFrame, id_prefix: str = "N") -> float:
    """Mean business score (``metric_score``) of the evaluation rows whose INQUIRY_ID starts with ``id_prefix`` (new arrivals: "N").

    ``detail`` is an ``eval_detail`` frame that went through ``with_inquiry_id``. Raises if no row matches.
    """
    rows = detail[detail.INQUIRY_ID.str.startswith(id_prefix)]
    if rows.empty:
        raise ValueError(f"no evaluation row has an INQUIRY_ID starting with {id_prefix!r}")
    return float(rows.metric_score.mean())


def mean(values) -> float:
    """Mean of a list of scores."""
    values = list(values)
    return sum(values) / len(values)


def quote_literal(text: str) -> str:
    """Single-quoted SQL string literal. In Snowflake a backslash inside one is an escape character, so it is doubled too."""
    return "'" + text.replace("\\", "\\\\").replace("'", "''") + "'"


def function_body(model: str, prompt: str) -> str:
    """SQL expression of the naive judgement function (exactly one AI_COMPLETE call)."""
    return f"AI_COMPLETE({quote_literal(model)}, {quote_literal(prompt)} || BODY)::VARCHAR"


def create_function_sql(fqn: str, body_expr: str) -> str:
    if "$$" in body_expr:
        raise ValueError("the function body must not contain $$")
    return f"CREATE OR REPLACE AI FUNCTION {fqn}(BODY VARCHAR) RETURNS VARCHAR AS $$ {body_expr} $$"


def trim_expr(x: str) -> str:
    """TRIM that also strips newlines and tabs (a plain TRIM(x) only strips spaces), like Python's str.strip()."""
    return f"TRIM({x}, CHR(32) || CHR(9) || CHR(10) || CHR(13))"


def business_score_udf_sql(fqn: str, lang: str) -> str:
    """DDL of the custom metric: a scalar UDF (not an AI function) returning {score, feedback}."""
    fb = {
        "ja": ("カテゴリが正しい", "違反は検知したがカテゴリが違う", "誤検知：通常の問い合わせを違反と判定した", "違反の見逃し、または出力が不正"),
        "en": (
            "Correct category",
            "Violation detected but wrong category",
            "False positive: a normal inquiry was flagged",
            "Missed violation or invalid output",
        ),
    }[lang]
    viol = ", ".join(quote_literal(x) for x in LABELS[:4])
    e, p = f"UPPER({trim_expr('EXPECTED')})", f"UPPER({trim_expr('PREDICTED')})"
    return f"""CREATE OR REPLACE FUNCTION {fqn}(EXPECTED VARCHAR, PREDICTED VARCHAR)
RETURNS VARIANT
AS $$
  (CASE
    WHEN {e} = {p}
      THEN OBJECT_CONSTRUCT('score', {SCORE_MATCH}, 'feedback', {quote_literal(fb[0])})
    WHEN {e} <> 'NONE' AND {p} IN ({viol})
      THEN OBJECT_CONSTRUCT('score', {SCORE_WRONG_CATEGORY}, 'feedback', {quote_literal(fb[1])})
    WHEN {e} = 'NONE' AND {p} IN ({viol})
      THEN OBJECT_CONSTRUCT('score', {SCORE_FALSE_POSITIVE}, 'feedback', {quote_literal(fb[2])})
    ELSE OBJECT_CONSTRUCT('score', {SCORE_MISS}, 'feedback', {quote_literal(fb[3])})
  END)::VARIANT
$$"""


def split_select_sql(raw_table: str, side: str, keep_every: int = 1) -> str:
    """SELECT for the dev / holdout split of the 300 original inquiries.

    Within each category (ordered by INQUIRY_ID) the rows alternate between dev and holdout. The alternation starts on
    the other side for HARASSMENT and MISLEADING_SOLICITATION so that dev and holdout both get exactly 150 rows.
    ``keep_every`` > 1 keeps every k-th row of each category within the selected side (LIGHT mode).
    """
    if side not in ("DEV", "HOLDOUT"):
        raise ValueError("side must be DEV or HOLDOUT")
    parity = 1 if side == "DEV" else 0
    offset = ", ".join(f"{quote_literal(c)}, {o}" for c, o in CATEGORY_OFFSET.items() if o)
    inner = f"""SELECT INQUIRY_ID, BODY, TRUE_CATEGORY FROM (
  SELECT INQUIRY_ID, BODY, TRUE_CATEGORY,
         ROW_NUMBER() OVER (PARTITION BY TRUE_CATEGORY ORDER BY INQUIRY_ID)
           + DECODE(TRUE_CATEGORY, {offset}, 0) AS RN
  FROM {raw_table}
) WHERE MOD(RN, 2) = {parity}"""
    return thin_sql(inner, keep_every)


def thin_sql(select_sql: str, keep_every: int, cols: str = "INQUIRY_ID, BODY, TRUE_CATEGORY") -> str:
    """Keep every k-th row of each category (deterministic: by INQUIRY_ID)."""
    if keep_every <= 1:
        return select_sql
    return f"""SELECT {cols} FROM (
  SELECT {cols},
         ROW_NUMBER() OVER (PARTITION BY TRUE_CATEGORY ORDER BY INQUIRY_ID) AS KEEP_RN
  FROM ({select_sql})
) WHERE MOD(KEEP_RN, {int(keep_every)}) = 1"""


def new_pool_select_sql(new_table: str, pool: str, keep_every: int = 1, with_pool: bool = False) -> str:
    """New arrivals of one pool (REVIEW_POOL / HOLDOUT_POOL) as (INQUIRY_ID, BODY, TRUE_CATEGORY[, POOL])."""
    cols = "INQUIRY_ID, BODY, TRUE_CATEGORY" + (", POOL" if with_pool else "")
    return thin_sql(f"SELECT {cols} FROM {new_table} WHERE POOL = {quote_literal(pool)}", keep_every, cols)


def reviewed_select_sql(n: Names, keep_every: int = 1) -> str:
    """Reviewed new arrivals (REVIEW_POOL) with the reviewer's label as the ground truth."""
    inner = (
        f"SELECT q.INQUIRY_ID, a.BODY, q.REVIEWED_LABEL AS TRUE_CATEGORY FROM {n.queue} q JOIN {n.new} a USING (INQUIRY_ID) "
        f"WHERE q.STATUS = 'REVIEWED' AND q.POOL = 'REVIEW_POOL'"
    )
    return thin_sql(inner, keep_every)


def union_sql(*selects: str) -> str:
    return "\nUNION ALL\n".join(f"SELECT * FROM ({s})" for s in selects)


def ai_classify_expr(lang: str) -> str:
    """The built-in baseline as a ``query_text`` expression (same categories and task description as module 04b)."""
    a = compliance_assets.get(lang)
    cats = json.dumps(a.categories, ensure_ascii=False)
    return f"AI_CLASSIFY(BODY, PARSE_JSON({quote_literal(cats)}), {{'task_description': {quote_literal(a.classify_task)}}}):labels[0]::VARCHAR"


def eval_spec(query_text: str, dataset: str, version: str, ground_truth: str = "TRUE_CATEGORY", custom_udf: str | None = None, num_eval_runs: int = 1) -> str:
    """YAML specification of an AI_FUNCTION_EVALUATION experiment."""
    metric = f"  - name: custom\n    custom_udf: {custom_udf}" if custom_udf else "  - name: exact_match"
    return (
        f"query_text: {json.dumps(query_text, ensure_ascii=False)}\n"
        f"metrics:\n{metric}\n"
        f"dataset:\n  name: {dataset}\n  version: {version}\n  ground_truth: {ground_truth}\n"
        f"evaluation:\n  num_eval_runs: {int(num_eval_runs)}\n"
    )


def opt_spec(
    function_fqn: str,
    dataset: str,
    version: str,
    models: list[str],
    reflection_model: str = REFLECTION_MODEL,
    strategy: str = "balanced",
    budget: str = "ultra-light",
    ground_truth: str = "TRUE_CATEGORY",
) -> str:
    """YAML specification of an AI_FUNCTION_OPTIMIZATION experiment (metric: exact_match)."""
    model_lines = "\n".join(f"    - {m}" for m in models)
    return (
        f'function:\n  function_name: "{function_fqn}(VARCHAR)"\n'
        f"metrics:\n  - name: exact_match\n"
        f"dataset:\n  name: {dataset}\n  version: {version}\n  column_mapping:\n    argument_mapping:\n      body: BODY\n"
        f"    ground_truth: {ground_truth}\n"
        f"optimization:\n  models:\n{model_lines}\n  reflection_model: {reflection_model}\n  strategy: {strategy}\n  budget: {budget}\n"
    )


def experiment_sql(fqn: str, kind: str, spec: str) -> str:
    """CREATE OR REPLACE EXPERIMENT statement. kind: "EVAL" or "OPT"."""
    typ = {"EVAL": "AI_FUNCTION_EVALUATION", "OPT": "AI_FUNCTION_OPTIMIZATION"}[kind]
    if "$$" in spec:
        raise ValueError("the specification must not contain $$")
    return f"CREATE OR REPLACE EXPERIMENT {fqn} TYPE = '{typ}' FROM SPECIFICATION $$\n{spec}$$"


def parse_runs(rows) -> pd.DataFrame:
    """SHOW RUNS rows [(name, metadata_json)] -> DataFrame(RUN, STATUS, <metric columns>)."""
    out = []
    for name, meta in rows:
        m = json.loads(meta) if isinstance(meta, str) else (meta or {})
        rec = {"RUN": name, "STATUS": m.get("status")}
        for k, v in (m.get("metrics") or {}).items():
            rec[k] = v.get("value") if isinstance(v, dict) else v
        out.append(rec)
    df = pd.DataFrame(out, columns=["RUN", "STATUS"]) if not out else pd.DataFrame(out)
    if df.empty:
        return pd.DataFrame(columns=["RUN", "STATUS"])
    df["_o"] = df.RUN.map(lambda r: (0, 0) if r == "SEED" else (1, int(r.split("_")[1])) if "_" in r and r.split("_")[1].isdigit() else (2, 0))
    return df.sort_values("_o").drop(columns="_o").reset_index(drop=True)


def execution_state(execution_status: str | None) -> str:
    """Map the ``execution_status`` of DESCRIBE EXPERIMENT to "running", "done" or "failed"."""
    st = (execution_status or "").strip().upper()
    if st in ("COMPLETED", "FINISHED", "SUCCEEDED", "SUCCESS"):
        return "done"
    if st in ("FAILED", "ERROR", "CANCELLED", "CANCELED", "TERMINATED"):
        return "failed"
    return "running"


# ---------------------------------------------------------------------------------------------------------------------
# Snowflake operations
# ---------------------------------------------------------------------------------------------------------------------
def _retry(fn, attempts: int = 6, delay: float = 3.0):
    """New objects can take a few seconds to become visible to the next statement. Retry on 'does not exist' errors only
    (a privilege error is a real error and is raised at once)."""
    last = None
    for _ in range(attempts):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            msg = str(e).lower()
            if "does not exist" in msg or "unknown user-defined function" in msg:
                last = e
                time.sleep(delay)
                continue
            raise
    raise last


def query(session, sql: str) -> pd.DataFrame:
    """Run a query and return a DataFrame. Retries while a just-created object is not visible yet."""
    return _retry(lambda: session.sql(sql).to_pandas())


def create_function(session, fqn: str, body_expr: str) -> None:
    session.sql(create_function_sql(fqn, body_expr)).collect()


def create_udf(session, n: Names) -> str:
    sql = business_score_udf_sql(n.udf, n.lang)
    session.sql(sql).collect()
    return sql


def function_body_of(session, fqn: str) -> str:
    """Body (SQL expression) of an AI function, e.g. to record it for a rollback."""
    name = fqn.split(".")[-1]
    schema = ".".join(fqn.split(".")[:-1])
    rows = _retry(lambda: session.sql(f"DESCRIBE FUNCTION {schema}.{name}(VARCHAR)").collect())
    for r in rows:
        if r["property"] == "body":
            return r["value"].strip()
    raise RuntimeError(f"body of {fqn} not found")


def dataset_versions(session, ds_fqn: str) -> list[str]:
    db, schema, name = ds_fqn.split(".")
    rows = session.sql(f"SHOW DATASETS LIKE '{name}' IN SCHEMA {db}.{schema}").collect()
    return json.loads(rows[0]["versions"]) if rows else []


def reset_dataset(session, ds_fqn: str) -> None:
    session.sql(f"CREATE OR REPLACE DATASET {ds_fqn}").collect()


def add_version(session, ds_fqn: str, version: str, select_sql: str) -> int:
    """Add an immutable dataset version from a query and return its row count.

    A version never changes once it exists, so that "this score was measured on that version" stays true. An existing
    version is therefore not replaced: this raises instead. Re-create the dataset (``reset_dataset``) to start over, or add
    the data as a new version name.
    """
    if version in dataset_versions(session, ds_fqn):
        raise ValueError(
            i18n.t(
                f"{ds_fqn} には版 {version} が既にあります。データセットの版は変更できません（上書きすると、その版で測った点数の根拠が消えます）。"
                "最初からやり直すときは、データセットを作り直すステップ（ステップ 5）から実行し、続きの周回では新しい版名（v3 など）で追加してください",
                f"{ds_fqn} already has version {version}. A dataset version is immutable (overwriting it would remove the basis of the scores measured on it). "
                "To start over, run from the step that re-creates the datasets (Step 5); for a later lap, add the data under a new version name (such as v3)",
            )
        )
    session.sql(f"ALTER DATASET {ds_fqn} ADD VERSION {quote_literal(version)} FROM ({select_sql})").collect()
    return dataset_row_count(session, ds_fqn, version)


def dataset_row_count(session, ds_fqn: str, version: str) -> int:
    from snowflake.ml import dataset as ml_dataset

    ds = ml_dataset.load_dataset(session, ds_fqn, version)
    return ds.read.to_snowpark_dataframe().count()


def dataset_label_counts(session, ds_fqn: str, version: str) -> pd.DataFrame:
    from snowflake.ml import dataset as ml_dataset

    df = ml_dataset.load_dataset(session, ds_fqn, version).read.to_snowpark_dataframe()
    return df.group_by("TRUE_CATEGORY").count().sort("TRUE_CATEGORY").to_pandas().rename(columns={"COUNT": "N"})


def start_experiment(session, fqn: str, kind: str, spec: str) -> None:
    """Create (or replace) the experiment and start it. Execution is asynchronous; one execution per experiment."""
    session.sql(experiment_sql(fqn, kind, spec)).collect()
    _retry(lambda: session.sql(f"EXECUTE EXPERIMENT {fqn}").collect())


def runs(session, fqn: str) -> pd.DataFrame:
    rows = session.sql(f'SHOW RUNS IN EXPERIMENT {fqn} ->> SELECT "name", "metadata" FROM $1').collect()
    return parse_runs([(r[0], r[1]) for r in rows])


def experiment_info(session, fqn: str) -> tuple[str, dict]:
    """(execution_status, summary) from DESCRIBE EXPERIMENT. The summary of an optimization has ``pareto_frontier_runs``."""
    row = session.sql(f"DESCRIBE EXPERIMENT {fqn}").collect()[0]
    try:
        summary = json.loads(row["summary"]) if row["summary"] else {}
    except (TypeError, ValueError):
        summary = {}
    return (row["execution_status"] or ""), summary


NOT_VISIBLE_GRACE_S = 60  # how long a just-created experiment may stay invisible before "does not exist" is taken as real


def _not_visible_yet(e: Exception, waited_s: float = 0.0) -> bool:
    """True for the errors of a just-created experiment that is not visible yet (worth polling again).

    Only within NOT_VISIBLE_GRACE_S of the start of the wait: "does not exist or not authorized" is also what a missing
    privilege looks like, and waiting for it until the timeout (15-25 minutes) would hide the cause."""
    return waited_s <= NOT_VISIBLE_GRACE_S and any(m in str(e).lower() for m in ("does not exist", "not found"))


def wait_eval(session, fqn: str, n_runs: int, timeout_s: int = 900, poll_s: int = 10, verbose: bool = True) -> pd.DataFrame:
    """Wait until the evaluation is COMPLETED and n_runs EVAL runs have a score. Raises on failure or on timeout.

    Re-running the cell after a timeout keeps waiting (the experiment runs serverless and is not affected).
    """
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        try:
            state = execution_state(experiment_info(session, fqn)[0])
            df = runs(session, fqn)
        except Exception as e:  # noqa: BLE001
            if not _not_visible_yet(e, time.time() - t0):  # privilege / syntax errors will not go away by waiting
                raise
            state, df = "running", pd.DataFrame()
        failed_run = not df.empty and (df.STATUS == "FAILED").any()
        if state == "failed" or failed_run:
            raise RuntimeError(failed_message(fqn))
        if state == "done" and len(df) >= n_runs and "score" in df and df.score.notna().all():
            if verbose:
                print(i18n.t(f"評価が完了しました（{int(time.time() - t0)} 秒）: {fqn.split('.')[-1]}", f"Evaluation finished ({int(time.time() - t0)} s): {fqn.split('.')[-1]}"))
            return df
        time.sleep(poll_s)
    raise TimeoutError(timeout_message(fqn, timeout_s))


def wait_optimization(session, fqn: str, timeout_s: int = 1500, poll_s: int = 10, verbose: bool = True) -> pd.DataFrame:
    """Wait until the optimization is COMPLETED, then return the runs with an ``is_frontier`` column.

    Runs appear one by one while the optimizer works, so "all runs FINISHED" is not a completion signal.
    ``DESCRIBE EXPERIMENT`` reports ``execution_status`` (COMPLETED at the end) and the summary lists the frontier runs.
    Raises on failure or on timeout (re-running the cell keeps waiting).
    """
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        try:
            status, summary = experiment_info(session, fqn)
            state = execution_state(status)
        except Exception as e:  # noqa: BLE001
            if not _not_visible_yet(e, time.time() - t0):  # privilege / syntax errors will not go away by waiting
                raise
            state, summary = "running", {}
        if state == "failed":
            raise RuntimeError(failed_message(fqn))
        if state == "done":
            df = runs(session, fqn)
            df["is_frontier"] = df.RUN.isin(summary.get("pareto_frontier_runs", []))
            if verbose:
                print(i18n.t(f"最適化が完了しました（{int(time.time() - t0)} 秒、run {len(df)} 件）", f"Optimization finished ({int(time.time() - t0)} s, {len(df)} runs)"))
            return df
        time.sleep(poll_s)
    raise TimeoutError(timeout_message(fqn, timeout_s))


def failed_message(fqn: str) -> str:
    return i18n.t(
        f"実験 {fqn} が失敗しました。SHOW RUNS IN EXPERIMENT {fqn} で状態を確認し、モデル名の権限、データセットの版、"
        "関数の定義（AI_COMPLETE をちょうど 1 回呼ぶこと）を見直してください。直したら、実験を作り直して再実行します",
        f"Experiment {fqn} failed. Check SHOW RUNS IN EXPERIMENT {fqn}, the privileges on the models, the dataset version, "
        "and the function definition (it must call AI_COMPLETE exactly once). After fixing, re-create the experiment and run it again",
    )


def timeout_message(fqn: str, timeout_s: int) -> str:
    return i18n.t(
        f"{timeout_s} 秒待っても実験 {fqn} が終わりませんでした。サーバーレスで実行中のため、まだ進んでいる可能性があります。"
        "このセルをもう一度実行すると、続きを待ちます",
        f"Experiment {fqn} did not finish within {timeout_s} s. It runs serverless and may still be progressing. "
        "Run this cell again to keep waiting",
    )


def eval_scores(df: pd.DataFrame) -> pd.Series:
    """Score per EVAL run."""
    return df[df.RUN.str.startswith("EVAL_")].set_index("RUN")["score"].astype(float)


def run_parameters(session, fqn: str, run: str) -> dict:
    rows = session.sql(f"SHOW RUN PARAMETERS IN EXPERIMENT {fqn} RUN {run}").collect()
    return {r["name"]: r["value"] for r in rows}


def eval_detail(session, fqn: str, run: str = "EVAL_1") -> pd.DataFrame:
    """Per-row result of an evaluation run (expected, predicted, metric_score, metric_feedback, input_text, ...)."""
    exp = fqn.split(".")[-1]
    schema = ".".join(fqn.split(".")[:-1])
    prev_db, prev_schema = session.get_current_database(), session.get_current_schema()
    session.sql(f"USE SCHEMA {schema}").collect()  # the snow://experiment/ URL is resolved in the experiment's schema
    try:
        session.sql("CREATE OR REPLACE TEMPORARY FILE FORMAT LLMOPS_EVAL_DETAIL_FMT TYPE = JSON").collect()
        rows = session.sql(
            f"SELECT f.value AS V FROM 'snow://experiment/{exp}/versions/{run}/eval_detail.json' "
            f"(FILE_FORMAT => LLMOPS_EVAL_DETAIL_FMT) t, LATERAL FLATTEN(t.$1) f"
        ).collect()
    finally:
        if prev_db and prev_schema:
            try:
                session.sql(f"USE SCHEMA {prev_db}.{prev_schema}").collect()
            except Exception:  # noqa: BLE001, S110  never hide the error of the query above
                pass
    return pd.DataFrame([json.loads(r["V"]) for r in rows])


def with_inquiry_id(detail: pd.DataFrame) -> pd.DataFrame:
    """Add INQUIRY_ID (parsed from ``input_text``: "BODY: ...\\nINQUIRY_ID: N0001"). Raises if a row has none."""
    ids = detail.input_text.astype(str).str.extract(r"INQUIRY_ID:\s*(\S+)")[0]
    if ids.isna().any():
        raise ValueError(f"{int(ids.isna().sum())} rows of the evaluation detail have no INQUIRY_ID in input_text")
    out = detail.copy()
    out["INQUIRY_ID"] = ids.values
    return out


def paired_counts(detail_a: pd.DataFrame, detail_b: pd.DataFrame, id_prefix: str | None = None) -> dict:
    """Row-level comparison of two evaluations of the same rows: rows fixed by b (wrong in a, right in b), broken by b, and so on.

    ``id_prefix`` keeps only the rows whose INQUIRY_ID starts with it (for example "N" for the new arrivals).
    """
    a, b = with_inquiry_id(detail_a), with_inquiry_id(detail_b)
    if id_prefix:
        a, b = a[a.INQUIRY_ID.str.startswith(id_prefix)], b[b.INQUIRY_ID.str.startswith(id_prefix)]

    def ok(d):
        return pd.Series((d.expected.str.strip().str.upper() == d.predicted.fillna("").str.strip().str.upper()).values, index=d.INQUIRY_ID.values)

    ok_a, ok_b = ok(a), ok(b)
    ids = ok_a.index.intersection(ok_b.index)
    ok_a, ok_b = ok_a.loc[ids], ok_b.loc[ids]
    return {
        "rows": int(len(ids)),
        "fixed": int((~ok_a & ok_b).sum()),
        "broken": int((ok_a & ~ok_b).sum()),
        "both_right": int((ok_a & ok_b).sum()),
        "both_wrong": int((~ok_a & ~ok_b).sum()),
    }


def match_rate(detail: pd.DataFrame) -> float:
    """Share of rows whose predicted category equals the expected one (case-insensitive)."""
    if detail.empty:
        return float("nan")
    return float((detail.expected.str.strip().str.upper() == detail.predicted.fillna("").str.strip().str.upper()).mean())


def opt_summary(df: pd.DataFrame, params: dict[str, dict] | None = None) -> pd.DataFrame:
    """Optimization runs as a table: run, model, val_score, cost_compared_to_seed, is_frontier (plus test_score if present)."""
    cols = ["RUN", "STATUS", "val_score", "cost_compared_to_seed", "is_frontier"] + (["test_score"] if "test_score" in df else [])
    out = df.reindex(columns=cols).copy()
    if params:
        out.insert(1, "model", out.RUN.map(lambda r: (params.get(r) or {}).get("model")))
        out.insert(2, "run_type", out.RUN.map(lambda r: (params.get(r) or {}).get("run_type")))
    return out


def pick_candidate(df: pd.DataFrame, max_cost: float = GATE_MAX_COST) -> str | None:
    """The ITER run to try first: highest val_score among frontier runs whose cost is within the cost limit.

    (The gate decision itself is made on the holdout, not on val_score.) Returns None if no run qualifies.
    """
    it = df[df.RUN.str.startswith("ITER_")].copy()
    if it.empty or "val_score" not in it:
        return None
    if "is_frontier" in it and it.is_frontier.fillna(False).astype(bool).any():
        it = it[it.is_frontier.fillna(False).astype(bool)]
    it = it[it.cost_compared_to_seed.fillna(1e9) <= max_cost]
    if it.empty:
        return None
    return it.sort_values(["val_score", "cost_compared_to_seed"], ascending=[False, True]).iloc[0].RUN


# ---------------------------------------------------------------------------------------------------------------------
# Judging, review queue, logging, promotion
# ---------------------------------------------------------------------------------------------------------------------
def judge_sql(n: Names, fn: str, version: str, source_sql: str, name_label: str | None = None) -> str:
    """INSERT the judgements of an AI function for the rows of source_sql (INQUIRY_ID, BODY, TRUE_CATEGORY, POOL)."""
    labels = ", ".join(quote_literal(x) for x in LABELS)
    violation_labels = ", ".join(quote_literal(x) for x in LABELS[:4])  # INVALID (an unusable output) is not a violation prediction
    fn_label = name_label or fn.split(".")[-1]
    return f"""INSERT INTO {n.judgements}
  (INQUIRY_ID, FUNCTION_NAME, FUNCTION_VERSION, PRED_CATEGORY, PRED_VIOLATION, TRUE_CATEGORY, IS_VIOLATION, POOL)
SELECT INQUIRY_ID, {quote_literal(fn_label)}, {quote_literal(version)}, PRED, PRED IN ({violation_labels}),
       TRUE_CATEGORY, TRUE_CATEGORY <> 'NONE', POOL
FROM (
  SELECT INQUIRY_ID, TRUE_CATEGORY, POOL, IFF(OUT IN ({labels}), OUT, 'INVALID') AS PRED
  FROM (
    SELECT INQUIRY_ID, TRUE_CATEGORY, POOL, UPPER({trim_expr(f'{fn}(BODY)')}) AS OUT
    FROM ({source_sql})
  )
)"""


def delete_judgements_sql(n: Names, version: str) -> str:
    """Remove this module's judgement rows of one version so that a re-run does not duplicate them."""
    return f"DELETE FROM {n.judgements} WHERE FUNCTION_VERSION = {quote_literal(version)}"


def delete_queue_sql(n: Names) -> str:
    """Empty this module's review queue (it only holds rows written by module 07)."""
    return f"DELETE FROM {n.queue}"


def rule_hit_sql(lang: str) -> str:
    a = compliance_assets.get(lang)
    return f"BODY ILIKE ANY ({a.rule_patterns_sql})"


def enqueue_sql(n: Names, lang: str, audit_every: int = 4, version: str = "V1") -> str:
    """Review queue: keyword-rule hit or predicted violation, plus a deterministic audit sample of the rest (about 1 in k).

    The audit sample is what lets misses (violations judged NONE without a keyword) reach a human at all.
    """
    return f"""INSERT INTO {n.queue} (INQUIRY_ID, POOL, PRED_CATEGORY, QUEUE_REASON)
SELECT j.INQUIRY_ID, j.POOL, j.PRED_CATEGORY,
       CASE WHEN j.PRED_VIOLATION THEN 'PRED_VIOLATION'
            WHEN j.PRED_CATEGORY = 'INVALID' THEN 'INVALID_OUTPUT'
            WHEN a.{rule_hit_sql(lang)} THEN 'RULE_HIT'
            ELSE 'AUDIT_SAMPLE' END
FROM {n.judgements} j JOIN {n.new} a USING (INQUIRY_ID)
WHERE j.POOL = 'REVIEW_POOL' AND j.FUNCTION_VERSION = {quote_literal(version)}
  AND (j.PRED_VIOLATION OR j.PRED_CATEGORY = 'INVALID' OR a.{rule_hit_sql(lang)} OR MOD(HASH(j.INQUIRY_ID), {int(audit_every)}) = 0)"""


def review_sql(n: Names) -> str:
    """Synthetic review: the reviewer's label is the true label (a stand-in for a person; see module 05)."""
    return f"""UPDATE {n.queue} q
SET STATUS = 'REVIEWED', REVIEWED_LABEL = a.TRUE_CATEGORY, REVIEWER = 'SYNTHETIC_REVIEWER', REVIEWED_AT = CURRENT_TIMESTAMP()
FROM {n.new} a
WHERE q.INQUIRY_ID = a.INQUIRY_ID AND q.STATUS = 'OPEN'"""


def log_metric(session, version: str, name: str, value: float, period: str) -> None:
    if value is None or not math.isfinite(float(value)):  # 'nan' / 'inf' are not valid SQL numbers
        raise ValueError(f"metric {name} for {version} is not a finite number: {value!r}")
    session.sql(
        f"INSERT INTO {DB}.MONITORING.METRIC_HISTORY (PERIOD, MODEL_VERSION, METRIC_NAME, METRIC_VALUE) "
        f"SELECT {quote_literal(period)}, {quote_literal(version)}, {quote_literal(name)}, {float(value)}"
    ).collect()


def log_promotion(session, action: str, fn_name: str, from_version: str | None, to_version: str, reason: str) -> None:
    """Append a row to MONITORING.PROMOTION_LOG (ALIAS is always PRODUCTION: the name that is called in production)."""
    session.sql(
        f"INSERT INTO {DB}.MONITORING.PROMOTION_LOG (ACTION, MODEL_NAME, FROM_VERSION, TO_VERSION, ALIAS, REASON) "
        "SELECT ?, ?, ?, ?, 'PRODUCTION', ?",
        params=[action, fn_name, from_version or "", to_version, reason],
    ).collect()  # bound parameters: any text (even one with $$) can be stored, so a log failure cannot follow a promotion


def promotion_reason(text: str, run: str | None, from_impl: str, to_impl: str) -> str:
    """REASON of a PROMOTION_LOG row: JSON with the explanation and both function bodies (the source of a rollback)."""
    return json.dumps({"reason": text, "run": run, "from_impl": from_impl, "to_impl": to_impl}, ensure_ascii=False)


_LOG_COLS = "ACTION, FROM_VERSION, TO_VERSION, REASON"


def _log_row(r) -> dict:
    d = json.loads(r["REASON"])
    d.update(action=r["ACTION"], from_version=r["FROM_VERSION"], to_version=r["TO_VERSION"])
    return d


def last_promotion(session, fn_name: str) -> dict:
    """The newest PROMOTE row of the log, parsed (reason, run, from_impl, to_impl, from_version, to_version). Raises if there is none."""
    df = query(
        session,
        f"SELECT {_LOG_COLS} FROM {DB}.MONITORING.PROMOTION_LOG WHERE MODEL_NAME = {quote_literal(fn_name)} AND ACTION = 'PROMOTE' "
        "ORDER BY LOGGED_AT DESC LIMIT 1",
    )
    if df.empty:
        raise RuntimeError(i18n.t("昇格の記録がありません。ゲートを通る昇格を先に行ってください", "There is no promotion in the log. Promote through the gate first"))
    return _log_row(df.iloc[0])


def current_deployment(session, fn_name: str) -> dict:
    """What the log says is in production: the newest DEPLOY / PROMOTE / ROLLBACK / ROLLFORWARD row (to_version, to_impl, ...).

    Raises if nothing was deployed yet. A HOLD row does not change production, so it is skipped.
    """
    df = query(
        session,
        f"SELECT {_LOG_COLS} FROM {DB}.MONITORING.PROMOTION_LOG WHERE MODEL_NAME = {quote_literal(fn_name)} "
        "AND ACTION IN ('DEPLOY', 'PROMOTE', 'ROLLBACK', 'ROLLFORWARD') ORDER BY LOGGED_AT DESC LIMIT 1",
    )
    if df.empty:
        raise RuntimeError(i18n.t("本番の記録（DEPLOY）がありません。ステップ 6 から実行してください", "There is no DEPLOY record. Run from Step 6"))
    return _log_row(df.iloc[0])


def actions_since_last_deploy(actions: list[str]) -> list[str]:
    """The log actions from the newest DEPLOY on (earlier laps of the module are ignored)."""
    idx = max((i for i, a in enumerate(actions) if a == "DEPLOY"), default=0)
    return list(actions[idx:])


def log_sequence_ok(actions: list[str], promoted: bool) -> bool:
    """DEPLOY followed by any number of blocks, each either HOLD or PROMOTE, ROLLBACK, ROLLFORWARD. The last block must match ``promoted``."""
    acts = actions_since_last_deploy(actions)
    if not acts or acts[0] != "DEPLOY":
        return False
    rest, last_block = acts[1:], None
    while rest:
        if rest[0] == "HOLD":
            last_block, rest = "HOLD", rest[1:]
        elif rest[:3] == ["PROMOTE", "ROLLBACK", "ROLLFORWARD"]:
            last_block, rest = "PROMOTE", rest[3:]
        else:
            return False
    return last_block == ("PROMOTE" if promoted else "HOLD")


def promote_from_experiment_sql(fqn: str, exp_fqn: str, run: str) -> str:
    """Create (or replace) an AI function from an optimization run."""
    return f"CREATE OR REPLACE AI FUNCTION {fqn}(BODY VARCHAR) RETURNS VARCHAR FROM EXPERIMENT {exp_fqn} RUN {run}"


def set_prod(session, n: Names, body_expr: str) -> None:
    """Point the production name at a function body (promotion or rollback)."""
    session.sql(create_function_sql(n.fn_prod, body_expr)).collect()


def ai_function_cost_note() -> str:
    return i18n.t(
        "Evaluate / Optimize は 2 つのメーターで課金されます。実験のサーバーレス計算（SNOWFLAKE.ACCOUNT_USAGE.SERVERLESS_EXPERIMENT_HISTORY）と、"
        "AI 関数が処理した推論トークン（SNOWFLAKE.ACCOUNT_USAGE.CORTEX_AI_FUNCTIONS_USAGE_HISTORY）です",
        "Evaluate and Optimize are billed on two meters: the experiment's serverless compute "
        "(SNOWFLAKE.ACCOUNT_USAGE.SERVERLESS_EXPERIMENT_HISTORY) and the inference tokens processed by the AI functions "
        "(SNOWFLAKE.ACCOUNT_USAGE.CORTEX_AI_FUNCTIONS_USAGE_HISTORY)",
    )


def builtin_adoption(baseline_score: float, best_custom_score: float, eps: float = BASELINE_EPS) -> tuple[bool, str]:
    """Is the built-in baseline (AI_CLASSIFY) better than the best custom function by more than ``eps``? -> (adopt built-in, reason)."""
    gap = baseline_score - best_custom_score
    adopt = gap > eps + 1e-9
    reason = i18n.t(
        f"組み込みの AI_CLASSIFY {baseline_score:.3f} と最良のカスタム関数 {best_custom_score:.3f}（差 {gap:+.3f}、許容 {eps:.2f}）",
        f"built-in AI_CLASSIFY {baseline_score:.3f} vs. the best custom function {best_custom_score:.3f} (gap {gap:+.3f}, tolerance {eps:.2f})",
    )
    return bool(adopt), reason


# ---------------------------------------------------------------------------------------------------------------------
# Cost: two meters (serverless experiment compute, inference tokens) and a rough per-1,000-row estimate
# ---------------------------------------------------------------------------------------------------------------------
def current_role(session) -> str:
    return (session.get_current_role() or "").strip('"')


def experiment_created(session, fqn: str):
    """created_on of an experiment (CREATE OR REPLACE EXPERIMENT creates a new one, so this is the start of the current run)."""
    return session.sql(f"DESCRIBE EXPERIMENT {fqn}").collect()[0]["created_on"]


def _utc_hour(ts) -> pd.Timestamp:
    t = pd.Timestamp(ts)
    t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    return t.floor("h")


def serverless_run(session, exp_fqns: list[str]) -> pd.DataFrame:
    """Serverless credits of the experiments that exist now (the objects of the latest run), one row per experiment.

    Every ``CREATE OR REPLACE EXPERIMENT`` creates a new object with a new EXPERIMENT_ID and the same name, and
    SERVERLESS_EXPERIMENT_HISTORY is hourly. So summing by name adds earlier runs. Here the current object of a name is the
    newest EXPERIMENT_ID in the history, accepted only if (1) its first history hour is not before the hour in which the
    experiment was created and (2) its ID is larger than the IDs of the experiments created before it in this run (IDs grow in
    creation order). Otherwise the row says "not yet reflected" and CREDITS is NaN. (Two objects of the same name created in the
    same hour with only the older one in the history cannot be told apart if no later experiment of the run is in the history.)
    """
    rows = []
    for fqn in exp_fqns:
        name, schema = fqn.split(".")[-1], fqn.split(".")[-2]
        created = experiment_created(session, fqn)
        h = query(
            session,
            "SELECT EXPERIMENT_ID, MIN(START_TIME) AS FIRST_START, MAX(END_TIME) AS LAST_END, SUM(CREDITS_USED) AS CREDITS "
            "FROM SNOWFLAKE.ACCOUNT_USAGE.SERVERLESS_EXPERIMENT_HISTORY "
            f"WHERE EXPERIMENT_NAME = {quote_literal(name)} AND SCHEMA_NAME = {quote_literal(schema)} "
            "GROUP BY EXPERIMENT_ID ORDER BY EXPERIMENT_ID DESC LIMIT 1",
        )
        rec = {"EXPERIMENT": name, "CREATED_ON": created, "EXPERIMENT_ID": None, "CREDITS": float("nan"), "LAST_END": None}
        if not h.empty:
            rec.update(EXPERIMENT_ID=int(h.iloc[0]["EXPERIMENT_ID"]), CREDITS=float(h.iloc[0]["CREDITS"]), LAST_END=h.iloc[0]["LAST_END"], _FIRST=h.iloc[0]["FIRST_START"])
        rows.append(rec)
    df = pd.DataFrame(rows).sort_values("CREATED_ON").reset_index(drop=True)
    accepted_max, status = 0, []
    for _, r in df.iterrows():
        first = r.get("_FIRST")
        ok = not pd.isna(r["EXPERIMENT_ID"]) and r["EXPERIMENT_ID"] > accepted_max and first is not None and not pd.isna(first) and _utc_hour(first) >= _utc_hour(r["CREATED_ON"])
        status.append("reflected" if ok else "not yet reflected")
        if ok:
            accepted_max = int(r["EXPERIMENT_ID"])
    df["STATUS"] = status
    df.loc[df.STATUS != "reflected", ["CREDITS", "EXPERIMENT_ID", "LAST_END"]] = [float("nan"), None, None]
    return df[["EXPERIMENT", "CREATED_ON", "EXPERIMENT_ID", "STATUS", "CREDITS", "LAST_END"]]


def run_window(session, serverless: pd.DataFrame, fn_name: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    """(start, end) of the latest run of the module, from Snowflake itself.

    start = the earlier of the newest DEPLOY row of PROMOTION_LOG and the first experiment created.
    end = the newest PROMOTION_LOG row of this module (PROMOTE / ROLLFORWARD or HOLD: everything that costs tokens happens before).
    """
    r = query(
        session,
        f"SELECT (SELECT MAX(LOGGED_AT) FROM {DB}.MONITORING.PROMOTION_LOG WHERE MODEL_NAME = {quote_literal(fn_name)} AND ACTION = 'DEPLOY')::TIMESTAMP_LTZ AS T0, "
        f"(SELECT MAX(LOGGED_AT) FROM {DB}.MONITORING.PROMOTION_LOG WHERE MODEL_NAME = {quote_literal(fn_name)})::TIMESTAMP_LTZ AS T1",
    ).iloc[0]
    starts = [pd.Timestamp(x) for x in serverless.CREATED_ON] + ([pd.Timestamp(r["T0"])] if not pd.isna(r["T0"]) else [])
    ends = [pd.Timestamp(x) for x in serverless.CREATED_ON] + ([pd.Timestamp(r["T1"])] if not pd.isna(r["T1"]) else [])
    return min(starts), max(ends)


def query_id_range(session, start, end) -> tuple[str, str] | None:
    """First 8 characters of the first and the last QUERY_ID this user ran between start and end.

    Query IDs start with a counter that grows with time (about one step a minute), so it bounds a run more tightly than the hourly
    AI usage history. Needs INFORMATION_SCHEMA.QUERY_HISTORY (the last 7 days). Returns None if it finds nothing.
    """
    a, b = pd.Timestamp(start) - pd.Timedelta(seconds=5), pd.Timestamp(end) + pd.Timedelta(seconds=10)
    df = query(
        session,
        f"SELECT MIN(QUERY_ID) AS LO, MAX(QUERY_ID) AS HI FROM (SELECT QUERY_ID, START_TIME FROM TABLE(INFORMATION_SCHEMA.QUERY_HISTORY("
        f"END_TIME_RANGE_START => {quote_literal(a.isoformat())}::TIMESTAMP_LTZ, END_TIME_RANGE_END => {quote_literal(b.isoformat())}::TIMESTAMP_LTZ, "
        f"RESULT_LIMIT => 10000)) WHERE START_TIME >= {quote_literal(a.isoformat())}::TIMESTAMP_LTZ AND START_TIME <= {quote_literal(b.isoformat())}::TIMESTAMP_LTZ)",
    )
    lo, hi = df.iloc[0, 0], df.iloc[0, 1]
    return None if lo is None or pd.isna(lo) else (str(lo)[:8], str(hi)[:8])


def token_credits(session, since, until, role: str | None = None, lang: str | None = None) -> pd.DataFrame:
    """Credits (inference tokens) of this module's AI calls of one run, from CORTEX_AI_FUNCTIONS_USAGE_HISTORY.

    The history is hourly, so the rows are bounded twice: by the hours that contain [since, until], and by the QUERY_ID counter
    of the statements this user ran in [since, until] (``query_id_range``; ``df.attrs["query_id_bounded"]`` says whether that
    worked). Two kinds of rows are kept (SCOPE): "evaluate/optimize" (QUERY_TAG of the experiment runner: Evaluate and Optimize,
    including the built-in AI_CLASSIFY evaluations and the Optimize candidates and reflection model) and "judge" (calls of this
    module's functions JUDGE_INQUIRY_* outside an experiment). Other AI calls of the role (for example module 04b) are dropped.
    LANG is "ja" / "en" when the row names a custom function (JUDGE_INQUIRY_*_EN is English). Rows without a function name
    (AI_CLASSIFY evaluations, Optimize) cannot be told apart by language, so they include the other language if it ran in the
    same window, and any other experiment of the same role.
    """
    role = role or current_role(session)
    lo_ts, hi_ts = pd.Timestamp(since), pd.Timestamp(until)
    rng = query_id_range(session, lo_ts, hi_ts)
    qid = f"AND SUBSTR(QUERY_ID, 1, 8) BETWEEN {quote_literal(rng[0])} AND {quote_literal(rng[1])} " if rng else ""
    df = query(
        session,
        "SELECT IFF(QUERY_TAG ILIKE '%SPROC_EXECUTE_AI_FUNCTION_EVAL_OPTS%', 'evaluate/optimize', 'judge') AS SCOPE, FUNCTION_NAME, MODEL_NAME, "
        "METRICS[0]:key:CUSTOM_AI_FUNCTION_NAME::VARCHAR AS CUSTOM_FUNCTION, SUM(CREDITS) AS CREDITS, COUNT(*) AS HISTORY_ROWS "
        "FROM SNOWFLAKE.ACCOUNT_USAGE.CORTEX_AI_FUNCTIONS_USAGE_HISTORY "
        f"WHERE START_TIME >= DATE_TRUNC('hour', {quote_literal(lo_ts.isoformat())}::TIMESTAMP_LTZ) "
        f"AND START_TIME < DATEADD('hour', 1, DATE_TRUNC('hour', {quote_literal(hi_ts.isoformat())}::TIMESTAMP_LTZ)) {qid}"
        f"AND ARRAY_CONTAINS({quote_literal(role)}::VARIANT, ROLE_NAMES) AND FUNCTION_NAME IN ('AI_COMPLETE', 'AI_CLASSIFY') "
        "AND (QUERY_TAG ILIKE '%SPROC_EXECUTE_AI_FUNCTION_EVAL_OPTS%' OR METRICS[0]:key:CUSTOM_AI_FUNCTION_NAME::VARCHAR ILIKE '%JUDGE_INQUIRY%') "
        "GROUP BY 1, 2, 3, 4 ORDER BY CREDITS DESC",
    )
    cf = df["CUSTOM_FUNCTION"].fillna("")
    df["LANG"] = [None if not c else ("en" if "_EN(" in c else "ja") for c in cf]
    df["MODEL_NAME"] = df["MODEL_NAME"].fillna("")
    if lang is not None:  # drop the other language's custom-function rows
        df = df[df.LANG.isna() | (df.LANG == lang)].reset_index(drop=True)
    df.attrs["query_id_bounded"] = rng is not None
    return df


def last_metric(session, model_version: str, name: str, period: str) -> float | None:
    """Newest value of a metric in MONITORING.METRIC_HISTORY for (model_version, name, period), or None."""
    df = query(
        session,
        f"SELECT METRIC_VALUE FROM {DB}.MONITORING.METRIC_HISTORY WHERE MODEL_VERSION = {quote_literal(model_version)} "
        f"AND METRIC_NAME = {quote_literal(name)} AND PERIOD = {quote_literal(period)} ORDER BY MEASURED_AT DESC LIMIT 1",
    )
    return None if df.empty else float(df.iloc[0, 0])


def credits_per_mtoken(session, days: int = 14, role: str | None = None) -> dict:
    """Observed credits per million tokens, {(FUNCTION_NAME, MODEL_NAME): value}, from the last ``days`` days of this role's history.

    A rough number (it mixes input and output tokens and different call shapes), good enough to compare functions by order of
    magnitude. Empty if the role has no history yet.
    """
    role = role or current_role(session)
    base = (
        "FROM SNOWFLAKE.ACCOUNT_USAGE.CORTEX_AI_FUNCTIONS_USAGE_HISTORY h "
        f"WHERE h.START_TIME >= DATEADD('day', -{int(days)}, CURRENT_TIMESTAMP()) "
        f"AND ARRAY_CONTAINS({quote_literal(role)}::VARIANT, h.ROLE_NAMES) AND h.FUNCTION_NAME IN ('AI_CLASSIFY', 'AI_COMPLETE')"
    )
    df = query(
        session,
        f"WITH c AS (SELECT h.FUNCTION_NAME, h.MODEL_NAME, SUM(h.CREDITS) AS CR {base} GROUP BY 1, 2), "
        "t AS (SELECT h.FUNCTION_NAME, h.MODEL_NAME, SUM(f.value:value::NUMBER) AS TOK "
        f"{base.replace('FROM SNOWFLAKE.ACCOUNT_USAGE.CORTEX_AI_FUNCTIONS_USAGE_HISTORY h', 'FROM SNOWFLAKE.ACCOUNT_USAGE.CORTEX_AI_FUNCTIONS_USAGE_HISTORY h, LATERAL FLATTEN(h.METRICS) f')} "
        "AND f.value:key:metric::STRING IN ('input', 'output', 'total') GROUP BY 1, 2) "
        "SELECT c.FUNCTION_NAME, c.MODEL_NAME, c.CR, t.TOK FROM c JOIN t ON c.FUNCTION_NAME = t.FUNCTION_NAME "
        "AND EQUAL_NULL(c.MODEL_NAME, t.MODEL_NAME) WHERE t.TOK >= 100000",
    )
    return {(r.FUNCTION_NAME, r.MODEL_NAME or ""): float(r.CR) / float(r.TOK) * 1e6 for r in df.itertuples()}


def count_tokens_sql(lang: str, rows_sql: str, models: dict[str, str], prompts: dict[str, str]) -> str:
    """Input tokens per 1,000 rows for AI_CLASSIFY and for custom functions (prompt text counted once + the average body).

    models/prompts: {label: model} / {label: prompt or function-body text}. Counts input tokens only (like module 04b).
    """
    a = compliance_assets.get(lang)
    cats = quote_literal(json.dumps(a.categories, ensure_ascii=False))
    cols = [f"1000 * AVG(AI_COUNT_TOKENS('ai_classify', BODY, PARSE_JSON({cats}))) AS \"AI_CLASSIFY\""]
    for label, model in models.items():
        cols.append(
            f"1000 * (AVG(AI_COUNT_TOKENS('ai_complete', {quote_literal(model)}, BODY)) "
            f"+ AI_COUNT_TOKENS('ai_complete', {quote_literal(model)}, {quote_literal(prompts[label])})) AS \"{label}\""
        )
    return f"SELECT {', '.join(cols)} FROM ({rows_sql})"


# ---------------------------------------------------------------------------------------------------------------------
# Charts and diagrams (Plotly)
# ---------------------------------------------------------------------------------------------------------------------
def loop_diagram():
    """The LLMOps feedback loop as a box-and-arrow diagram (labels follow the display language)."""
    from . import diagrams

    t = i18n.t
    nodes = [
        {"id": "judge", "label": t("① 判定", "1 Judge"), "sub": t("JUDGE_INQUIRY_PROD で新着を判定", "new arrivals via JUDGE_INQUIRY_PROD"), "kind": "platform", "x": 0, "y": 1.1, "w": 2.3},
        {"id": "review", "label": t("② レビュー", "2 Review"), "sub": t("疑わしいものと抜き取りを人が確認", "humans check flagged + audit sample"), "kind": "human", "x": 2.8, "y": 1.1, "w": 2.3},
        {"id": "data", "label": t("③ データセット", "3 Dataset"), "sub": t("レビュー結果を v2 に追加", "reviewed rows become version v2"), "kind": "data", "x": 5.6, "y": 1.1, "w": 2.3},
        {"id": "eval", "label": t("④ Evaluate", "4 Evaluate"), "sub": t("holdout で劣化を検知", "detect the drop on the holdout"), "kind": "platform", "x": 8.4, "y": 1.1, "w": 2.3},
        {"id": "opt", "label": t("⑤ Optimize", "5 Optimize"), "sub": t("dev で候補を探索（品質と費用）", "search candidates on dev (quality, cost)"), "kind": "model", "x": 8.4, "y": -0.9, "w": 2.3},
        {"id": "gate", "label": t("⑥ ゲートと昇格", "6 Gate and promote"), "sub": t("holdout で判定し PROD を入れ替え", "decide on the holdout, replace PROD"), "kind": "result", "x": 5.6, "y": -0.9, "w": 2.3},
        {"id": "roll", "label": t("⑦ ロールバック", "7 Roll back"), "sub": t("記録から前の版に戻す", "restore the previous version from the log"), "kind": "fraud", "x": 2.8, "y": -0.9, "w": 2.3},
    ]
    edges = [
        ("judge", "review"),
        ("review", "data"),
        ("data", "eval"),
        ("eval", "opt", t("基準を下回った", "below the bar")),
        ("opt", "gate"),
        ("gate", "judge", t("PROD を更新", "PROD updated")),
        {"src": "gate", "dst": "roll", "label": t("悪化したら", "if it gets worse"), "dashed": True},
    ]
    return diagrams.flow(nodes, edges, title=t("LLMOps のフィードバックループ", "The LLMOps feedback loop"), ppu=100, height=380)


def plot_scores(items: list[tuple[str, list[float]]], title: str, ylabel: str, width: int = 900, height: int = 420):
    """Bar chart of the mean score per label with each evaluation run drawn as a dot (the spread between runs).

    items: [(label, [score of EVAL_1, EVAL_2, ...]), ...]
    """
    import plotly.graph_objects as go

    from . import plots

    fig = go.Figure()
    labels = [lbl for lbl, _ in items]
    means = [sum(v) / len(v) for _, v in items]
    fig.add_trace(
        go.Bar(x=labels, y=means, marker_color=plots.PALETTE[: len(items)] if len(items) <= 6 else None, text=[f"{m:.3f}" for m in means], textposition="outside", name=i18n.t("平均", "mean"))
    )
    fig.add_trace(
        go.Scatter(
            x=[lbl for lbl, v in items for _ in v],
            y=[x for _, v in items for x in v],
            mode="markers",
            marker={"color": "#263238", "size": 8, "symbol": "diamond"},
            name=i18n.t("各 run", "each run"),
        )
    )
    plots.style(fig, title, width, height)
    fig.update_yaxes(title_text=ylabel, range=[0, 1.1])
    return fig


def plot_frontier(summary: pd.DataFrame, width: int = 900, height: int = 460):
    """val_score vs. cost_compared_to_seed of the optimization runs; frontier runs are highlighted."""
    import plotly.graph_objects as go

    from . import plots

    d = summary.dropna(subset=["val_score", "cost_compared_to_seed"]).copy()
    fig = go.Figure()
    for flag, color, name in ((False, plots.C_GRAY, i18n.t("フロンティア外", "not on the frontier")), (True, plots.C_FRAUD, i18n.t("フロンティア", "frontier"))):
        s = d[d.is_frontier.astype(bool) == flag]
        fig.add_trace(
            go.Scatter(
                x=s.cost_compared_to_seed,
                y=s.val_score,
                mode="markers+text",
                text=s.RUN,
                textposition="top center",
                marker={"size": 13, "color": color},
                name=name,
                hovertemplate="%{text}<br>val_score=%{y:.3f}<br>cost=%{x:.2f}x<extra></extra>",
            )
        )
    fig.add_vline(x=GATE_MAX_COST, line_dash="dash", line_color="#546E7A", annotation_text=i18n.t(f"費用の上限 {GATE_MAX_COST:g} 倍", f"cost limit {GATE_MAX_COST:g}x"))
    plots.style(fig, i18n.t("Optimize の候補：品質と費用（SEED = 1 倍）", "Optimize candidates: quality vs. cost (SEED = 1x)"), width, height)
    fig.update_xaxes(title_text=i18n.t("費用（SEED に対する倍率、対数軸）", "cost (multiple of SEED, log axis)"), type="log")
    fig.update_yaxes(title_text="val_score", range=[0, 1.1])
    return fig
