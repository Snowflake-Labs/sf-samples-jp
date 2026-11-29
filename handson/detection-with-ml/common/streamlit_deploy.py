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
FILES = ["streamlit_app.py", "review_rules.py"]


def deploy(session, replace: bool = True) -> str:
    """Put the files of review_app/ on the stage and create the Streamlit object. Returns a description.

    After creation, open the app from Projects > Streamlit in Snowsight.
    """
    session.sql(f"CREATE STAGE IF NOT EXISTS {STAGE} ENCRYPTION = (TYPE = 'SNOWFLAKE_SSE')").collect()
    for name in FILES:
        session.file.put(
            str(ROOT / "review_app" / name), f"@{STAGE}/app", auto_compress=False, overwrite=True
        )
    create = "CREATE OR REPLACE STREAMLIT" if replace else "CREATE STREAMLIT IF NOT EXISTS"
    session.sql(
        f"""{create} {APP}
  FROM '@{STAGE}/app'
  MAIN_FILE = 'streamlit_app.py'
  QUERY_WAREHOUSE = {WAREHOUSE}
  RUNTIME_NAME = '{RUNTIME}'
  COMPUTE_POOL = {COMPUTE_POOL}
  TITLE = '不正検知レビュー / Fraud Detection Review'
  COMMENT = 'DETECTION_ML_HANDSON: review app / レビュー画面'"""
    ).collect()
    return i18n.t(
        f"{APP} を作成しました。Snowsight の Projects > Streamlit から "
        "DETECTION_ML_REVIEW_APP を開いてください（初回の起動には数分かかることがあります）。",
        f"Created {APP}. Open DETECTION_ML_REVIEW_APP from Projects > Streamlit in Snowsight "
        "(the first launch may take a few minutes).",
    )
