"""Double-check rules of the review app (pure functions with no Snowflake dependency, tested with pytest).

- At most 2 rounds. HOLD (pending) does not count as a round.
- The 2nd round can only be recorded by a reviewer different from the 1st.
- A second reviewer is required when (matches the module 05 notebook):
  * the 1st decision is FRAUD (confirmation before the fraud is finalized)
  * LEGIT in the HIGH band (overturning the automatic hold)
  * in the MID band, the score is near the decision threshold (0.5) within +-0.1
    (the borderline region inside the MID band, tau_l to tau_h)
- If the 2nd decision disagrees with the 1st, the status becomes ESCALATED and a third person (a manager)
  makes the final decision within the 2nd-round slot.

Messages are bilingual: pass lang="ja" (default) or lang="en" to ``evaluate``.
"""

from dataclasses import dataclass

ALLOWED_BANDS = ("HIGH", "MID", "LOW")
ALLOWED_STATUSES = ("OPEN", "IN_REVIEW", "ESCALATED", "DONE")
ALLOWED_DECISIONS = ("FRAUD", "LEGIT", "HOLD")
DECISION_THRESHOLD = 0.5
NEAR_MARGIN = 0.1
MAX_ROUNDS = 2


@dataclass
class Outcome:
    ok: bool
    message: str = ""
    review_round: int = 0
    status: str = ""
    need_second: bool = False


def needs_second(decision: str, band: str, score: float) -> bool:
    if decision == "FRAUD":
        return True
    if band == "HIGH" and decision == "LEGIT":
        return True
    return band == "MID" and abs(score - DECISION_THRESHOLD) <= NEAR_MARGIN


MESSAGES = {
    "ja": {
        "invalid": "不正な入力です",
        "same_reviewer": "同じレビュアーは再度判定できません（別のレビュアーが必要です）",
        "max_rounds": "このトランザクションは最大 {n} ラウンドのレビューが完了しています",
    },
    "en": {
        "invalid": "Invalid input",
        "same_reviewer": "The same reviewer cannot decide again (a different reviewer is required)",
        "max_rounds": "The maximum of {n} review rounds has already been completed for this transaction",
    },
}


def evaluate(past, reviewer: str, decision: str, band: str, score: float, lang: str = "ja") -> Outcome:
    """past: [(reviewer, decision, review_round), ...] (the decisions so far). lang: message language ("ja" / "en")."""
    msg = MESSAGES.get(lang, MESSAGES["ja"])
    if decision not in ALLOWED_DECISIONS or band not in ALLOWED_BANDS:
        return Outcome(False, msg["invalid"])
    final = [(r, d, n) for r, d, n in past if d != "HOLD"]
    done_rounds = max((n for _, _, n in final), default=0)
    if decision == "HOLD":
        return Outcome(True, "", done_rounds + 1, "IN_REVIEW")
    r1 = [r for r, _, n in final if n == 1]
    if done_rounds == 0:
        need = needs_second(decision, band, score)
        return Outcome(True, "", 1, "IN_REVIEW" if need else "DONE", need)
    if reviewer in {r for r, _, _ in final}:
        return Outcome(False, msg["same_reviewer"])
    r2 = [d for _, d, n in final if n == 2]
    d1 = next(d for _, d, n in final if n == 1)
    if done_rounds == 1:
        if decision != d1:
            return Outcome(True, "", 2, "ESCALATED")
        return Outcome(True, "", 2, "DONE")
    # done_rounds == 2: only the manager's decision on a disagreement (never exceeds the 2-round maximum)
    if len(r2) == 1 and r2[0] != d1 and len(r1) == 1:
        return Outcome(True, "", 2, "DONE")
    return Outcome(False, msg["max_rounds"].format(n=MAX_ROUNDS))
