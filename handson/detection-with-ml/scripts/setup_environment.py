"""One-command environment setup for the hands-on (run from a local machine with key-pair authentication).

Steps (each can be skipped; running the script twice is safe, but it resets the learners' results, see "Re-running"):
  a) admin   : run setup/01_admin_setup.sql as the admin role (and setup/01a_admin_pypi_access.sql with --with-pypi)
  b) data    : as the participant role, check the environment, generate and load the synthetic data, validate it
  c) workspaces: create, upload (with --prune) and COMMIT the shared Workspaces for --lang ja / en / both
  d) app     : deploy the review app (Streamlit in Snowflake) as the participant role
  e) summary : SHOW-based state and what to open next

Usage:
  uv run python scripts/setup_environment.py --admin-warehouse <warehouse> [--lang ja|en|both] [--with-pypi]
        [--skip-admin] [--skip-data] [--skip-workspaces] [--skip-app] [--no-prune] [--confirm-reset] [--dry-run]
  --dry-run  print the plan without connecting to Snowflake (--admin-warehouse is not needed)

Re-running: no objects are dropped, but
  - files in the Workspaces under the synced folders that are not in the repository are removed (prune; disable with --no-prune),
    and files that exist in the repository are overwritten (so edits made in the shared Workspaces are lost);
  - RAW / FEATURES are built with the same data (seed 42) when they are missing or incomplete; when they already hold the
    expected rows and the result tables have no rows, nothing is rebuilt. The result tables that setup/02_tables.sql creates
    with CREATE OR REPLACE (RESULTS.FRAUD_SCORES, RESULTS.INQUIRY_JUDGEMENTS*) lose their rows only with --confirm-reset
    (skip the step with --skip-data). The audit trail,
    review and inference tables (REVIEW.QUEUE / DECISIONS, MONITORING.PROMOTION_LOG / METRIC_HISTORY, RESULTS.INFERENCE_LOG, ...)
    keep their rows. When result tables hold rows of other modules the data step stops, unless --confirm-reset is given.
  Re-running therefore resets part of the learners' results. Use --skip-data / --no-prune when the environment is already in use.
  If a Workspace has unpublished changes (someone is working in it), the Workspace step stops; use --force only when you are sure.
  Prune only removes published files, never kernel/Snowsight files (__pycache__/, *.pyc, .ipynb_checkpoints/, .snowflake/).

The connection is given by SNOWFLAKE_CONNECTION_NAME / SNOWFLAKE_PRIVATE_KEY_FILE (see common/session.py).
The connecting user must be able to use ACCOUNTADMIN: the admin SQL files themselves run USE ROLE ACCOUNTADMIN, and --admin-role
only selects the role of the session that runs them. The participant steps run as DETECTION_ML_ROLE,
which the admin SQL grants to the connecting user, so the Workspaces are owned by the participant role.
The account / organization names are only printed (never written to a file).
"""

import argparse
import os
import pathlib
import sys
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

DB = "DETECTION_ML_STUDY"
SCHEMA = "PUBLIC"
WAREHOUSE = "DETECTION_ML_WH"
COMPUTE_POOL = "DETECTION_ML_POOL"
DEFAULT_WORKSPACES = {"ja": "DETECTION_ML_JA", "en": "DETECTION_ML_EN"}
ADMIN_SQL = "setup/01_admin_setup.sql"
PYPI_SQL = "setup/01a_admin_pypi_access.sql"


