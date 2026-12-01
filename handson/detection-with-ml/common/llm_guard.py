"""Helper that shows likely causes and fixes when a Cortex AI function call fails (for module 04b).

Usage:
    with llm_guard.ai_errors("AI_FILTER", model="llama3.3-70b"):
        session.sql(sql).collect()

The exception is not swallowed: the cause and fix are shown, then it is re-raised as is.
"""

from contextlib import contextmanager

from . import i18n

DOC_CROSS_REGION = (
    "https://docs.snowflake.com/en/user-guide/snowflake-cortex/cross-region-inference"
)
DOC_MODEL_AVAILABILITY = (
    "https://docs.snowflake.com/en/user-guide/snowflake-cortex/model-availability"
)
DOC_PRIVILEGES = "https://docs.snowflake.com/en/user-guide/snowflake-cortex/aisql-privileges-and-access"

_MAX_MESSAGE_CHARS = 500

_PRIVILEGE_KEYS = (
    "privilege",
    "not authorized",
    "access denied",
    "insufficient",
    "permission",
)
_MODEL_KEYS = (  # specific phrases: bare words such as "model", "unknown" or "cross" also appear in unrelated errors
    "model not",
    "model is not",
    "unknown model",
    "invalid model",
    "not found",
    "unavailable",
    "not supported",
    "region",
    "cross-region",
    "cross region",
)
_CAPACITY_KEYS = (
    "rate limit",
    "throttl",
    "quota",
    "capacity",
    "too many",
    "http 429",
    "status 429",
    "status code 429",
    "error 429",
    "timeout",
    "timed out",
)


def diagnose(message: str, model: str | None = None) -> list[str]:
    """Return likely causes and fixes for an error message. If none can be identified, return all three."""
    m = message.lower()
    model_hint = i18n.t(f"（現在のモデル: {model}）", f" (current model: {model})") if model else ""

    privilege = i18n.t(
        "".join(
            [
                "権限が足りない可能性があります。",
                "実行ロールに `SNOWFLAKE.CORTEX_USER` データベースロールと `USE AI FUNCTIONS` 権限が必要です",
                f"（管理者に依頼してください。{DOC_PRIVILEGES}）。",
            ]
        ),
        "".join(
            [
                "You may be missing privileges. ",
                "The executing role needs the `SNOWFLAKE.CORTEX_USER` database role and the `USE AI FUNCTIONS` privilege ",
                f"(ask your administrator; {DOC_PRIVILEGES}).",
            ]
        ),
    )
    model_text = i18n.t(
        "".join(
            [
                f"モデルがこのリージョンで使えない、または廃止された可能性があります{model_hint}。",
                "パラメータセルの `LLM_MODEL` を、利用可能なモデルに変更してください",
                f"（一覧: {DOC_MODEL_AVAILABILITY}）。",
                "モデルによっては、クロスリージョン推論（アカウントのパラメータ `CORTEX_ENABLED_CROSS_REGION`）の",
                f"設定が必要です（管理者の操作。{DOC_CROSS_REGION}）。",
            ]
        ),
        "".join(
            [
                f"The model may be unavailable in this region or deprecated{model_hint}. ",
                "Change `LLM_MODEL` in the parameter cell to an available model ",
                f"(list: {DOC_MODEL_AVAILABILITY}). ",
                "Some models require cross-region inference (the account parameter `CORTEX_ENABLED_CROSS_REGION`), ",
                f"which an administrator must set ({DOC_CROSS_REGION}).",
            ]
        ),
    )
    capacity = i18n.t(
        '呼び出しが集中している、または時間がかかり過ぎた可能性があります。少し待って再実行するか、`RUN_MODE = "LIGHT"` で判定件数を減らしてください。',
        "Calls may be too concentrated or took too long. Wait a moment and re-run, "
        'or reduce the number of judgements with `RUN_MODE = "LIGHT"`.',
    )

    candidates = [
        (_PRIVILEGE_KEYS, privilege),
        (_MODEL_KEYS, model_text),
        (_CAPACITY_KEYS, capacity),
    ]
    hits = [text for keys, text in candidates if any(k in m for k in keys)]
    return hits or [text for _, text in candidates]


@contextmanager
def ai_errors(label: str, model: str | None = None):
    """Show a failure inside the with block together with its cause and fix, then re-raise it."""
    try:
        yield
    except Exception as e:
        message = str(e).strip().replace("\n", " ")
        if len(message) > _MAX_MESSAGE_CHARS:
            message = message[:_MAX_MESSAGE_CHARS] + " …"
        print(
            i18n.t(
                f"[{label}] Cortex AI 関数の呼び出しに失敗しました: {type(e).__name__}",
                f"[{label}] The Cortex AI function call failed: {type(e).__name__}",
            )
        )
        print(i18n.t(f"  エラー内容: {message}", f"  Error: {message}"))
        print(i18n.t("  考えられる原因と対処:", "  Possible causes and fixes:"))
        for i, text in enumerate(diagnose(message, model), start=1):
            print(f"   {i}. {text}")
        raise
