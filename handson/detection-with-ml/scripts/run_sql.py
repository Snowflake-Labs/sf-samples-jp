"""Run SQL files from top to bottom (for running the administrator SQL from a local machine; running it as a Snowsight SQL file is equivalent).

Usage: uv run python scripts/run_sql.py setup/01_admin_setup.sql [more files ...]
A block enclosed in $$ ... $$ (Snowflake Scripting) is run as a single statement. Comment lines (lines starting with --) are not run.
The connection is given by the environment variables SNOWFLAKE_CONNECTION_NAME and SNOWFLAKE_PRIVATE_KEY_FILE (key-pair authentication; see common/session.py).
Set SNOWFLAKE_WAREHOUSE to use a warehouse other than the user's default (the conflict check in 01_admin_setup.sql needs one).
"""

import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def statements(text: str):
    body = "\n".join(line for line in text.splitlines() if not line.strip().startswith("--"))
    cur = ""
    for part in re.split(r"(\$\$.*?\$\$)", body, flags=re.DOTALL):
        if part.startswith("$$"):
            cur += part
            continue
        segs = part.split(";")
        for s in segs[:-1]:
            cur += s
            if cur.strip():
                yield cur.strip()
            cur = ""
        cur += segs[-1]
    if cur.strip():
        yield cur.strip()


def main(paths):
    from snowflake.snowpark import Session

    from common.session import local_connection_config

    session = Session.builder.configs(local_connection_config()).create()
    if os.environ.get("SNOWFLAKE_WAREHOUSE"):
        session.use_warehouse(os.environ["SNOWFLAKE_WAREHOUSE"])
    for p in paths:
        for st in statements(pathlib.Path(p).read_text()):
            print(f"{p}: {st.splitlines()[0][:90]}", flush=True)
            rows = session.sql(st).collect()
            if rows and len(rows) <= 5:
                print("   ->", [tuple(r) for r in rows][:5])
    session.close()


if __name__ == "__main__":
    main(sys.argv[1:])
