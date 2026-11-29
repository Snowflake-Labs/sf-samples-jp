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
