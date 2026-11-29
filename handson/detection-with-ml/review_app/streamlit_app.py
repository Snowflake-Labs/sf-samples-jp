"""Fraud detection review app (Streamlit in Snowflake).

Lists the candidates in REVIEW.QUEUE -> shows details (transaction, the customer's usual behavior, score)
-> generates a reason with AI_COMPLETE (on button click) -> records approve (FRAUD) / reject (LEGIT) / hold (HOLD)
in REVIEW.DECISIONS. The reviewer is CURRENT_USER().

The UI language (Japanese / English) is selected in the sidebar. The app is deployed together with review_rules.py
only, so it cannot import common/ and keeps its own text table (TEXT) below.
"""

import pandas as pd
import review_rules as rr
import streamlit as st

DB = "DETECTION_ML_STUDY"
LLM_MODEL = "llama3.1-8b"

LANG_OPTIONS = {"日本語": "ja", "English": "en"}

# UI text per language. Templates use str.format placeholders.
TEXT = {
    "ja": {
        "page_title": "不正検知レビュー",
        "title": "不正検知レビュー",
        "caption": "レビュアー: {user} / 候補は PRIORITY（不確実さ＋金額）の高い順",
        "filters": "フィルター",
        "band": "帯",
        "status": "状態",
        "limit": "表示件数",
        "reload": "再読み込み",
        "queue": "キュー（{n} 件）",
        "summary": "帯・状態別の件数",
        "select_one": "一覧から取引を1件選択してください。",
        "detail": "詳細: {tx_id}",
        "money": "{:,.0f} 円",
        "score": "スコア",
        "score_help": "モデル {version} / 帯 {band}",
        "amount": "金額",
        "amount_delta": "普段の {ratio:.1f} 倍",
        "time": "時刻",
        "hour": "{h} 時",
        "usage_24h": "直近24時間の利用",
        "times": "{n} 回",
        "usage_1h": "1時間: {n} 回",
        "tx_info": (
            "**加盟店カテゴリ**: {cat} / **チャネル**: {channel} / **利用国**: {country}"
            "（自国 {home}） / **新しいデバイス**: {device}"
            " / **会員区分**: {segment} / **普段の利用額**: {avg}"
        ),
        "yes": "はい",
        "no": "いいえ",
        "past": "**これまでの判定**",
        "reason_header": "**判定理由（AI）** — ボタンを押したときだけ生成します（コスト抑制）",
        "reason_button": "AI で理由を生成",
        "spinner": "生成中...",
        "prompt_head": (
            "あなたはカード会社の不正対策チームのアシスタントです。次の取引について、不正の疑いがある点と"
            "問題ない点を日本語で3行以内にまとめてください。断定せず、レビュアーが判断する材料を提示してください。\n"
        ),
        "prompt_body": (
            "金額 {amount}（顧客の普段の利用額の {ratio:.1f} 倍）、時刻 {hour} 時、"
            "加盟店カテゴリ {cat}、チャネル {channel}、利用国 {country}（自国 {home}）、"
            "新しいデバイス: {device}、直近1時間の利用 {c1h} 回、直近24時間 {c24h} 回、"
            "モデルのスコア {score:.5f}（0〜1）。"
        ),
        "decision_header": "**判定**",
        "decision": "判定",
        "decision_labels": {
            "FRAUD": "承認（不正と確定）",
            "LEGIT": "却下（正常）",
            "HOLD": "保留",
        },
        "comment": "コメント",
        "submit": "判定を記録",
        "recorded": "記録しました（ラウンド {round}、状態 {status}）。{extra}",
        "status_msg": {
            "IN_REVIEW": "別のレビュアーによる確認が必要です。",
            "ESCALATED": "判定が分かれました。上長の判断が必要です。",
        },
    },
    "en": {
        "page_title": "Fraud Detection Review",
        "title": "Fraud Detection Review",
        "caption": "Reviewer: {user} / Candidates are sorted by PRIORITY (uncertainty + amount), highest first",
        "filters": "Filters",
        "band": "Band",
        "status": "Status",
        "limit": "Rows to show",
        "reload": "Reload",
        "queue": "Queue ({n} items)",
        "summary": "Count by band and status",
        "select_one": "Select one transaction from the list.",
        "detail": "Details: {tx_id}",
        "money": "JPY {:,.0f}",
        "score": "Score",
        "score_help": "Model {version} / band {band}",
        "amount": "Amount",
        "amount_delta": "{ratio:.1f}x the usual",
        "time": "Time",
        "hour": "{h}:00",
        "usage_24h": "Usage in the last 24 hours",
        "times": "{n} times",
        "usage_1h": "1 hour: {n} times",
        "tx_info": (
            "**Merchant category**: {cat} / **Channel**: {channel} / **Country of use**: {country}"
            " (home country {home}) / **New device**: {device}"
            " / **Membership segment**: {segment} / **Usual spending**: {avg}"
        ),
        "yes": "Yes",
        "no": "No",
        "past": "**Previous decisions**",
        "reason_header": "**Reason (AI)** - generated only when you press the button (to limit cost)",
        "reason_button": "Generate a reason with AI",
        "spinner": "Generating...",
        "prompt_head": (
            "You are an assistant for the fraud prevention team of a card company. For the following transaction, "
            "summarize in English, in at most 3 lines, the points that look suspicious and the points that look fine. "
            "Do not draw a conclusion. Give the reviewer material to make the decision.\n"
        ),
        "prompt_body": (
            "Amount {amount} ({ratio:.1f} times the customer's usual spending), hour {hour}, "
            "merchant category {cat}, channel {channel}, country of use {country} (home country {home}), "
            "new device: {device}, usage in the last 1 hour {c1h}, in the last 24 hours {c24h}, "
            "model score {score:.5f} (0 to 1)."
        ),
        "decision_header": "**Decision**",
        "decision": "Decision",
        "decision_labels": {
            "FRAUD": "Confirm fraud",
            "LEGIT": "Mark legitimate",
            "HOLD": "Hold",
        },
        "comment": "Comment",
        "submit": "Record the decision",
        "recorded": "Recorded (round {round}, status {status}). {extra}",
        "status_msg": {
            "IN_REVIEW": "Confirmation by another reviewer is required.",
            "ESCALATED": "The decisions differ. A manager's decision is required.",
        },
    },
}


