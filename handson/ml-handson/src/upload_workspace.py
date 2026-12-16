"""ハンズオン専用の Workspace ML_HANDSON_DB.DEMAND.ML_HANDSON_DEMO を作り、Notebook と関連ファイルをアップロードする。

アップロード先のレイアウト（Snowsight » Projects » Workspaces で、ロール ML_HANDSON_ROLE を選ぶと見える）
  /README.md          ハンズオンの手順書
  /notebooks/         demand_forecast.ipynb（ハンズオンの Notebook 1 本）、common.py（Notebook と同じフォルダに置く）、code_bundle.yml
  /sql/               00_setup / 01_data / 07_model_monitor / 90_reset_to_v1 / 97_resume / 98_suspend / 99_teardown

何度実行しても安全（Workspace は再利用し、ファイルは上書きする）。削除は teardown（DROP WORKSPACE）。
前提: 00_setup.sql 実行済み（ロール・DB・スキーマ・WH）、build_notebooks.py 実行済み（notebooks/ に ipynb がある）。

使い方: SNOWFLAKE_CONNECTION_NAME=<接続名> python src/upload_workspace.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from snowflake.connector.errors import ProgrammingError  # noqa: E402

from snowpark_session import create_snowpark_session  # noqa: E402

DEMO = Path(__file__).resolve().parent.parent
WS = "ML_HANDSON_DB.DEMAND.ML_HANDSON_DEMO"
ROOT = f"snow://workspace/{WS}/versions/head/"
OPTS = "AUTO_COMPRESS=false OVERWRITE=true"


def files() -> list[tuple[Path, str]]:
    """(ローカルファイル, Workspace 内のフォルダ) の一覧。"""
    out = [(DEMO / "README.md", "")]
    nb = sorted((DEMO / "notebooks").glob("*.ipynb"))
    if not nb:
        sys.exit("notebooks/ に ipynb がありません。先に build_notebooks.py を実行してください")
    out += [(p, "notebooks/") for p in nb]
    out += [(DEMO / "notebooks" / n, "notebooks/") for n in ("common.py", "code_bundle.yml")]
    out += [(p, "sql/") for p in sorted((DEMO / "sql").glob("*.sql"))]
    return out


def main() -> int:
    items = files()
    session = create_snowpark_session()
    cur = session.connection.cursor()
    try:
        cur.execute("USE ROLE ML_HANDSON_ROLE")
        cur.execute("USE WAREHOUSE ML_HANDSON_WH")
        cur.execute(f"CREATE WORKSPACE IF NOT EXISTS {WS}")
        print(f"-- Workspace {WS}")
        try:  # ファイルを書き込むには編集中のバージョン（live version）が必要。すでにあれば再利用する
            cur.execute(f"ALTER WORKSPACE {WS} ADD LIVE VERSION FROM LAST")
        except ProgrammingError as e:
            if "already" not in e.msg.lower():
                raise
        for path, folder in items:
            cur.execute(f"PUT file://{path} {ROOT}{folder} {OPTS}")
            print(f"-- uploaded {folder}{path.name}")
        cur.execute(f"ALTER WORKSPACE {WS} COMMIT")
        cur.execute(f"LIST '{ROOT}'")
        listed = sorted(r[0].split("/versions/", 1)[-1].split("/", 1)[-1] for r in cur.fetchall())
        expected = sorted(f"{folder}{p.name}" for p, folder in items)
        missing = [e for e in expected if e not in listed]
        print(f"-- {len(listed)} files in workspace (committed)")
        if missing:
            print(f"-- FAILED: missing {missing}")
            return 1
    finally:
        session.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