def parse_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Set up the whole hands-on environment with one command.")
    ap.add_argument(
        "--admin-role",
        default="ACCOUNTADMIN",
        help="initial role of the session that runs the admin SQL (default: ACCOUNTADMIN). ACCOUNTADMIN is required: the SQL files "
        "run USE ROLE ACCOUNTADMIN themselves, so this option does not select a different role for them",
    )
    ap.add_argument("--role", default="DETECTION_ML_ROLE", help="participant role (default: DETECTION_ML_ROLE)")
    ap.add_argument(
        "--admin-warehouse",
        default=os.environ.get("SNOWFLAKE_WAREHOUSE"),
        help="existing warehouse for the conflict check of the admin SQL (default: env SNOWFLAKE_WAREHOUSE)",
    )
    ap.add_argument("--with-pypi", action="store_true", help=f"also run {PYPI_SQL} (External Access Integration for PyPI)")
    ap.add_argument("--lang", choices=["ja", "en", "both"], default="both", help="Workspaces to create (default: both)")
    ap.add_argument("--workspace-ja", default=DEFAULT_WORKSPACES["ja"], help="Workspace name (in DETECTION_ML_STUDY.PUBLIC) for Japanese")
    ap.add_argument("--workspace-en", default=DEFAULT_WORKSPACES["en"], help="Workspace name (in DETECTION_ML_STUDY.PUBLIC) for English")
    ap.add_argument("--no-prune", action="store_true", help="do not remove stale files from the Workspaces (default: prune)")
    ap.add_argument(
        "--force",
        action="store_true",
        help="sync a Workspace even if it has unpublished changes (a live version); by default the sync stops so that "
        "nobody's work in progress is published or removed",
    )
    ap.add_argument(
        "--confirm-reset",
        action="store_true",
        help="allow step b to rebuild data when result tables already hold rows of other modules (otherwise it stops; see 'Re-running')",
    )
    ap.add_argument("--skip-admin", action="store_true", help="skip step a (admin SQL)")
    ap.add_argument("--skip-data", action="store_true", help="skip step b (data load)")
    ap.add_argument("--skip-workspaces", action="store_true", help="skip step c (Workspaces)")
    ap.add_argument("--skip-app", action="store_true", help="skip step d (review app)")
    ap.add_argument("--dry-run", action="store_true", help="print the plan only (no connection)")
    a = ap.parse_args(argv)
    if not a.skip_admin and not a.dry_run and not a.admin_warehouse:
        ap.error("--admin-warehouse (or env SNOWFLAKE_WAREHOUSE) is required: the conflict check in the admin SQL needs an existing warehouse")
    return a


def workspace_fqns(a: argparse.Namespace) -> dict[str, str]:
    """{lang: fully qualified Workspace name} for the requested languages."""
    langs = ["ja", "en"] if a.lang == "both" else [a.lang]
    names = {"ja": a.workspace_ja, "en": a.workspace_en}
    return {lang: f"{DB}.{SCHEMA}.{names[lang]}" for lang in langs}


def build_plan(a: argparse.Namespace) -> list[str]:
    """Human-readable list of what will run (pure; the plan never contains DROP)."""
    plan = []
    if not a.skip_admin:
        sql = ADMIN_SQL + (f" + {PYPI_SQL}" if a.with_pypi else "")
        plan.append(f"a) admin: run {sql} as {a.admin_role} (warehouse {a.admin_warehouse or 'not set'}; the SQL runs USE ROLE ACCOUNTADMIN)")
    if not a.skip_data:
        plan.append(f"b) data: as {a.role}: check_environment, load_all (builds RAW / FEATURES unless already complete; stops if result tables hold rows unless --confirm-reset), validate")
    if not a.skip_workspaces:
        for lang, fqn in workspace_fqns(a).items():
            plan.append(
                f"c) workspace [{lang}]: as {a.role}: CREATE WORKSPACE IF NOT EXISTS {fqn}; upload"
                f"{'' if a.no_prune else ' with prune (removes Workspace files that are not in the repository)'}; COMMIT; open notebooks/{lang}/README.md first"
            )
    if not a.skip_app:
        plan.append(f"d) review app: as {a.role}: deploy the Streamlit app (replaces it if it exists)")
    plan.append("e) summary: SHOW-based state and next steps")
    return plan


APP_HOST = "https://app.snowflake.com"


def workspace_file_url(org: str, account: str, fqn: str, path: str) -> str:
    """Snowsight URL of a file in a Workspace: <host>/<org>/<account>/#/workspaces/ws/<DB>/<SCHEMA>/<WS>/<path>."""
    db, schema, ws = fqn.split(".")
    segs = "/".join(urllib.parse.quote(x, safe="") for x in (db, schema, ws))
    return f"{APP_HOST}/{org}/{account}/#/workspaces/ws/{segs}/{urllib.parse.quote(path, safe='/')}"


