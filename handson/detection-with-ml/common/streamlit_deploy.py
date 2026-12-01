"""Deploy the review app (Streamlit in Snowflake) with SQL and file uploads only, without the Snowflake CLI."""

import pathlib

from . import i18n

ROOT = pathlib.Path(__file__).resolve().parents[1]
DB = "DETECTION_ML_STUDY"
APP = f"{DB}.REVIEW.DETECTION_ML_REVIEW_APP"
STAGE = f"{DB}.REVIEW.STREAMLIT_STAGE"
WAREHOUSE = "DETECTION_ML_WH"
RUNTIME = "SYSTEM$ST_CONTAINER_RUNTIME_PY3_11"
COMPUTE_POOL = "SYSTEM_COMPUTE_POOL_CPU"
# The container runtime installs dependencies with uv and stops if the source has no pyproject.toml / requirements.txt
FILES = ["streamlit_app.py", "review_rules.py", "pyproject.toml"]
# Built-in PyPI mirror. Without an artifact repository (or an EAI) the runtime cannot resolve the packages in pyproject.toml
ARTIFACT_REPOSITORY = "SNOWFLAKE.SNOWPARK.PYPI_SHARED_REPOSITORY"


def _create_sql(replace: bool, artifact_repository: bool) -> str:
    create = "CREATE OR REPLACE STREAMLIT" if replace else "CREATE STREAMLIT IF NOT EXISTS"
    repo = f"\n  ARTIFACT_REPOSITORIES = ({ARTIFACT_REPOSITORY})" if artifact_repository else ""
    return f"""{create} {APP}
  FROM '@{STAGE}/app'
  MAIN_FILE = 'streamlit_app.py'
  QUERY_WAREHOUSE = {WAREHOUSE}
  RUNTIME_NAME = '{RUNTIME}'
  COMPUTE_POOL = {COMPUTE_POOL}{repo}
  TITLE = '不正検知レビュー / Fraud Detection Review'
  COMMENT = 'DETECTION_ML_HANDSON: review app / レビュー画面'"""


def deploy(session, replace: bool = True) -> str:
    """Put the files of review_app/ on the stage and create the Streamlit object. Returns a description.

    After creation, open the app from Projects > Streamlit in Snowsight.
    """
    session.sql(f"CREATE STAGE IF NOT EXISTS {STAGE} ENCRYPTION = (TYPE = 'SNOWFLAKE_SSE')").collect()
    for name in FILES:
        session.file.put(
            str(ROOT / "review_app" / name), f"@{STAGE}/app", auto_compress=False, overwrite=True
        )
    note = ""
    try:
        session.sql(_create_sql(replace, True)).collect()
    except Exception as e:  # noqa: BLE001  e.g. no USAGE on the artifact repository, or it is unavailable in the account
        session.sql(_create_sql(replace, False)).collect()
        note = i18n.t(
            f"\n注意：Artifact Repository を付けられなかったため、付けずに作成しました（{type(e).__name__}）。"
            "アプリが起動しない場合は、管理者に SNOWFLAKE.PYPI_REPOSITORY_USER の付与を依頼するか、"
            "EAI を付けてください（docs/ja/troubleshooting.md の「05: レビュー画面が開かない」を参照）。",
            f"\nNote: the app was created without an artifact repository ({type(e).__name__}). "
            "If it does not start, ask the administrator to grant SNOWFLAKE.PYPI_REPOSITORY_USER or attach an EAI "
            "(see \"05: the review screen does not open\" in docs/en/troubleshooting.md).",
        )
    return (
        i18n.t(
            f"{APP} を作成しました。Snowsight の Projects > Streamlit から "
            "DETECTION_ML_REVIEW_APP を開いてください（初回の起動には数分かかることがあります）。",
            f"Created {APP}. Open DETECTION_ML_REVIEW_APP from Projects > Streamlit in Snowsight "
            "(the first launch may take a few minutes).",
        )
        + note
    )
