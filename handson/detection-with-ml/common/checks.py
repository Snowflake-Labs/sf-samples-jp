"""Prerequisite checks. When something is missing, stop with the cause and the fix (used at the top of notebooks)."""

from . import i18n

DB = "DETECTION_ML_STUDY"


class PrerequisiteError(RuntimeError):
    """Raised when a required table or model is missing."""


_MISSING_MARKERS = ("does not exist", "not authorized", "insufficient privileges")


def table_rows(session, fq_name: str) -> int:
    """Row count of a table (or view). -1 if it does not exist (or the role cannot see it).

    Other errors (no active Warehouse, lost connection, ...) are not a missing table, so they are raised as they are.
    """
    try:
        return session.sql(f"SELECT COUNT(*) FROM {fq_name}").collect()[0][0]
    except Exception as e:  # noqa: BLE001
        if any(m in str(e).lower() for m in _MISSING_MARKERS):
            return -1
        raise


def require_tables(session, tables: dict[str, str], min_rows: int = 1) -> dict[str, int]:
    """tables: {"SCHEMA.TABLE": "notebook or step to run first"}. Stops if any requirement is not met.

    Returns {"SCHEMA.TABLE": row count}.
    """
    counts, missing = {}, []
    for name, how in tables.items():
        n = table_rows(session, f"{DB}.{name}")
        counts[name] = n
        if n < min_rows:
            state = i18n.t("存在しません", "does not exist") if n < 0 else i18n.t(f"{n} 行しかありません", f"has only {n} rows")
            missing.append(i18n.t(f"  - {DB}.{name} が{state} → {how}", f"  - {DB}.{name} {state} → {how}"))
    if missing:
        raise PrerequisiteError(
            i18n.t("前提が満たされていません。次を先に実行してください:\n", "Prerequisites are not met. Run the following first:\n")
            + "\n".join(missing)
        )
    return counts


def require_model_version(session, model: str, version: str, how: str) -> None:
    """Check that the given version exists in the Model Registry."""
    from common import registry

    if not registry.has_version(session, model, version):
        raise PrerequisiteError(
            i18n.t(
                f"Model Registry に {DB}.MODELS.{model} の {version} がありません → {how}",
                f"Version {version} of {DB}.MODELS.{model} is not in the Model Registry → {how}",
            )
        )
