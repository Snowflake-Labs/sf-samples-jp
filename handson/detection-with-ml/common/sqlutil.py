"""Helper for running SQL while showing it."""


def show_sql(session, sql: str):
    """Display the SQL in a readable form and return session.sql(sql) (rendered as Markdown if IPython is available)."""
    text = sql.strip()
    try:
        from IPython.display import Markdown, display

        display(Markdown(f"```sql\n{text}\n```"))
    except Exception:  # noqa: BLE001
        print(text)
    return session.sql(sql)


def split_statements(text: str) -> list[str]:
    """Split SQL text into statements at ';' (the one splitter shared by data_load.run_sql_file and scripts/run_sql.py).

    - "-- ..." comments outside strings and $$ blocks are dropped, so a ';' inside a comment never splits a statement
      (this includes trailing comments such as ");  -- note; more")
    - single-quoted strings (with '' and backslash escapes), double-quoted identifiers and $$ ... $$ blocks
      (Snowflake Scripting, JavaScript) are kept as they are, whatever they contain
    - empty statements are skipped
    """
    out: list[str] = []
    buf: list[str] = []
    i, n = 0, len(text)

    def flush():
        stmt = "".join(buf).strip()
        if stmt:
            out.append(stmt)
        buf.clear()

    while i < n:
        c = text[i]
        if text.startswith("$$", i):
            j = text.find("$$", i + 2)
            j = n - 2 if j < 0 else j
            buf.append(text[i : j + 2])
            i = j + 2
        elif c in "'\"":
            j = i + 1
            while j < n:
                if c == "'" and text[j] == "\\":
                    j += 2
                    continue
                if text[j] == c:
                    if text[j + 1 : j + 2] == c:  # doubled quote = escaped quote
                        j += 2
                        continue
                    break
                j += 1
            buf.append(text[i : j + 1])
            i = j + 1
        elif text.startswith("--", i):
            j = text.find("\n", i)
            i = n if j < 0 else j  # keep the newline
        elif c == ";":
            flush()
            i += 1
        else:
            buf.append(c)
            i += 1
    flush()
    return out
