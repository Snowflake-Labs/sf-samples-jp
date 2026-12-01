"""Helpers to submit, wait for, and show logs of ML Jobs (snowflake.ml.jobs)."""

import time

from snowflake.ml import jobs

from . import i18n

COMPUTE_POOL = "DETECTION_ML_POOL"
STAGE = "DETECTION_ML_STUDY.MODELS.JOB_STAGE"
PYPI_EAI = "DETECTION_ML_PYPI_ACCESS"
# Align the snowflake-ml-python version between the Job container and the notebook / local environment
# (same as requirements.txt)
ML_VERSION = "2.7.0"
XGBOOST_VERSION = "3.2.0"  # the version verified locally (requirements.txt)
RETRAIN_REQUIREMENTS = [f"xgboost=={XGBOOST_VERSION}", f"snowflake-ml-python=={ML_VERSION}"]


def submit(
    target,
    *,
    args=None,
    pip_requirements=None,
    external_access_integrations=None,
    compute_pool=COMPUTE_POOL,
    stage=STAGE,
    session=None,
    **kwargs,
):
    """target: a .py file / directory / function."""
    common = dict(
        stage_name=stage,
        pip_requirements=pip_requirements,
        external_access_integrations=external_access_integrations,
        session=session,
        **kwargs,
    )
    if callable(target):
        definition = jobs.remote(compute_pool, **common)(target)
        return definition(*(args or []))
    if str(target).endswith(".py"):
        return jobs.submit_file(target, compute_pool, args=args, **common)
    return jobs.submit_directory(target, compute_pool, args=args, **common)


def pip_kwargs(session, requirements=None, eai=PYPI_EAI):
    """Arguments for a Job that adds packages with pip. Returned only when an External Access Integration is available.

    In environments without the EAI (not created, trial accounts, etc.), returns an empty dict so the Job runs
    with the packages preinstalled in the Container Runtime."""
    try:
        found = session.sql(f"SHOW EXTERNAL ACCESS INTEGRATIONS LIKE '{eai}'").collect()
    except Exception:  # noqa: BLE001  no privilege / SHOW is unavailable
        found = []
    if not found:
        return {}
    return {
        "pip_requirements": list(requirements or RETRAIN_REQUIREMENTS),
        "external_access_integrations": [eai],
    }


def run_local(script, args=None, session=None):
    """Run the same script inside the notebook process instead of as an ML Job (RUN_MODE=LIGHT).

    Like an ML Job, the script is run as `__main__` (same as `python script.py args`).
    Classes defined in the script then belong to `__main__`, so they can be bundled into the model when it is
    registered in the Model Registry (same behaviour as inside an ML Job).
    The script obtains this notebook's session with get_active_session().
    common/ is added to the import path so that scripts in jobs/ can import the common/ functions they depend on.
    """
    import runpy
    import sys
    from pathlib import Path

    script = Path(script).resolve()
    common_dir = str(Path(__file__).resolve().parent)
    old_argv, old_path = sys.argv, list(sys.path)
    sys.argv = [str(script), *[str(a) for a in (args or [])]]
    sys.path.insert(0, common_dir)
    sys.path.insert(0, str(script.parent))
    try:
        runpy.run_path(str(script), run_name="__main__")
    finally:
        sys.argv, sys.path[:] = old_argv, old_path


def wait(job, poll=10, timeout=1800, verbose=True):
    """Poll status until a terminal state is reached and return it."""
    start = time.time()
    last = None
    while True:
        status = job.status
        if verbose and status != last:
            print(f"[{time.time() - start:6.1f}s] {job.id}: {status}")
            last = status
        if status in ("DONE", "FAILED", "CANCELLED", "INTERNAL_ERROR", "DELETED"):
            return status
        if time.time() - start > timeout:
            raise TimeoutError(
                i18n.t(
                    f"ジョブ {job.id} が {timeout} 秒以内に終わりませんでした（状態: {status}）",
                    f"job {job.id} did not finish in {timeout}s (status={status})",
                )
            )
        time.sleep(poll)


def show_logs(job, limit=-1):
    job.show_logs(limit=limit)


def cleanup_finished(session, schema="DETECTION_ML_STUDY.PUBLIC", dry_run=True, prefix=None):
    """Delete finished (DONE / FAILED) ML Job services. With dry_run=True, only return the list of targets.

    If prefix is given, only Jobs whose name starts with that prefix are targeted (e.g. "LOF")."""
    rows = session.sql(f"SHOW SERVICES IN SCHEMA {schema}").collect()
    targets = [
        r["name"]
        for r in rows
        if r["is_job"] in ("true", True)
        and r["status"] in ("DONE", "FAILED")
        and (prefix is None or r["name"].startswith(prefix.upper()))
    ]
    if not dry_run:
        for n in targets:
            session.sql(f"DROP SERVICE IF EXISTS {schema}.{n}").collect()
    return targets
