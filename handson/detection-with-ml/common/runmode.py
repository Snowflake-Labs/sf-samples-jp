"""Validation of the notebook run mode (RUN_MODE).

FULL : run everything (ML Jobs, LLM judgement on all rows, Task graphs, ...).
LIGHT: scale down heavy work (ML Jobs run inside the notebook process, fewer LLM judgements, ...).
"""

from . import i18n

VALID = ("FULL", "LIGHT")


def resolve(run_mode: str) -> bool:
    """Validate RUN_MODE and return True when it is FULL."""
    if run_mode not in VALID:
        raise ValueError(
            i18n.t(
                f'RUN_MODE は "FULL" か "LIGHT" を指定してください（指定値: {run_mode!r}）',
                f'RUN_MODE must be "FULL" or "LIGHT" (got: {run_mode!r})',
            )
        )
    return run_mode == "FULL"


def describe(run_mode: str) -> str:
    """Describe the current mode in one line."""
    if resolve(run_mode):
        return i18n.t(
            "RUN_MODE=FULL: すべての処理を実行します（ML Job がある場合は Compute Pool に投入して待機します）。",
            "RUN_MODE=FULL: runs everything (if an ML Job is involved, it is submitted to the Compute Pool and awaited).",
        )
    return i18n.t(
        "RUN_MODE=LIGHT: 重い処理を縮小します（ML Job は投入せずこのノートブック内で実行し、LLM の判定件数などを絞ります）。",
        "RUN_MODE=LIGHT: scales down heavy work (ML Jobs run inside this notebook instead of being submitted, "
        "and the number of LLM judgements is reduced).",
    )
