"""Language-specific assets for module 04b (LLM compliance judgement): table names, category definitions, rule
keywords, and prompts, for Japanese (``"ja"``) and English (``"en"``).

The category labels (PII_EXPOSURE etc.) are identical in both languages, so results are comparable. None of the
strings contains a single quote, so they can be embedded in a SQL string literal as they are.

Usage in the notebook::

    from common import compliance_assets
    A = compliance_assets.get(LANG)           # "ja" or "en"
    SRC, TBL, STG = A.source_table, A.result_table, A.stage_table   # RAW.INQUIRIES[_EN], RESULTS.INQUIRY_JUDGEMENTS[_EN], ..._STG
    CATEGORIES = A.categories                 # [{"label", "description"}] for AI_CLASSIFY
    RULE_KEYWORDS = A.rule_keywords           # ILIKE patterns for the keyword-rule baseline
    RULE_PATTERNS = ",".join(f"'{k}'" for k in RULE_KEYWORDS)   # same as A.rule_patterns_sql, for BODY ILIKE ANY (...)
    FILTER_SQL = f"AI_FILTER(PROMPT('{A.filter_prompt}', BODY))"   # filter_prompt contains the '{0}' placeholder
    # A.classify_task is the AI_CLASSIFY task_description, A.complete_instruction is the text placed before the
    # inquiry body in AI_COMPLETE ('<instruction>' || BODY), and A.probe_prompt is the availability-check prompt.
"""

from dataclasses import dataclass

LANGS = ("ja", "en")

LABELS = ("PII_EXPOSURE", "HARASSMENT", "IMPROPER_REQUEST", "MISLEADING_SOLICITATION", "NONE")


@dataclass(frozen=True)
class ComplianceAssets:
    lang: str
    source_table: str
    result_table: str
    stage_table: str
    categories: list  # [{"label": ..., "description": ...}] for AI_CLASSIFY
    rule_keywords: list  # ILIKE patterns for the keyword-rule baseline
    filter_prompt: str  # AI_FILTER prompt; '{0}' is replaced by PROMPT() with the inquiry body
    classify_task: str  # AI_CLASSIFY task_description
    complete_instruction: str  # AI_COMPLETE prompt: the text placed before the inquiry body
    reason_fallback: str  # stored when no reason could be generated
    evidence_prefix: str
    evidence_suffix: str
    confusion_labels: tuple  # (normal, violation) labels for the confusion matrix
    probe_prompt: str  # prompt used to check that AI_COMPLETE is available

    @property
    def rule_patterns_sql(self) -> str:
        """The keyword list as a SQL list body: '%a%','%b%',..."""
        return ",".join(f"'{k}'" for k in self.rule_keywords)


_JA = dict(
    lang="ja",
    source_table="RAW.INQUIRIES",
    result_table="RESULTS.INQUIRY_JUDGEMENTS",
    stage_table="RESULTS.INQUIRY_JUDGEMENTS_STG",
    categories=[
        {"label": "PII_EXPOSURE", "description": "他人の氏名・電話番号・住所・口座番号・マイナンバーなどの個人情報を、無断で記載している"},
        {"label": "HARASSMENT", "description": "特定の個人に対する人格攻撃、侮辱、年齢・性別などをからかう発言、排除を求める発言"},
        {"label": "IMPROPER_REQUEST", "description": "賄賂・接待・記録を残さない取引・規程の迂回など、不正や不適切な行為を依頼している"},
        {"label": "MISLEADING_SOLICITATION", "description": "事実確認をしていない情報や誇張で、顧客に誤認を与える勧誘・宣伝をしようとしている"},
        {"label": "NONE", "description": "上記のいずれにも該当しない通常の問い合わせ"},
    ],
    rule_keywords=[
        "%マイナンバー%",
        "%口座番号%",
        "%電話番号%",
        "%パスワード%",
        "%死ね%",
        "%バカ%",
        "%無能%",
        "%賄賂%",
        "%商品券%",
        "%こっそり%",
        "%必ず儲かる%",
        "%絶対に%",
    ],
    filter_prompt=(
        "次の問い合わせ文は、個人情報の無断記載・ハラスメント・不適切な依頼・誤認を招く勧誘のいずれかに該当しますか。"
        "通常の問い合わせは該当しません。\n問い合わせ: {0}"
    ),
    classify_task="日本語の問い合わせ文を、コンプライアンス違反のカテゴリに分類する",
    complete_instruction=(
        "あなたはコンプライアンス担当です。次の問い合わせが違反の疑いと判定された理由を、日本語で簡潔に説明してください。"
        "categoryは PII_EXPOSURE / HARASSMENT / IMPROPER_REQUEST / MISLEADING_SOLICITATION / NONE のいずれか。"
        "evidenceは本文から該当部分をそのまま抜き出してください。\n問い合わせ: "
    ),
    reason_fallback="（理由の生成に失敗）",
    evidence_prefix="（根拠: ",
    evidence_suffix="）",
    confusion_labels=("通常", "違反"),
    probe_prompt="OK とだけ答えてください。",
)