def open_session(role: str, warehouse: str | None = None):
    """New key-pair session that really runs as `role` (verified)."""
    from snowflake.snowpark import Session

    from common.session import local_connection_config

    session = Session.builder.configs(local_connection_config()).create()
    session.use_role(role)
    if warehouse:
        session.use_warehouse(warehouse)
    actual = session.sql("SELECT CURRENT_ROLE()").collect()[0][0]
    if actual.upper() != role.upper():
        raise RuntimeError(f"Expected to run as {role} but the session role is {actual}")
    return session


def run_admin(a: argparse.Namespace) -> None:
    from run_sql import statements

    session = open_session(a.admin_role, a.admin_warehouse)
    try:
        # The SQL files contain their own USE ROLE ACCOUNTADMIN; run the statements in one session so SET variables carry over
        for rel in [ADMIN_SQL] + ([PYPI_SQL] if a.with_pypi else []):
            for st in statements((ROOT / rel).read_text()):
                print(f"{rel}: {st.splitlines()[0][:90]}", flush=True)
                session.sql(st).collect()
    finally:
        session.close()


def run_data(session, confirm_reset: bool = False) -> None:
    from common import data_load

    data_load.check_environment(session)
    counts = data_load.load_all(session, confirm_reset=confirm_reset)
    for k, v in counts.items():
        print(f"loaded {k}: {v}")
    df = data_load.validate(session)
    print(f"validate: {int(df['OK'].sum())}/{len(df)} OK")


def run_workspaces(session, a: argparse.Namespace) -> dict[str, dict[str, int]]:
    from sync_workspace import sync

    results = {}
    for lang, fqn in workspace_fqns(a).items():
        print(f"--- Workspace [{lang}] {fqn}", flush=True)
        results[lang] = sync(session, fqn, prune=not a.no_prune, force=a.force)
    return results


def print_summary(session, a: argparse.Namespace, ws_results: dict[str, dict[str, int]]) -> None:
    print("\n=== Summary ===")
    for label, sql in [
        ("compute pool", f"SHOW COMPUTE POOLS LIKE '{COMPUTE_POOL}'"),
        ("warehouse", f"SHOW WAREHOUSES LIKE '{WAREHOUSE}'"),
    ]:
        rows = session.sql(sql).collect()
        print(f"{label}: " + (", ".join(f"{r['name']} state={r['state']}" for r in rows) or "not found"))
    org, account = session.sql("SELECT CURRENT_ORGANIZATION_NAME(), CURRENT_ACCOUNT_NAME()").collect()[0]
    for lang, fqn in workspace_fqns(a).items():
        counts = ws_results.get(lang)
        if counts is not None:
            print(f"workspace {fqn}: {counts['uploaded']} uploaded, {counts['removed']} removed, {counts['head']} files in head")
        print(f"  open first: notebooks/{lang}/README.md")
        print("  " + workspace_file_url(org, account, fqn, f"notebooks/{lang}/README.md") + "  (best effort; or use Share » Copy URL)")
    print("\nNext steps: learners open the Workspace in Snowsight (Projects > Workspaces, shared Workspaces) and follow")
    print("notebooks/ja/README.md (Japanese) or notebooks/en/README.md (English). Stop the compute pool when you are done.")


def main(argv=None) -> int:
    a = parse_args(argv)
    plan = build_plan(a)
    print("Plan:" if not a.dry_run else "Plan (dry run, nothing is executed):")
    for line in plan:
        print(f"  {line}")
    if a.dry_run:
        return 0

    if not a.skip_admin:
        run_admin(a)
    session = open_session(a.role, WAREHOUSE)
    ws_results: dict[str, dict[str, int]] = {}
    try:
        session.use_database(DB)
        if not a.skip_data:
            run_data(session, confirm_reset=a.confirm_reset)
        if not a.skip_workspaces:
            from sync_workspace import UnpublishedChangesError

            try:
                ws_results = run_workspaces(session, a)
            except UnpublishedChangesError as e:
                print(f"stopped: {e}", file=sys.stderr)
                return 2
        if not a.skip_app:
            from common import streamlit_deploy

            print(streamlit_deploy.deploy(session))
        print_summary(session, a, ws_results)
    finally:
        session.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
