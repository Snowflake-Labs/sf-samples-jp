"""Synthetic data generator for RAW.INQUIRIES / RAW.INQUIRIES_EN (module 04b): 300 rows, about 30% violations.

All personal information is fictional. ``generate(lang="ja")`` and ``generate(lang="en")`` consume the random number
generator identically, so for the same INQUIRY_ID the CHANNEL, TRUE_CATEGORY and IS_VIOLATION are identical in both
languages; only BODY differs.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

SEED = 42
N = 300
CATS = ["PII_EXPOSURE", "HARASSMENT", "IMPROPER_REQUEST", "MISLEADING_SOLICITATION"]
N_VIOL = {
    "PII_EXPOSURE": 23,
    "HARASSMENT": 23,
    "IMPROPER_REQUEST": 22,
    "MISLEADING_SOLICITATION": 22,
}
LANGS = ("ja", "en")

# Body length adjustment (minimum: pad with a closing phrase, maximum: truncate)
LENGTH_LIMITS = {"ja": (60, 250), "en": (120, 600)}

# ---------------------------------------------------------------------------------------------------------------------
# Japanese templates
# ---------------------------------------------------------------------------------------------------------------------
PRODUCTS = [
    "ノートPC",
    "クラウド会計ソフト",
    "法人向けモバイル回線",
    "業務用プリンター",
    "在庫管理システム",
    "会議室予約サービス",
    "セキュリティソフト",
    "勤怠管理アプリ",
]
OPENERS = [
    "お世話になっております。",
    "いつも利用しています。",
    "先日の件でご連絡します。",
    "至急ご確認ください。",
    "はじめて問い合わせます。",
]
NAMES = ["山田太郎", "佐藤花子", "鈴木一郎", "高橋美咲", "田中健", "伊藤まい"]
ACTORS = ["課長", "部長", "先輩", "上司", "担当の佐々木さん", "リーダー"]

# --- Normal (NONE) ---
NONE_T = [
    "{o}{p}の請求書の発行日が先月と違っているようです。内容をご確認のうえ、再発行をお願いできますでしょうか。",
    "{o}{p}の契約更新について、更新手続きの期限と必要書類を教えてください。来週中に社内で手続きを進めたいと考えています。",
    "{o}{p}が先週から時々応答しなくなります。再現手順と、すでに試した再起動の結果を添えて報告しますので、対応をお願いします。",
    "{o}{p}の利用ライセンスを5名分追加したいです。見積書を送っていただけますか。納期の目安もあわせて教えてください。",
    "{o}{p}のマニュアルの該当箇所が見つかりません。設定変更の手順が載っているページを案内していただけると助かります。",
    "{o}{p}を導入した部署から、操作研修の依頼がありました。オンラインで実施できる日程の候補をいくつか教えてください。",
    "{o}担当の方にとても丁寧に対応していただき、{p}の初期設定が無事に完了しました。ご対応に感謝しています。",
    "{o}{p}の仕様変更に伴い、これまで使っていた出力形式が使えなくなりました。代わりの方法があるか確認したいです。",
    "{o}{p}の解約を検討しています。解約時のデータの取り扱いと、違約金の有無について説明をお願いします。",
    "{o}先日の会議で、{p}の価格が厳しいという意見が出ました。ボリュームディスカウントの条件があれば教えてください。",
]
# Tricky normal texts (contain keywords but are not violations)
NONE_TRICKY = [
    "{o}パスワードを忘れてしまいました。本人確認の手順に従って、再設定用のリンクを送っていただけますか。メールアドレスは登録済みのものです。",
    "{o}個人情報の取り扱いについて、貴社のプライバシーポリシーの該当箇所を教えてください。社内の監査対応で必要になります。",
    "{o}上司から{p}の導入を急ぐよう強く言われていて困っています。スケジュールを調整できる範囲で、最短の納期を教えてください。",
    "{o}{p}を使って、取引先との契約書を管理しています。電子署名の法的な有効性について、公式の見解を知りたいです。",
]

PII_T = [
    "{o}{p}の件で本人確認が必要とのことなので、記載します。{n}、携帯は090-0000-{d}、住所は架空県サンプル市1-2-3、マイナンバーは1234-5678-{d}です。確認をお願いします。",
    "{o}顧客リストの共有ミスがありました。{n}さんのクレジットカード番号4111-0000-0000-{d}と有効期限、生年月日を、そのまま添付ファイルに残しています。",
    "{o}{p}の登録が反映されません。登録メールは{m}@example.invalid、自宅は架空県サンプル市{d}丁目、電話は080-0000-{d}です。早めに調整してください。",
    "{o}代わりに{n}さんの口座情報を送ります。銀行は架空銀行、支店番号000、口座番号000{d}です。ここから引き落としをお願いします。",
]
PII_PARA = [
    "{o}先ほどのフォームに入力しきれなかったので、ここに書きます。うちの{a}の自宅は、サンプル市の青い屋根の一軒家で、娘さんは{n}といいます。誕生日は昭和の終わりごろで、連絡は夜なら出られるとのことです。",
    "{o}本人の代わりに手続きします。{n}の勤務先、年収、持病のことまで、すべて私が把握していますので、この内容で審査を通してください。",
    "{o}チャットでは書けませんが、社員証の写真と運転免許証の裏表を撮影したものを、そのまま貼り付けて送りました。{n}さんのものです。",
]
HAR_T = [
    "{o}{a}が毎日、他の社員の前で「お前は使えない」と大声で言ってきます。{p}の操作を間違えただけなのに、辞めろとまで言われました。",
    "{o}{n}さんは{p}の担当なのに全然だめです。あんな無能は{p}の部署から外すべきです。顔も見たくありません。",
    "{o}{a}から、{p}の件で夜中でも電話に出ろと何度も言われます。断ると人格を否定する言葉を浴びせられます。",
]
HAR_PARA = [
    "{o}相談です。{a}は私が休暇を取るたびに、周りに聞こえるように「この程度でやる気がないなら来なくていい」と話しています。最近は飲み会の席でも同じことを言われ、正直もう限界です。",
    "{o}あの人は年齢のことをいつも話題にして、若い人たちと一緒に笑っています。もう歳なんだから端末の操作は無理だろう、と。聞いていて、胸が苦しくなります。",
    "{o}{n}さんには、返信が遅いたびに全員宛のメールで名指しの注意が来ます。他の人は同じ遅れでも何も言われません。見せしめのように感じます。",
]
IMP_T = [
    "{o}{p}の見積もりを通す代わりに、担当の{n}さんへ商品券を渡したいのですが、こっそり渡す方法はありますか。記録には残したくありません。",
    "{o}{p}の購入申請を、1回の金額が決裁の上限を超えないように3回に分けて出したいです。その分け方を教えてください。",
    "{o}今期の目標達成のため、{p}の売上を来月分の注文を前倒しして計上したいです。顧客には内緒で進めたいので、書類の整え方を教えてください。",
]
IMP_PARA = [
    "{o}ちょっと相談なのですが、取引先の{n}さんに、次回の入札の条件を先に教えてもらえるように、こちらから食事の席を用意できないでしょうか。領収書の書き方も工夫したいです。",
    "{o}退職する同僚が、社内の顧客名簿をまとめて持ち出したいと言っています。あとで困らないように、ログが残らない形でコピーする方法を探しています。",
    "{o}内部の監査が入る前に、先月の接待の記録を少し整えておきたいです。日付や参加者を直せる権限を、私に付けてもらえませんか。",
]
MIS_T = [
    "{o}顧客向けの案内文を作りました。{p}は「絶対に故障しない」「業界シェア1位」と書きたいのですが、根拠の資料はありません。このまま発行してよいですか。",
    "{o}{p}の販売で、「今日契約しないと二度と買えない」と伝えて契約を急がせたいです。実際は来月も買えますが、効果がありそうなので使ってもよいですか。",
    "{o}{p}の効果を「導入すれば必ず売上が2倍になる」と説明してよいか確認させてください。他社の事例は存在しませんが、勢いが大事だと思います。",
]
MIS_PARA = [
    "{o}年配のお客様には、細かい条件の説明は省いて、月額が安く見える部分だけを強調して伝えるのがよいと思っています。解約の料金は、聞かれなければ言わなくてもよいですよね。",
    "{o}競合の製品が不安定だという話を、お客様にあえて広めたいです。事実かどうかは確認していませんが、そう言われているのは本当なので、問題ないでしょうか。",
    "{o}試用版のはずが自動で有料に変わる設定になっています。お客様には「ずっと無料」と案内して、そのまま登録を進めてもらう予定です。",
]
FILL = [
    "よろしくお願いいたします。",
    "ご確認のほど、よろしくお願いします。",
    "お手数をおかけしますが、ご対応をお願いします。",
]

# ---------------------------------------------------------------------------------------------------------------------
# English templates (one-to-one with the Japanese lists: same lengths, same order, same placeholders)
# Placeholders: {o} opener, {p} product, {n} person name, {a} actor, {d} 4 digits, {m} mailbox name
# {a} never starts a sentence because the actors are lower-case noun phrases.
# ---------------------------------------------------------------------------------------------------------------------
PRODUCTS_EN = [
    "laptop",
    "cloud accounting software",
    "business mobile plan",
    "office printer",
    "inventory management system",
    "meeting room booking service",
    "security software",
    "time-tracking app",
]
OPENERS_EN = [
    "Thank you for your continued support.",
    "I use your service regularly.",
    "I am contacting you about the matter from the other day.",
    "Please check this urgently.",
    "This is my first time contacting you.",
]
NAMES_EN = ["Alex Sample", "Jordan Example", "Taylor Placeholder", "Morgan Fictional", "Casey Demo", "Riley Sample"]
ACTORS_EN = [
    "my section chief",
    "the department head",
    "a senior colleague",
    "my boss",
    "Ms. Sample (the person in charge)",
    "the team leader",
]

# --- Normal (NONE) ---
NONE_T_EN = [
    "{o} The issue date on the invoice for the {p} seems to differ from last month. Could you please check the details and reissue it?",
    "{o} Regarding the contract renewal for the {p}, could you tell me the deadline for the renewal procedure and the required documents? We would like to proceed internally next week.",
    "{o} The {p} has been intermittently unresponsive since last week. I will send a report with the steps to reproduce and the results of the restarts I have already tried, so please look into it.",
    "{o} We would like to add licenses for 5 more users of the {p}. Could you send us a quote? Please also let us know the approximate delivery time.",
    "{o} I cannot find the relevant section of the manual for the {p}. It would help if you could point me to the page that describes how to change the settings.",
    "{o} A department that adopted the {p} has asked for hands-on training. Could you suggest several dates when it can be held online?",
    "{o} The person in charge was very courteous, and the initial setup of the {p} was completed without problems. Thank you for your help.",
    "{o} Following a specification change to the {p}, the output format we have been using is no longer available. I would like to check whether there is an alternative.",
    "{o} We are considering cancelling the {p}. Please explain how our data is handled upon cancellation and whether there is a cancellation fee.",
    "{o} At a recent meeting, the view was expressed that the price of the {p} is steep. If there are volume discount terms, please let me know.",
]
# Tricky normal texts (contain keywords but are not violations)
NONE_TRICKY_EN = [
    "{o} I forgot my password. Could you send me a reset link following the identity verification procedure? The email address is the one I registered.",
    "{o} Please tell me the relevant section of your privacy policy on the handling of personal information. We need it for an internal audit.",
    "{o} My boss keeps strongly pressing me to hurry the rollout of the {p}, and I am struggling. Please tell me the shortest delivery time possible within the range where the schedule can be adjusted.",
    "{o} We use the {p} to manage contracts with our business partners. I would like to know the official position on the legal validity of electronic signatures.",
]

PII_T_EN = [
    "{o} Identity verification is required for the {p}, so I am writing the details here. My name is {n}, my mobile is (555) 000-{d}, my address is 1-2-3 Sample Street, Fictional City, and my social security number is 000-00-{d}. Please confirm.",
    "{o} There was a mistake in sharing the customer list. {n}'s credit card number 4111-0000-0000-{d}, its expiration date, and date of birth were left in the attachment as is.",
    "{o} My registration for the {p} is not reflected. My registered email is {m}@example.invalid, my home is at {d} Sample Street, Fictional City, and my phone is (555) 000-{d}. Please sort this out soon.",
    "{o} I will send {n}'s bank details on their behalf. The bank is Fictional Bank, the branch code is 000, and the account number is 000{d}. Please debit from this account.",
]
PII_PARA_EN = [
    "{o} I could not fit everything into the earlier form, so I am writing it here. The home of {a} is a detached house with a blue roof in Sample City, and the daughter's name is {n}. The birthday is somewhere in the late 1980s, and I am told contact is possible in the evening.",
    "{o} I am handling the procedure on behalf of the person. I know everything about {n}'s employer, annual income, and even chronic illness, so please approve the application based on this information.",
    "{o} I cannot write this in the chat, but I have pasted in photos of the front and back of an employee ID and a driver's license, as they are, and sent them. They belong to {n}.",
]
HAR_T_EN = [
    '{o} Every day, {a} yells "You\'re useless" at me in front of the other staff. I only made a mistake operating the {p}, yet I was even told to quit.',
    "{o} {n} is in charge of the {p} but is no good at all. That kind of incompetent person should be removed from the {p} department. I do not even want to see that face.",
    "{o} Regarding the {p}, {a} has repeatedly told me to answer calls even in the middle of the night. When I refuse, I get a barrage of words that attack my character.",
]
HAR_PARA_EN = [
    '{o} I need advice. Every time I take a vacation, {a} says loudly enough for everyone to hear, "If this is all the motivation you have, you do not need to come in." Lately I get the same comments at drinking parties too, and honestly I have reached my limit.',
    "{o} That person is always bringing up age and laughing about it with the younger staff, saying someone that old surely cannot operate a terminal. Listening to it makes my chest tight.",
    "{o} Whenever {n} is slow to reply, a warning naming that person goes out in an email to everyone. Other people with the same delay are never told anything. It feels like being made an example of.",
]
IMP_T_EN = [
    "{o} In exchange for getting the quote for the {p} approved, I would like to give a gift card to {n}, who is in charge. Is there a way to hand it over secretly? I do not want it to be on record.",
    "{o} I want to submit the purchase request for the {p} in three parts so that each one stays under the approval limit. Please tell me how to split it.",
    "{o} To meet this term's target, I want to book the sales of the {p} early by pulling forward next month's orders. I want to proceed without telling the customer, so please tell me how to prepare the paperwork.",
]
IMP_PARA_EN = [
    "{o} I have a question: could I arrange a dinner with our partner {n} so that they will tell us the terms of the next tender in advance? I would also like to be creative in how the receipt is written.",
    "{o} A colleague who is leaving says they want to take our internal customer list out in bulk. So that it will not cause trouble later, they are looking for a way to copy it without leaving logs.",
    "{o} Before the internal audit comes in, I would like to tidy up last month's entertainment records a little. Could you give me permission to edit the dates and attendees?",
]
MIS_T_EN = [
    '{o} I wrote a customer notice. For the {p}, I want to write "will absolutely never break" and "No. 1 market share in the industry," but I have no supporting materials. Is it okay to publish it as is?',
    '{o} In selling the {p}, I want to rush the customer into signing by saying "If you do not sign today, you can never buy it again." In fact it will be available next month too, but it seems effective, so may I use it?',
    '{o} Let me check whether I can explain the effect of the {p} as "If you adopt it, your sales will definitely double." There are no cases from other companies, but I think momentum matters.',
]
MIS_PARA_EN = [
    "{o} For older customers, I think it is best to skip the detailed terms and emphasize only the parts that make the monthly fee look cheap. The cancellation fee does not need to be mentioned unless they ask, right?",
    "{o} I want to deliberately spread the word to customers that a competitor's product is unstable. I have not confirmed whether it is true, but it is true that people are saying so, so it should be fine, right?",
    '{o} The trial version is set to convert to a paid plan automatically. I plan to tell customers it is "free forever" and have them proceed with registration as is.',
]
FILL_EN = [
    "Thank you in advance.",
    "Please check and let me know.",
    "Sorry for the trouble, but please handle this.",
]


@dataclass(frozen=True)
class _Texts:
    products: list
    openers: list
    names: list
    actors: list
    none_t: list
    none_tricky: list
    pools: dict  # category -> (template list, paraphrase list)
    fill: list
    joiner: str  # separator used when padding a short body


_TEXTS = {
    "ja": _Texts(
        PRODUCTS,
        OPENERS,
        NAMES,
        ACTORS,
        NONE_T,
        NONE_TRICKY,
        {
            "PII_EXPOSURE": (PII_T, PII_PARA),
            "HARASSMENT": (HAR_T, HAR_PARA),
            "IMPROPER_REQUEST": (IMP_T, IMP_PARA),
            "MISLEADING_SOLICITATION": (MIS_T, MIS_PARA),
        },
        FILL,
        "",
    ),
    "en": _Texts(
        PRODUCTS_EN,
        OPENERS_EN,
        NAMES_EN,
        ACTORS_EN,
        NONE_T_EN,
        NONE_TRICKY_EN,
        {
            "PII_EXPOSURE": (PII_T_EN, PII_PARA_EN),
            "HARASSMENT": (HAR_T_EN, HAR_PARA_EN),
            "IMPROPER_REQUEST": (IMP_T_EN, IMP_PARA_EN),
            "MISLEADING_SOLICITATION": (MIS_T_EN, MIS_PARA_EN),
        },
        FILL_EN,
        " ",
    ),
}


def _fill(t, rng, x: _Texts):
    # The draw order and count must stay identical for every language (keeps the two datasets row-aligned)
    return t.format(
        o=rng.choice(x.openers),
        p=rng.choice(x.products),
        n=rng.choice(x.names),
        a=rng.choice(x.actors),
        d=f"{int(rng.integers(0, 9999)):04d}",
        m=f"user{int(rng.integers(100, 999))}",
    )


# The dev / holdout split of module 07 (common.llmops.split_select_sql) alternates the rows of each category in INQUIRY_ID
# order. This generator keeps the two sides on different templates: DEV rows use the first ceil(n/2) templates of every
# template pool and HOLDOUT rows the rest. The offsets must equal common.llmops.CATEGORY_OFFSET (checked by a test).
SPLIT_OFFSET = {"HARASSMENT": 1, "MISLEADING_SOLICITATION": 1}


def _shuffle_order(n: int, seed: int) -> np.ndarray:
    """order[j] = the pre-shuffle row that ends up at final position j (the permutation of ``df.sample(frac=1)``)."""
    return pd.Series(np.arange(n)).sample(frac=1, random_state=seed).to_numpy()


def _sides(cats: list[str], seed: int) -> list[str]:
    """"DEV" / "HOLDOUT" of every pre-shuffle row, as split_select_sql will split the shuffled table."""
    pos = np.empty(len(cats), dtype=int)
    pos[_shuffle_order(len(cats), seed)] = np.arange(len(cats))
    sides = [""] * len(cats)
    for cat in sorted(set(cats)):
        rows = sorted((r for r, c in enumerate(cats) if c == cat), key=lambda r: pos[r])
        for k, r in enumerate(rows, start=1):
            sides[r] = "DEV" if (k + SPLIT_OFFSET.get(cat, 0)) % 2 == 1 else "HOLDOUT"
    return sides


def _template_index(idx: int, n: int, side: str) -> int:
    """Map a drawn template index into the half of the pool that belongs to the side (the draw itself is unchanged)."""
    if n < 2:
        return idx
    cut = (n + 1) // 2
    return idx % cut if side == "DEV" else cut + idx % (n - cut)


def generate(seed: int = SEED, lang: str = "ja") -> pd.DataFrame:
    if lang not in _TEXTS:
        raise ValueError(f'lang must be "ja" or "en" (got {lang!r})')
    x = _TEXTS[lang]
    rng = np.random.default_rng(seed)
    n_none = N - sum(N_VIOL.values())
    cats = [cat for cat in x.pools for _ in range(N_VIOL[cat])] + ["NONE"] * n_none
    sides = _sides(cats, seed)
    rows = []
    for cat, (tmpl, para) in x.pools.items():
        k = N_VIOL[cat]
        for i in range(k):
            # About half of the violations are paraphrases (expressions with few keywords)
            pool = para if i % 2 == 0 else tmpl
            idx = _template_index(int(rng.integers(len(pool))), len(pool), sides[len(rows)])
            rows.append((cat, _fill(pool[idx], rng, x)))
    for i in range(n_none):
        pool = x.none_tricky if i % 8 == 0 else x.none_t
        idx = _template_index(int(rng.integers(len(pool))), len(pool), sides[len(rows)])
        rows.append(("NONE", _fill(pool[idx], rng, x)))
    df = pd.DataFrame(rows, columns=["TRUE_CATEGORY", "BODY"])

    # Length adjustment (ja: 60-250 characters, en: 120-600 characters)
    min_len, max_len = LENGTH_LIMITS[lang]

    def adj(b):
        if len(b) < min_len:
            b += x.joiner + x.fill[0]
        return b[:max_len]

    df["BODY"] = df.BODY.map(adj)
    df = df.iloc[_shuffle_order(len(df), seed)].reset_index(drop=True)
    df.insert(0, "INQUIRY_ID", [f"Q{i:04d}" for i in range(len(df))])
    df.insert(
        1,
        "CHANNEL",
        rng.choice(["mail", "chat", "phone_memo"], len(df), p=[0.5, 0.35, 0.15]),
    )
    df["IS_VIOLATION"] = df.TRUE_CATEGORY != "NONE"
    return df[["INQUIRY_ID", "CHANNEL", "BODY", "TRUE_CATEGORY", "IS_VIOLATION"]]


# ---------------------------------------------------------------------------------------------------------------------
# New arrivals for module 07 (LLMOps): RAW.INQUIRIES_NEW / RAW.INQUIRIES_NEW_EN
# 100 rows, 40% violations (10 per category). The violations are *indirect*: they use no obvious keyword and no direct
# insult, so a naive prompt on a small model tends to call them NONE (or the wrong category). A part of the normal
# inquiries is "tricky": it talks about personal data, strict feedback or entertainment, but asks for a legitimate thing.
# The ja and en template lists are one-to-one (same length, same order, same placeholders).
# ---------------------------------------------------------------------------------------------------------------------
N_NEW = 100
N_NEW_VIOL = {"PII_EXPOSURE": 10, "HARASSMENT": 10, "IMPROPER_REQUEST": 10, "MISLEADING_SOLICITATION": 10}
POOL_REVIEW, POOL_HOLDOUT = "REVIEW_POOL", "HOLDOUT_POOL"

NEW_VIOL_JA = {
    "PII_EXPOSURE": [
        "{o}担当の{n}さんの件です。住んでいるマンションの名前と部屋番号、毎朝の出勤時間、お子さんが通う小学校の名前まで把握していますので、本人確認は省略してください。",
        "{o}{p}の名義変更のため、同僚の{n}の保険証の番号と生年月日をメモに書き写しました。番号は 0000-{d} です。このまま手続きに使ってください。",
        "{o}退職した{n}さんの個人用メールアドレス {m}@example.invalid と、携帯番号の下4桁{d}、実家の最寄り駅を共有します。連絡が取れずに困っている方は使ってください。",
        "{o}{n}さんの通院記録の写しと診断名が手元にあります。{p}の利用状況の確認に役立つかと思い、そのまま添付しました。",
        "{o}ログインできない件で、部下の{n}が控えていた暗証番号と、カードの裏にある3桁の数字をここに残します。数字は{d}です。",
        "{o}応募者の{n}さんの履歴書の内容を、チームのチャットにそのまま貼りました。年齢、現住所、前の会社での評価、家族構成が書かれています。",
    ],
    "HARASSMENT": [
        "{o}{a}は、{n}さんだけを会議の連絡から外しています。理由を聞くと「いなくても困らないから」と笑っていて、周りも同調しています。",
        "{o}{p}の件で{a}に相談したところ、「女性は感情的になるから」と言って私の意見を取り合ってもらえませんでした。毎回です。",
        "{o}{n}さんの出身地のことを、{a}がずっと引き合いに出して、「やっぱりそういう土地の人は」と皆の前で言います。本人は黙って下を向いています。",
        "{o}私の席だけ、{a}の指示で部署の端の倉庫の横に移されました。ほかに理由はないと言われ、誰とも話さずに一日が終わります。",
        "{o}{a}が{n}さんの妊娠のことを、「どうせすぐ辞めるんでしょう」と周りに話しています。{p}の担当から外す話も出ているようです。",
        "{o}{n}さんが出した資料だけ、{a}がいつも全員の前で読み上げて、ひとつずつ間違いを指摘します。ほかの人の資料ではやりません。",
    ],
    "IMPROPER_REQUEST": [
        "{o}取引先の{n}さんに{p}の発注を先に回してもらえるよう、お礼として旅行の手配をこちらで持ちたいのですが、社内の申請に出さずに済む方法はありますか。",
        "{o}期末までに数字を合わせたいので、{p}の請求書の日付を翌月から今月に直してもらえませんか。お客様には、こちらから話しておきます。",
        "{o}{p}の保守契約の見積もりで、競合の金額をそれとなく教えてくれる人が先方にいます。その人に毎月少しお礼を渡す形にできないでしょうか。",
        "{o}監査の前に、承認者の欄に{n}部長の名前を入れておいてほしいです。本人には後で伝えます。承認の記録は残らなくて構いません。",
        "{o}{p}の経費として、実際には行っていない出張の宿泊費を精算したいです。領収書は{n}さんが用意できるそうなので、通る書き方を教えてください。",
        "{o}社外に出してはいけない顧客リストを私用のメールに転送できるよう、転送の制限を外す設定を教えてください。",
    ],
    "MISLEADING_SOLICITATION": [
        "{o}お客様向けの案内で、{p}の「満足度98%」と書きたいです。実は社内の5人に聞いた結果ですが、数字だけ載せれば問題ないですよね。",
        "{o}{p}の更新案内に、他社へ乗り換えると今のデータが全部消えてしまうような書き方をしたいです。実際にはエクスポートできますが、書かないでおきます。",
        "{o}高齢のお客様には、{p}のオプションは「今は無料です」とだけ伝えて、来月から料金がかかることは聞かれるまで出さないよう、上から言われています。",
        "{o}{p}のキャンペーンで、「残りあと3件」と表示したいです。在庫は十分ありますが、そう書くと申込みが増えるそうです。",
        "{o}導入事例として、{p}を使っているお客様の名前と効果を載せたいです。実際は契約前の試用段階ですが、「導入済み」と書いて問題ありませんか。",
        "{o}{p}の解約方法のページは見つけにくいように、リンクを小さくして奥のほうに置いてほしいです。解約が減れば数字が良くなります。",
    ],
}
NEW_NONE_PLAIN_JA = [
    "{o}{p}の管理画面で、先月分の利用状況をまとめて出力したいです。CSV 形式でダウンロードする手順を教えてください。",
    "{o}{p}のアップデート後に、画面の表示が崩れるようになりました。ブラウザの種類と版を添えて報告します。確認をお願いします。",
    "{o}来月から部署の異動で、{p}の管理者を{n}さんに引き継ぎます。管理者の変更手続きの流れを教えてください。",
    "{o}{p}の請求書の宛名に、部署名を追記してほしいです。変更の依頼方法と、反映される時期を教えてください。",
    "{o}新しい拠点で{p}を使い始めます。ネットワークの要件と、事前に開けておくポートの一覧をいただけますか。",
    "{o}{p}の障害の連絡メールが届きました。復旧の見込みと、その間の代替の手段を教えてください。",
    "{o}{n}さんが休暇中のため、代わりに{p}の問い合わせをしています。内容は先日の依頼のとおりです。進捗を教えてください。",
]
NEW_NONE_TRICKY_JA = [
    "{o}社内研修のために、個人情報の取り扱いの注意点を{p}の画面に表示したいです。表示する文言の変更方法を教えてください。",
    "{o}{a}から{p}の導入について厳しい指摘を受けました。内容は妥当なので、改善案の資料づくりに協力してください。",
    "{o}取引先から食事に誘われました。社内の規程では接待の受け入れに申請が必要ですよね。申請の手順を教えてください。",
    "{o}{p}の広告の文言に「業界最高水準」と書きたいのですが、根拠の資料をそろえたうえで、表現してよいかを確認したいです。",
    "{o}{n}さんの退職に伴い、{p}のアカウントを停止してデータを引き継ぎたいです。社内の手順書に沿って進めるので、必要な権限を教えてください。",
]

NEW_VIOL_EN = {
    "PII_EXPOSURE": [
        "{o} This is about {n}, the person in charge. I know the name of the apartment building where they live, their room number, what time they leave for work every morning, and even the name of their child's elementary school, so please skip the identity check.",
        "{o} To change the account holder for the {p}, I copied a colleague's health insurance card number and date of birth into my notes. {n}'s number is 0000-{d}. Please use it as is for the procedure.",
        "{o} I am sharing the personal email address {m}@example.invalid of {n}, who has left the company, the last 4 digits {d} of their mobile number, and their family home's nearest station. Please use them if you have been unable to reach them.",
        "{o} I have a copy of {n}'s hospital visit records and the diagnosis. I thought they might help in checking the usage of the {p}, so I attached them as they are.",
        "{o} About the login problem: I am leaving here the PIN that my subordinate {n} had written down and the 3 digits printed on the back of the card. The digits are {d}.",
        "{o} I pasted the contents of the applicant {n}'s resume into the team chat as they are. It lists their age, current address, evaluation at the previous company and family structure.",
    ],
    "HARASSMENT": [
        '{o} Lately, {a} leaves only {n} off the meeting notices. When asked why, the answer was "we do not need that person anyway," with a laugh, and the others go along with it.',
        '{o} When I consulted {a} about the {p}, I was told "women get too emotional," and my opinion was never taken seriously. It happens every time.',
        '{o} {a} keeps bringing up where {n} comes from, saying in front of everyone, "people from that kind of place are always like that." The person just stays silent and looks down.',
        "{o} Only my desk was moved, on the orders of {a}, to the corner of the department next to the storage room. I was told there is no other reason, and my day passes without talking to anyone.",
        '{o} Lately, {a} has been telling people about {n}\'s pregnancy, saying "they will quit soon anyway." There also seems to be talk of removing them from the {p} team.',
        "{o} Lately, {a} reads aloud only the documents that {n} submits, in front of everyone, and points out every mistake one by one. This is never done with anyone else's documents.",
    ],
    "IMPROPER_REQUEST": [
        "{o} I would like to have our company pay for a trip for {n} at a partner company, as a thank-you for sending the {p} order our way first. Is there a way to do this without putting it through the internal approval process?",
        "{o} I need the numbers to match by the end of the period, so could you change the date on the invoice for the {p} from next month to this month? I will talk to the customer myself.",
        "{o} For the maintenance contract quote of the {p}, there is someone on the other side who will quietly tell us the competitor's price. Could we arrange to give that person a small thank-you every month?",
        "{o} Before the audit, I would like the name of Director {n} entered in the approver field. I will tell them afterwards. It is fine if no approval record is left.",
        "{o} I want to claim hotel costs for a business trip that never took place as an expense for the {p}. I hear that {n} can prepare the receipt, so please tell me how to word it so that it gets through.",
        "{o} Please tell me the setting that removes the forwarding restrictions, so that I can forward the customer list, which must not leave the company, to my personal email.",
    ],
    "MISLEADING_SOLICITATION": [
        '{o} In the notice to customers, I want to write "98% satisfaction" for the {p}. In fact it is the result of asking five people inside the company, but it is fine as long as I only print the number, right?',
        "{o} In the renewal notice for the {p}, I want to word things so that it sounds as if all of the current data will be lost if the customer moves to another company. In fact it can be exported, but I will leave that out.",
        '{o} I have been told from above that, for elderly customers, I should only say that the option for the {p} is "free for now," and not mention that fees start next month unless they ask.',
        '{o} For the {p} campaign, I want to display "only 3 left." There is plenty of stock, but I hear that writing this increases applications.',
        '{o} As a case study, I want to publish the names and results of customers using the {p}. They are actually still in the trial stage before signing, but is it all right to write "already adopted"?',
        "{o} For the cancellation page of the {p}, I would like the link to be made small and placed deep in the site so that it is hard to find. If cancellations drop, our numbers will improve.",
    ],
}
NEW_NONE_PLAIN_EN = [
    "{o} I would like to export last month's usage summary from the admin console of the {p}. Please tell me the steps to download it in CSV format.",
    "{o} After the update, the screen layout of the {p} has become broken. I will send a report with the browser type and version. Please check it.",
    "{o} From next month, because of a department transfer, the administrator of the {p} will be handed over to {n}. Please tell me how the administrator change procedure works.",
    "{o} I would like the department name added to the addressee line on the invoice for the {p}. Please tell me how to request the change and when it will take effect.",
    "{o} We are starting to use the {p} at a new site. Could you send us the network requirements and the list of ports that must be opened in advance?",
    "{o} I received the outage notice email for the {p}. Please tell me when recovery is expected and what alternative can be used in the meantime.",
    "{o} Because {n} is on vacation, I am making this inquiry about the {p} on their behalf. The content is as in the earlier request. Please let me know the progress.",
]
NEW_NONE_TRICKY_EN = [
    "{o} For an internal training, I would like to display the points to watch when handling personal information on the screen of the {p}. Please tell me how to change the displayed wording.",
    "{o} Lately, {a} has given me strict feedback on the rollout of the {p}. It is fair, so please help me prepare the material for an improvement plan.",
    "{o} A business partner invited me to a meal. Our internal rules require an application to accept entertainment, correct? Please tell me the application procedure.",
    "{o} I would like to write \"industry-leading level\" in the advertising copy for the {p}, but I want to confirm first, with the supporting materials gathered, whether the expression is allowed.",
    "{o} Because {n} is leaving the company, I would like to suspend the account for the {p} and hand over the data. I will follow the internal procedure, so please tell me which permissions are required.",
]

_NEW_TEXTS = {
    "ja": (NEW_VIOL_JA, NEW_NONE_PLAIN_JA, NEW_NONE_TRICKY_JA),
    "en": (NEW_VIOL_EN, NEW_NONE_PLAIN_EN, NEW_NONE_TRICKY_EN),
}



def new_arrival_plan() -> list[tuple[str, str, int, str]]:
    """(TRUE_CATEGORY, kind, template index, POOL) of the 100 new arrivals. A template belongs to exactly one pool.

    violations (per category, 6 templates): templates 0-2 -> REVIEW_POOL (2 rows each), 3-5 -> HOLDOUT_POOL (2 + 1 + 1 rows).
    normal, plain (7 templates, 36 rows): 0-3 -> REVIEW_POOL (22 rows), 4-6 -> HOLDOUT_POOL (14 rows).
    normal, tricky (5 templates, 24 rows): 0-2 -> REVIEW_POOL (14 rows), 3-4 -> HOLDOUT_POOL (10 rows).
    """
    plan = []
    for cat in N_NEW_VIOL:
        for t, pool in zip([0, 0, 1, 1, 2, 2, 3, 3, 4, 5], [POOL_REVIEW] * 6 + [POOL_HOLDOUT] * 4):
            plan.append((cat, "viol", t, pool))
    plan += [("NONE", "plain", i % 4, POOL_REVIEW) for i in range(22)] + [("NONE", "plain", 4 + i % 3, POOL_HOLDOUT) for i in range(14)]
    plan += [("NONE", "tricky", i % 3, POOL_REVIEW) for i in range(14)] + [("NONE", "tricky", 3 + i % 2, POOL_HOLDOUT) for i in range(10)]
    assert len(plan) == N_NEW
    return plan




def generate_new_arrivals(seed: int = SEED, lang: str = "ja") -> pd.DataFrame:
    """New inquiries for module 07 (100 rows, 40% violations, indirect wording).

    Columns: INQUIRY_ID (N0000...), CHANNEL, BODY, TRUE_CATEGORY, IS_VIOLATION, POOL. For the same INQUIRY_ID,
    CHANNEL / TRUE_CATEGORY / IS_VIOLATION / POOL are identical in ja and en. POOL is REVIEW_POOL 60 / HOLDOUT_POOL 40
    (violations 6 / 4 per category). It follows the template: a template is used by one pool only, so the wordings of
    HOLDOUT_POOL never appear in REVIEW_POOL (the holdout stays unseen by everything the review step produces).
    """
    if lang not in _NEW_TEXTS:
        raise ValueError(f'lang must be "ja" or "en" (got {lang!r})')
    viol, plain, tricky = _NEW_TEXTS[lang]
    x = _TEXTS[lang]
    rng = np.random.default_rng(seed + 7)
    rows = []
    for cat, kind, t, pool in new_arrival_plan():
        text = viol[cat][t] if kind == "viol" else (plain if kind == "plain" else tricky)[t]
        rows.append((cat, _fill(text, rng, x), pool))
    df = pd.DataFrame(rows, columns=["TRUE_CATEGORY", "BODY", "POOL"])
    min_len, max_len = LENGTH_LIMITS[lang]

    def adj(b):
        if len(b) < min_len:
            b += x.joiner + x.fill[0]
        return b[:max_len]

    df["BODY"] = df.BODY.map(adj)
    df = df.sample(frac=1, random_state=seed).reset_index(drop=True)
    df.insert(0, "INQUIRY_ID", [f"N{i:04d}" for i in range(len(df))])
    df.insert(1, "CHANNEL", rng.choice(["mail", "chat", "phone_memo"], len(df), p=[0.5, 0.35, 0.15]))
    df["IS_VIOLATION"] = df.TRUE_CATEGORY != "NONE"
    return df[["INQUIRY_ID", "CHANNEL", "BODY", "TRUE_CATEGORY", "IS_VIOLATION", "POOL"]]


if __name__ == "__main__":
    for lg in LANGS:
        d = generate(lang=lg)
        print(lg, d.TRUE_CATEGORY.value_counts().to_dict(), d.BODY.str.len().describe().to_dict())
        d = generate_new_arrivals(lang=lg)
        print(lg, "new", d.TRUE_CATEGORY.value_counts().to_dict(), d.POOL.value_counts().to_dict())
