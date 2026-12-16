"""SQL ファイルを順に実行するランナー。エラーが起きた文を表示して終了コード 1 で終了する。

使い方:
    SNOWFLAKE_CONNECTION_NAME=<接続名> python src/run_sql.py sql/00_setup.sql [sql/01_data.sql ...]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from snowflake.connector.errors import ProgrammingError  # noqa: E402
from snowflake.connector.util_text import split_statements  # noqa: E402

from snowpark_session import create_snowpark_session  # noqa: E402


def main(paths: list[str]) -> int:
    session = create_snowpark_session()
    cur = session.connection.cursor()
    try:
        try:  # スクリプトブロック（EXECUTE IMMEDIATE）にはウェアハウスが必要。デモ用 WH があれば使う（なければ何もしない）
            cur.execute("USE WAREHOUSE ML_HANDSON_WH")
        except ProgrammingError:
            pass
        for p in paths:
            print(f"=== {p}")
            with open(p, encoding="utf-8") as f:
                for stmt, _ in split_statements(f, remove_comments=True):
                    if not stmt.strip():  # コメントだけの行が残した空の文
                        continue
                    first = stmt.strip().splitlines()[0][:100]
                    try:
                        cur.execute(stmt)
                    except ProgrammingError as e:
                        print(f"-- FAILED: {first}\n   {e.msg}")
                        return 1
                    print(f"-- OK: {first}")
                    for r in (cur.fetchmany(5) if cur.description else []):
                        print("   ", r)
    finally:
        session.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