def _lang_from_state() -> str:
    # The selector below stores its value in session_state; read it before the page config is set.
    # On the first run, ?lang=en opens the app in English; otherwise the default is Japanese.
    # In Streamlit in Snowflake, the app URL must use ?streamlit-lang=en: Snowflake prefixes query-parameter keys
    # with "streamlit-" and st.query_params still sees the key "lang"
    # (https://docs.snowflake.com/en/developer-guide/streamlit/limitations).
    if "lang_choice" not in st.session_state:
        st.session_state["lang_choice"] = "English" if st.query_params.get("lang") == "en" else "日本語"
    return LANG_OPTIONS.get(st.session_state["lang_choice"], "ja")


st.set_page_config(page_title=TEXT[_lang_from_state()]["page_title"], layout="wide")
with st.sidebar:
    st.selectbox("Language / 言語", list(LANG_OPTIONS), key="lang_choice")
lang = _lang_from_state()
T = TEXT[lang]
session = st.connection("snowflake").session()


def q(sql: str, params=None) -> pd.DataFrame:
    return session.sql(sql, params=params).to_pandas()


@st.cache_data(ttl=20)
def load_queue(bands: tuple, statuses: tuple, limit: int) -> pd.DataFrame:
    bands = [x for x in bands if x in rr.ALLOWED_BANDS]
    statuses = [x for x in statuses if x in rr.ALLOWED_STATUSES]
    b = ",".join("?" for _ in bands) or "NULL"
    s = ",".join("?" for _ in statuses) or "NULL"
    return q(
        f"""
SELECT q.TX_ID, q.BAND, q.STATUS, ROUND(q.SCORE, 6) AS SCORE, ROUND(q.PRIORITY, 3) AS PRIORITY,
       t.AMOUNT, t.MERCHANT_CATEGORY, t.CHANNEL, t.TX_TS,
       (SELECT COUNT(*) FROM {DB}.REVIEW.DECISIONS d WHERE d.TX_ID = q.TX_ID) AS N_DECISIONS
FROM {DB}.REVIEW.QUEUE q JOIN {DB}.RAW.TRANSACTIONS t USING (TX_ID)
WHERE q.BAND IN ({b}) AND q.STATUS IN ({s})
ORDER BY q.PRIORITY DESC
LIMIT ?""",
        [*bands, *statuses, int(limit)],
    )


st.title(T["title"])
user = q("SELECT CURRENT_USER() AS U").U[0]
st.caption(T["caption"].format(user=user))

with st.sidebar:
    st.header(T["filters"])
    bands = st.multiselect(T["band"], list(rr.ALLOWED_BANDS), default=["MID"])
    statuses = st.multiselect(T["status"], list(rr.ALLOWED_STATUSES), default=["OPEN", "IN_REVIEW", "ESCALATED"])
    limit = st.slider(T["limit"], 10, 500, 100, step=10)
    if st.button(T["reload"]):
        st.cache_data.clear()

queue = load_queue(tuple(bands), tuple(statuses), limit)
summary = q(f"SELECT BAND, STATUS, COUNT(*) AS N FROM {DB}.REVIEW.QUEUE GROUP BY 1, 2 ORDER BY 1, 2")
c1, c2 = st.columns([3, 2])
with c1:
    st.subheader(T["queue"].format(n=len(queue)))
    ev = st.dataframe(
        queue,
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        use_container_width=True,
        height=300,
    )
with c2:
    st.subheader(T["summary"])
    st.dataframe(summary, hide_index=True, use_container_width=True, height=300)

rows = ev.selection.rows if ev and ev.selection else []
if not rows:
    st.info(T["select_one"])
    st.stop()

