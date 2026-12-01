# データ設計

[English](../../en/design/data_spec.md)

ハンズオンで使うデータはすべて**合成データ**です。生成スクリプトは `data/generate/*.py`（numpy / pandas）、ロードは `common/data_load.py`（モジュール 00 のノートブックから呼び出す）です。乱数シードは `42` に固定してあり、同じ環境で再実行すれば同じデータになります。外部のデータセットは使いません。

## RAW.WH_DAILY_CREDITS（モジュール 01）
| 列 | 型 | 内容 |
|---|---|---|
| USAGE_DATE | DATE | 2024-11-01 〜 2026-10-31 |
| WAREHOUSE_NAME | VARCHAR | ETL_WH, BI_WH, DS_WH, ADHOC_WH, APP_WH, DEV_WH（架空の名前） |
| CREDITS | FLOAT | ベースライン × 曜日（平日 1.0 / 週末 0.3、ETL は週末 0.8）× 月末係数（月末 3 営業日は 1.5、BI と ETL のみ）× トレンド（年 +20%）× ノイズ（対数正規 σ=0.1） |
| QUERY_COUNT | NUMBER | クレジットに比例 ＋ ノイズ |
| IS_INJECTED | BOOLEAN | 注入した異常かどうか（**評価用ラベル**。実務では得られない） |
| ANOMALY_TYPE | VARCHAR | SPIKE（×3〜6、1 日）、RUNAWAY（×2.5、3〜5 日連続）、DROP（0.05 倍）、LEVEL_SHIFT（DEV_WH が 2026-08 以降 ×1.8） |

異常の注入：各 Warehouse の後半 6 か月に13〜17 日分（SPIKE 5 日、RUNAWAY 3〜5 日連続を 2 回、DROP 2 日。全期間の約 2%）。これとは別に、DEV_WH は 2026-08 以降が LEVEL_SHIFT です。行数は 4,380。

## RAW.CUSTOMERS（モジュール 02〜06）
CUSTOMER_ID、HOME_COUNTRY（JP が 90%）、SIGNUP_DATE、AGE_BAND、SEGMENT（standard / gold / platinum）、AVG_AMOUNT（顧客ごとの普段の利用額）。5,000 人。

## RAW.TRANSACTIONS（モジュール 02〜06）
約 30.7 万件（306,826 件）の決済取引。

| 列 | 内容 |
|---|---|
| TX_ID, CUSTOMER_ID, TX_TS | 2025-11-01 〜 2026-10-31。顧客ごとにポアソン過程（平均月 5 件）＋正常な連続購入 |
| AMOUNT | 対数正規分布（顧客の AVG_AMOUNT が中心） |
| MERCHANT_CATEGORY | grocery, restaurant, travel, electronics, ec_digital, fuel, luxury, other |
| CHANNEL | pos / ec |
| TX_COUNTRY | 普段は HOME_COUNTRY |
| DEVICE_NEW | BOOLEAN |
| IS_FRAUD | **観測されたラベル**（チャージバックで確定したもの）。学習にはこれだけを使う |
| TRUE_FRAUD | **真の不正**（約 1%）。評価専用（合成データだから分かる。実務では得られない） |
| FRAUD_PATTERN | 下記。正常は NULL |
| PERIOD | TRAIN（〜2026-06）、TEST（2026-07）、PROD_1（2026-08）、PROD_2_DRIFT（2026-09〜10） |

**期間ごとの真の不正率（`TRUE_FRAUD`。2026-12-01 に `RAW.TRANSACTIONS` を集計して確認）**

| 期間 | 件数 | 真の不正 | 不正率 |
|---|---:|---:|---:|
| TRAIN | 202,777 | 1,422 | 0.70% |
| TEST | 26,018 | 171 | 0.66% |
| PROD_1 | 26,289 | 492 | 1.87% |
| PROD_2_DRIFT | 51,742 | 920 | 1.78% |

本番の期間（PROD_1 以降）は不正率が TRAIN の約 2.7 倍に上がります（2026-08 以降は新しい手口 `NIGHT_EC` が加わります）。同じ閾値でも Precision とアラート件数は期間によって変わるため、期間をまたいで比較するときはこの比率の違いを考慮します。

**正常だが不正に似た取引（重なり）**：正常と不正が完全に分かれていると、閾値の調整・レビュー対象の選定・人によるレビューの効果が見えなくなるため、意図的に重ねています。
- 海外旅行：正常の約 1.2%。海外、金額 ×1.5〜15、travel/luxury/electronics/restaurant、20% は新しいデバイス
- 国内の高額購入：約 0.6%。金額 ×4〜20、electronics/luxury、15% は新しいデバイス
- 深夜の少額 EC（ゲーム課金など）：約 1.5%。0〜5 時、ec_digital
- 少額 EC の連続購入：正常の約 1% を 3〜6 件の束で追加（100〜1,500 円、1 時間以内）