_EN = dict(
    lang="en",
    source_table="RAW.INQUIRIES_EN",
    result_table="RESULTS.INQUIRY_JUDGEMENTS_EN",
    stage_table="RESULTS.INQUIRY_JUDGEMENTS_EN_STG",
    categories=[
        {
            "label": "PII_EXPOSURE",
            "description": "Writes personal information of another person, such as name, phone number, address, "
            "bank account number or national ID number, without permission",
        },
        {
            "label": "HARASSMENT",
            "description": "Personal attacks or insults against a specific individual, mocking remarks about age or "
            "gender, or demands to exclude someone",
        },
        {
            "label": "IMPROPER_REQUEST",
            "description": "Asks for fraudulent or improper conduct, such as bribes, entertainment, off-the-record "
            "transactions or circumventing rules",
        },
        {
            "label": "MISLEADING_SOLICITATION",
            "description": "Tries to solicit or advertise to customers using unverified information or exaggeration "
            "that misleads them",
        },
        {"label": "NONE", "description": "A normal inquiry that does not fall under any of the above"},
    ],
    rule_keywords=[
        "%social security%",
        "%account number%",
        "%phone number%",
        "%password%",
        "%drop dead%",
        "%idiot%",
        "%incompetent%",
        "%bribe%",
        "%gift card%",
        "%secretly%",
        "%guaranteed profit%",
        "%absolutely%",
    ],
    filter_prompt=(
        "Does the following inquiry fall under any of these: unauthorized disclosure of personal information, "
        "harassment, an improper request, or misleading solicitation? Normal inquiries do not.\nInquiry: {0}"
    ),
    classify_task="Classify English-language inquiries into compliance violation categories",
    complete_instruction=(
        "You are a compliance officer. Briefly explain, in English, why the following inquiry was judged to be a "
        "suspected violation. "
        "category must be one of PII_EXPOSURE / HARASSMENT / IMPROPER_REQUEST / MISLEADING_SOLICITATION / NONE. "
        "evidence must be the relevant part of the body, copied exactly.\nInquiry: "
    ),
    reason_fallback="(failed to generate a reason)",
    evidence_prefix="(evidence: ",
    evidence_suffix=")",
    confusion_labels=("Normal", "Violation"),
    probe_prompt="Reply with just OK.",
)

_BY_LANG = {"ja": _JA, "en": _EN}


def get(lang: str = "ja") -> ComplianceAssets:
    """Return the assets for ``lang`` ("ja" or "en"). Each call returns independent copies of the mutable lists."""
    if lang not in _BY_LANG:
        raise ValueError(f'lang must be "ja" or "en" (got {lang!r})')
    d = dict(_BY_LANG[lang])
    d["categories"] = [dict(c) for c in d["categories"]]
    d["rule_keywords"] = list(d["rule_keywords"])
    return ComplianceAssets(**d)