tx_id = queue.iloc[rows[0]].TX_ID
st.divider()
st.subheader(T["detail"].format(tx_id=tx_id))
d = q(
    f"""
SELECT t.TX_ID, t.TX_TS, t.AMOUNT, t.MERCHANT_CATEGORY, t.CHANNEL, t.TX_COUNTRY, t.DEVICE_NEW,
       c.HOME_COUNTRY, c.SEGMENT, c.AVG_AMOUNT, c.SIGNUP_DATE,
       f.AMOUNT_RATIO, f.HOUR, f.CNT_1H, f.CNT_24H, f.SUM_24H, q.SCORE, q.BAND, q.MODEL_VERSION
FROM {DB}.RAW.TRANSACTIONS t
JOIN {DB}.RAW.CUSTOMERS c USING (CUSTOMER_ID)
JOIN {DB}.FEATURES.TX_FEATURES f USING (TX_ID)
JOIN {DB}.REVIEW.QUEUE q USING (TX_ID)
WHERE t.TX_ID = ?""",
    [tx_id],
).iloc[0]

m1, m2, m3, m4 = st.columns(4)
m1.metric(T["score"], f"{d.SCORE:.5f}", help=T["score_help"].format(version=d.MODEL_VERSION, band=d.BAND))
m2.metric(T["amount"], T["money"].format(d.AMOUNT), T["amount_delta"].format(ratio=d.AMOUNT_RATIO))
m3.metric(T["time"], T["hour"].format(h=int(d.HOUR)), help=str(d.TX_TS))
m4.metric(T["usage_24h"], T["times"].format(n=int(d.CNT_24H)), T["usage_1h"].format(n=int(d.CNT_1H)))
st.write(
    T["tx_info"].format(
        cat=d.MERCHANT_CATEGORY,
        channel=d.CHANNEL,
        country=d.TX_COUNTRY,
        home=d.HOME_COUNTRY,
        device=T["yes"] if d.DEVICE_NEW else T["no"],
        segment=d.SEGMENT,
        avg=T["money"].format(d.AVG_AMOUNT),
    )
)

past = q(
    f"""SELECT DECISION, REVIEWER, REVIEW_ROUND, COMMENT, DECIDED_AT
FROM {DB}.REVIEW.DECISIONS WHERE TX_ID = ? ORDER BY DECIDED_AT""",
    [tx_id],
)
if len(past):
    st.write(T["past"])
    st.dataframe(past, hide_index=True, use_container_width=True)

st.write(T["reason_header"])
key = f"reason_{lang}_{tx_id}"
if st.button(T["reason_button"], key=f"btn_{tx_id}"):
    prompt = T["prompt_head"] + T["prompt_body"].format(
        amount=T["money"].format(d.AMOUNT),
        ratio=d.AMOUNT_RATIO,
        hour=int(d.HOUR),
        cat=d.MERCHANT_CATEGORY,
        channel=d.CHANNEL,
        country=d.TX_COUNTRY,
        home=d.HOME_COUNTRY,
        device=T["yes"] if d.DEVICE_NEW else T["no"],
        c1h=int(d.CNT_1H),
        c24h=int(d.CNT_24H),
        score=d.SCORE,
    )
    with st.spinner(T["spinner"]):
        st.session_state[key] = q("SELECT AI_COMPLETE(?, ?) AS R", [LLM_MODEL, prompt]).R[0].strip().strip('"')
if key in st.session_state:
    st.info(st.session_state[key])

st.write(T["decision_header"])
with st.form(f"form_{tx_id}", clear_on_submit=True):
    decision = st.radio(
        T["decision"],
        ["FRAUD", "LEGIT", "HOLD"],
        horizontal=True,
        format_func=lambda x: T["decision_labels"][x],
    )
    comment = st.text_input(T["comment"])
    submitted = st.form_submit_button(T["submit"])
if submitted:
    # Re-read the latest history right before recording (another reviewer may have decided while this page was open)
    fresh = q(
        f"SELECT REVIEWER, DECISION, REVIEW_ROUND FROM {DB}.REVIEW.DECISIONS WHERE TX_ID = ?",
        [tx_id],
    )
    out = rr.evaluate(list(fresh.itertuples(index=False, name=None)), user, decision, d.BAND, float(d.SCORE), lang=lang)
    if not out.ok:
        st.error(out.message)
        st.stop()
    session.sql(
        f"INSERT INTO {DB}.REVIEW.DECISIONS (TX_ID, REVIEWER, DECISION, REVIEW_ROUND, COMMENT) "
        "SELECT ?, CURRENT_USER(), ?, ?, ?",
        params=[tx_id, decision, out.review_round, comment],
    ).collect()
    session.sql(f"UPDATE {DB}.REVIEW.QUEUE SET STATUS = ? WHERE TX_ID = ?", params=[out.status, tx_id]).collect()
    st.cache_data.clear()
    st.success(
        T["recorded"].format(round=out.review_round, status=out.status, extra=T["status_msg"].get(out.status, ""))
    )