**不正の手口**
- CARD_TESTING：100〜1,500 円を短時間に 1〜8 回（1〜2 回のものが 4 割）、ec、50% は新しいデバイス
- TAKEOVER：金額 ×1.5〜20（対数一様）、electronics/luxury/travel/other、70% は海外（30% は国内）、70% は新しいデバイス
- NIGHT_EC（ドリフト用。2026-08 以降のみ）：深夜 1〜5 時に 1〜3 件、金額 ×1.5〜5、主に ec_digital、国内、60% は新しいデバイス。TRAIN に無い手口なので、TRAIN で学習したモデルは多くを見逃す（コンセプトドリフト）

**ラベルの欠落と遅延（IS_FRAUD と TRUE_FRAUD の違い）**
- 全期間：不正の 4% はチャージバックが来ない
- PROD_1・PROD_2_DRIFT：チャージバックが未着。NIGHT_EC 以外は 70%、NIGHT_EC（新しい手口で気付かれにくい）は 5% しか届いていない
- 正常を不正とする誤りは入れていない（IS_FRAUD ⊂ TRUE_FRAUD）
- 人によるレビュー（モジュール 05）は、チャージバックより先に不正を見つけてラベルにできる → 再学習で効く

## RAW.INQUIRIES（モジュール 04b）
INQUIRY_ID、CHANNEL（mail / chat / phone_memo）、BODY（日本語 60〜250 字）、TRUE_CATEGORY（PII_EXPOSURE / HARASSMENT / IMPROPER_REQUEST / MISLEADING_SOLICITATION / NONE）、IS_VIOLATION。300 件、違反は約 30%。テンプレートと言い換え（キーワードを含まない表現）を組み合わせて生成します。個人情報はすべて架空のものです（例：090-0000-xxxx、架空の住所）。

セットアップでは `RAW.INQUIRIES_EN` も作成します。英語の問い合わせデータは 300 件で、英語のテンプレートは日本語版と対応し、同じプレースホルダーと乱数消費を使います。各 `INQUIRY_ID` の `CHANNEL`、カテゴリ、違反ラベルは `RAW.INQUIRIES` と同じです。英語版の本文（`BODY`）の長さは、生成時の制限が 120〜600 文字で、実際に生成された値は 163〜333 文字です。日本語版と英語版のノートブックを用意し、04b は `LANG` に応じてデータとプロンプトを選択します。英語版の結果は `RESULTS.INQUIRY_JUDGEMENTS_EN` に保存します。

## RAW.INQUIRIES_NEW / RAW.INQUIRIES_NEW_EN（モジュール 07）
既存カテゴリの新しい言い回しを含む新着問い合わせを各 100 件生成します。違反は 40 件で、日英は `INQUIRY_ID` ごとに `CHANNEL`、カテゴリ、違反ラベルが対応します。60 件の `REVIEW_POOL` のうち実際にレビューに到達した行だけを、合成レビュー済みラベルとして開発用データセットの v1（150 件）に加え、v2 とします（FULL: 追加は日本語 29 件、英語 33 件で、v2 の合計は日本語 179 件、英語 183 件）。別に確保した 40 件の `HOLDOUT_POOL` は、昇格判定専用のホールドアウト（holdout）v2 に加え、190 件になります。どの holdout 版も Optimize に使いません。

## RAW.INSPECTION_IMAGES（モジュール 04a）
32×32 のグレースケール製品表面画像を合成します。`IMAGE_ID`、`SPLIT`、`PIXELS`（1,024 個、0〜255 の整数）、`IS_DEFECT`、`DEFECT_TYPE`、`BBOX_X`、`BBOX_Y`、`BBOX_W`、`BBOX_H` を持ちます。シードは 42、言語に依存しません。TRAIN は 2,000 件（不良 1%）、VAL は 500 件（不良 10%、`LIGHTING` なし）、TEST は 1,000 件（不良 10%、正常の `LIGHTING` 50 件を含む）です。不良は `SCRATCH`、`SPOT`、`CRACK`、`MISSING`、正常だが見た目の異なる照明変化は `LIGHTING`（正常ラベル）です。

04a は外側 2 画素を除外した 28×28 領域で誤差を計算します。これは畳み込みデコーダーの端部アーティファクトを避けるためですが、外側 2 画素内の不良は検知対象外になります。

## FEATURES.TX_FEATURES
`RAW.TRANSACTIONS` と `RAW.CUSTOMERS` から SQL（`setup/03_features.sql`）で作る特徴量。金額の対数、顧客の普段の金額との比、時間帯、海外・新デバイス・EC、業種の one-hot、直近 1 時間・24 時間の取引件数と金額の合計、登録からの日数。窓関数は**現在の取引を含めない**（`1 second PRECEDING` まで）ことで、情報の漏れ（リーク）を防いでいます。

