"""Double-check rules of the review app (no Snowflake dependency, tested with pytest).

This module is the single source of the rules: the review app imports it, and common/hitl_scenario.py (the synthetic
review results of module 05) calls ``needs_second`` so that the scenario and the screen cannot drift apart.

- At most 2 rounds. HOLD (pending) is a state, not a decision: it does not count as a round, never changes a
  finished case (a DONE case stays DONE, an ESCALATED case keeps waiting for the manager) and is ignored by REVIEW.LABELS.
- The 2nd round can only be recorded by a reviewer different from the 1st.
- A second reviewer is required when:
  * the 1st decision is FRAUD (confirmation before the fraud is finalized)
  * LEGIT in the HIGH band (overturning the automatic hold)
  * in the MID band, the score is near the decision threshold (0.5) within +-0.1
    (the borderline region inside the MID band, tau_l to tau_h)
- If the 2nd decision disagrees with the 1st, the status becomes ESCALATED and a third person (a manager)
  makes the final decision within the 2nd-round slot. When ``managers`` is given, only a listed user can do it.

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
    existing: int = 0  # decisions (not HOLD) already recorded in review_round: the slot this decision fills


def needs_second(decision: str, band: str, score: float) -> bool:
    if decision == "FRAUD":
        return True
    if band == "HIGH" and decision == "LEGIT":
        return True
    return band == "MID" and abs(score - DECISION_THRESHOLD) <= NEAR_MARGIN


def current_status(final, band: str, score: float) -> str:
    """Queue status implied by the final (non-HOLD) decisions: OPEN / IN_REVIEW / ESCALATED / DONE.

    final: [(reviewer, decision, review_round), ...] without HOLD rows."""
    if not final:
        return "OPEN"
    done_rounds = max(n for _, _, n in final)
    d1 = next((d for _, d, n in final if n == 1), None)
    if d1 is None:
        return "DONE"
    if done_rounds == 1:
        return "IN_REVIEW" if needs_second(d1, band, score) else "DONE"
    r2 = [d for _, d, n in final if n == 2]
    return "ESCALATED" if len(r2) == 1 and r2[0] != d1 else "DONE"


def resolve_reviewer(user_info, fallback):
    """Name of the person using the app, and where it came from.

    In an app that runs with owner's rights, CURRENT_USER() is the app owner for everybody, so the viewer is taken from
    Streamlit's ``st.user`` (user_name, then email). ``fallback`` (a callable returning CURRENT_USER()) is used only when
    st.user has neither (for example a local run). Returns (name, source) with source in
    {"user_name", "email", "current_user"}; "current_user" means that different people may not be told apart.
    """
    for key in ("user_name", "email"):
        value = None
        if user_info is not None:
            try:
                value = user_info[key]
            except Exception:  # noqa: BLE001  not subscriptable / missing key: try the attribute
                value = getattr(user_info, key, None)
        if isinstance(value, str) and value.strip():
            return value.strip(), key
    return str(fallback()), "current_user"


MESSAGES = {
    "ja": {
        "not_manager": "最終判断（上長）は、REVIEW.MANAGERS に登録されたユーザーだけが記録できます",
        "invalid": "不正な入力です",
        "same_reviewer": "同じレビュアーは再度判定できません（別のレビュアーが必要です）",
        "max_rounds": "このトランザクションは最大 {n} ラウンドのレビューが完了しています",
    },
    "en": {
        "not_manager": "Only users listed in REVIEW.MANAGERS can record the final (manager) decision",
        "invalid": "Invalid input",
        "same_reviewer": "The same reviewer cannot decide again (a different reviewer is required)",
        "max_rounds": "The maximum of {n} review rounds has already been completed for this transaction",
    },
}


def evaluate(past, reviewer: str, decision: str, band: str, score: float, lang: str = "ja", managers=None) -> Outcome:
    """past: [(reviewer, decision, review_round), ...] (the decisions so far). lang: message language ("ja" / "en").

    managers: users allowed to record the manager's final decision (None = not configured: anybody who has not
    decided yet may). User names are compared case-insensitively."""
    msg = MESSAGES.get(lang, MESSAGES["ja"])
    if decision not in ALLOWED_DECISIONS or band not in ALLOWED_BANDS:
        return Outcome(False, msg["invalid"])
    final = [(r, d, n) for r, d, n in past if d != "HOLD"]
    done_rounds = max((n for _, _, n in final), default=0)
    status = current_status(final, band, score)
    if decision == "HOLD":
        # A state, not a decision: keep the round of the case (never beyond MAX_ROUNDS) and never change a finished or
        # escalated case; only an untouched case becomes IN_REVIEW
        review_round = done_rounds if status == "DONE" else min(done_rounds + 1, MAX_ROUNDS)
        return Outcome(True, "", review_round, "IN_REVIEW" if status == "OPEN" else status)
    r1 = [r for r, _, n in final if n == 1]
    if done_rounds == 0:
        need = needs_second(decision, band, score)
        return Outcome(True, "", 1, "IN_REVIEW" if need else "DONE", need, existing=0)
    if reviewer.casefold() in {r.casefold() for r, _, _ in final}:
        return Outcome(False, msg["same_reviewer"])
    r2 = [d for _, d, n in final if n == 2]
    d1 = next(d for _, d, n in final if n == 1)
    if done_rounds == 1:
        if decision != d1:
            return Outcome(True, "", 2, "ESCALATED", existing=0)
        return Outcome(True, "", 2, "DONE", existing=0)
    # done_rounds == 2: only the manager's decision on a disagreement (never exceeds the 2-round maximum)
    if len(r2) == 1 and r2[0] != d1 and len(r1) == 1:
        if managers is not None and reviewer.casefold() not in {m.casefold() for m in managers}:
            return Outcome(False, msg["not_manager"])
        return Outcome(True, "", 2, "DONE", existing=1)
    return Outcome(False, msg["max_rounds"].format(n=MAX_ROUNDS))


def confirmed_labels(rows, queue=None) -> dict:
    """Python twin of the REVIEW.LABELS view (setup/02_tables.sql): {TX_ID: decision} of the cases whose review is complete.

    rows: [(tx_id, reviewer, decision, review_round, decided_at), ...] (all of REVIEW.DECISIONS, HOLD included).
    queue: optional {tx_id: (band, score)} (REVIEW.QUEUE). Without a queue row only the FRAUD rule can tell that a second
    review is missing. Used by the tests to check that the review scenario yields a label for every case.
    """
    queue = queue or {}
    by_tx: dict = {}
    for tx, reviewer, decision, rnd, at in rows:
        if decision in ("FRAUD", "LEGIT"):
            by_tx.setdefault(tx, []).append((rnd, at, decision))
    labels = {}
    for tx, items in by_tx.items():
        items.sort(key=lambda t: (t[0], t[1]))
        first = [d for r, _, d in items if r == 1]
        d1 = first[-1] if first else None
        later = [d for r, _, d in items if r >= 2]
        if len(later) >= 2:
            ok = True
        elif len(later) == 1:
            ok = d1 is None or d1 == later[0]
        else:
            band, score = queue.get(tx, (None, None))
            second = d1 == "FRAUD" or (band == "HIGH" and d1 == "LEGIT") or (band == "MID" and abs(score - DECISION_THRESHOLD) <= NEAR_MARGIN)
            ok = not second
        if ok:
            labels[tx] = items[-1][2]
    return labels


def load_managers(table_exists, read_names):
    """Allow-list of managers as (managers, problem). managers: None = no restriction, a set = only these users (compared
    case-insensitively by ``evaluate``), an empty set = nobody.

    Fails closed: the restriction is lifted only when REVIEW.MANAGERS does not exist (an older setup) or is empty. Any other
    failure while reading it returns an empty set, so nobody can record the manager's decision, plus the error text to show.
    table_exists() -> bool; read_names() -> list of user names. Both may raise.
    """
    try:
        if not table_exists():
            return None, None
        names = [n.strip() for n in read_names() if isinstance(n, str) and n.strip()]
    except Exception as e:  # noqa: BLE001
        return frozenset(), str(e)[:200]
    return (frozenset(names) or None), None


def _affected(rows) -> int:
    """Row count from the result of an INSERT / UPDATE (the first value of the first row)."""
    try:
        return int(rows[0][0])
    except (TypeError, ValueError, IndexError):
        return 0


def record_decision(run, db: str, tx_id: str, reviewer: str, decision: str, out: Outcome, comment: str, expected_status: str) -> bool:
    """Record one decision and the new queue status. Returns False if the case changed meanwhile (nothing is recorded).

    run(sql, params=None) executes a statement and returns the result rows (``session.sql(...).collect()``).
    No explicit transaction is used: a Streamlit app in the container runtime shares ONE Snowflake session between all
    users, so BEGIN / ROLLBACK of one user would hit the statements of another. Every step is a single statement instead:

    1. conditional UPDATE of the queue row (``AND STATUS = expected_status``); one row must match, so a case that another
       reviewer moved since this screen read it is refused. This also guards a HOLD that changes no status.
    2. INSERT ... SELECT ... WHERE the number of non-HOLD decisions already in this round equals ``out.existing`` (0 for a
       first or second reviewer, 1 for the manager's slot of round 2): a round that was filled meanwhile is not recorded
       twice, even when the status did not change (for example IN_REVIEW after a HOLD). A HOLD is a state and is always
       recorded (it is ignored by REVIEW.LABELS).
    3. if the INSERT fails or inserts nothing, the status change of step 1 is undone (only while the row still has the
       status written in step 1).

    The reviewer is a bind variable (never CURRENT_USER(), which is the app owner). Statements of two users can still
    interleave between steps; the status guard and the slot check make a double record very unlikely, not impossible.
    """
    moved = _affected(
        run(
            f"UPDATE {db}.REVIEW.QUEUE SET STATUS = ? WHERE TX_ID = ? AND STATUS = ?",
            [out.status, tx_id, expected_status],
        )
    )
    if moved != 1:
        return False

    def undo():
        if out.status != expected_status:
            run(
                f"UPDATE {db}.REVIEW.QUEUE SET STATUS = ? WHERE TX_ID = ? AND STATUS = ?",
                [expected_status, tx_id, out.status],
            )

    try:
        if decision == "HOLD":
            inserted = _affected(
                run(
                    f"INSERT INTO {db}.REVIEW.DECISIONS (TX_ID, REVIEWER, DECISION, REVIEW_ROUND, COMMENT) VALUES (?, ?, ?, ?, ?)",
                    [tx_id, reviewer, decision, out.review_round, comment],
                )
            )
        else:
            inserted = _affected(
                run(
                    f"INSERT INTO {db}.REVIEW.DECISIONS (TX_ID, REVIEWER, DECISION, REVIEW_ROUND, COMMENT) "
                    "SELECT ?, ?, ?, ?, ? WHERE "
                    f"(SELECT COUNT(*) FROM {db}.REVIEW.DECISIONS WHERE TX_ID = ? AND REVIEW_ROUND = ? AND DECISION <> 'HOLD') = ?",
                    [tx_id, reviewer, decision, out.review_round, comment, tx_id, out.review_round, out.existing],
                )
            )
    except Exception:
        undo()
        raise
    if inserted != 1:
        undo()
        return False
    return True