## REVIEW スキーマ（モジュール 05）
- `QUEUE(TX_ID, SCORE, BAND[HIGH/MID/LOW], MODEL_VERSION, REASON, STATUS[OPEN/IN_REVIEW/ESCALATED/DONE], CREATED_AT, PRIORITY)`
- `DECISIONS(TX_ID, REVIEWER, DECISION[FRAUD/LEGIT/HOLD], REVIEW_ROUND[1/2], COMMENT, DECIDED_AT)`
- `MANAGERS(USER_NAME)`：上長（3 人目の最終判断）を許可するユーザーの一覧。空なら未設定として扱い、画面に警告を出して誰でも記録できる（学習用）
- `LABELS`（ビュー）：確定した判定（FRAUD / LEGIT）のうち、最新ラウンドの最新のもの。HOLD は判定ではなく状態なので、最新の行を選ぶ前に除く（確定後に HOLD を記録しても、確定ラベルは消えない）→ 再学習に使う
- レビュアー（`REVIEWER`）は、画面を使っている人の `st.user` のユーザー名です（所有者権限のアプリでは `CURRENT_USER()` が全員同じになるため）。
- ハンズオンでは、レビュアーの判定を**合成**します（`common/hitl_scenario.py`）。各レビュアーは確率 0.87 で真のラベルと同じ判定をし、ダブルチェックと上長判断を経た最終ラベルの正解率は約 94% になります。実務では、人が画面で入力した判定が入ります。

## RESULTS / MONITORING
- 結果・レビュー・監視のテーブルの DDL は `setup/02_tables.sql` に一本化されています（`RESULTS.INFERENCE_LOG` の `SCORED_AT` 列と `MONITORING.BAND_CONFIG` も含みます。`pipelines/fraud_dag.sql` は定義しません）。`CREATE OR REPLACE` を使うのは `RESULTS.FRAUD_SCORES`、`RESULTS.INQUIRY_JUDGEMENTS(_EN)`、ビュー `REVIEW.LABELS` だけで、他は `CREATE TABLE IF NOT EXISTS` です。
- `RESULTS.WH_ANOMALIES`、`RESULTS.WH_LOF_SCORES`（01）、`RESULTS.EVAL_SCORES`（03）、`RESULTS.FRAUD_SCORES`（02）、`RESULTS.INQUIRY_JUDGEMENTS(_EN)`（04b）、`RESULTS.INFERENCE_LOG`（06）、`RESULTS.LLM_JUDGEMENTS(_EN)`（07）。
- `RESULTS.AE_IMAGE_SCORES`（04a）：`IMAGE_ID`、`SPLIT`、`IS_DEFECT`、`DEFECT_TYPE`、`RECON_ERROR`、`TOPK_ERROR`、`IS_ANOMALY`、`BBOX_HIT`、`MODEL_VERSION`、`SCORED_AT`。内側領域の上位 k=16 画素の平均二乗誤差を主スコアに使います。
- `RESULTS.AE_IMAGE_RECON_SAMPLES`（04a）：TEST から TP/FN/FP/TN を各最大 2 件、入力・再構成・誤差マップの画素配列と不良枠情報を保存します。種類が無い場合は省きます。
- `REVIEW.LLM_REVIEW_QUEUE(_EN)`（07）：新着の判定、レビュー対象、合成の確定ラベルを保持します。`RESULTS.LLM_JUDGEMENTS(_EN)` には判定した AI 関数の版も保存します。
- `MODELS.INQUIRY_DEV_DS` / `INQUIRY_HOLDOUT_DS`（英語版は `_EN`）：Evaluate / Optimize 用の版付き `SNOWFLAKE.ML.DATASET`。v1 は既存 300 件をカテゴリ別に `INQUIRY_ID` 順で交互に分割した開発用 / ホールドアウト（holdout）各 150 件で、dev と holdout は問い合わせのテンプレートを共有しません（生成時に、dev は各テンプレート群の前半、holdout は後半のテンプレートから作ります。乱数シード 42 で決まり、`TRUE_CATEGORY` と `CHANNEL` は変わりません。日本語・英語とも同じです）。v2 は開発用にレビュー到達分（FULL: 日本語 29 件、英語 33 件）、holdout に別確保の 40 件を加えます。`MODELS.LLMOPS_BUSINESS_SCORE(_EN)` は正解 1.0、違反だがカテゴリ違い 0.5、誤検知 0.3、違反見逃し 0.0 の業務指標です。`MODELS.LLMOPS_EVAL_*` / `LLMOPS_OPT_*` は実験を保持します。
- `MONITORING.METRIC_HISTORY` と `MONITORING.PROMOTION_LOG` は 06 と 07 の評価、昇格、ロールバックを記録します。07 は `JUDGE_INQUIRY_PROD(_EN)` の行だけを削除します。
