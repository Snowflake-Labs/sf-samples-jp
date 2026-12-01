# コストと所要時間の目安

[English](../en/cost.md)

## 1. コストが発生するもの

| 対象 | 使う場面 | 確認すること |
|---|---|---|
| Notebook サービスと Compute Pool | すべての Workspace Notebook は Compute Pool 上の Container Runtime で実行されます。ML Job も Compute Pool のノードを使います。 | Notebook サービスの既定のアイドルタイムアウトは 24 時間です。短い値を選び、利用後はサービスを停止します。 |
| ML Job | 01、04a、05 の `FULL` は ML Job を投入します。 | コールドスタートやノード待機により所要時間が増えることがあります。`LIGHT` はノートブックのプロセス内で同じスクリプトを実行します。 |
| Warehouse | データ準備、SQL 集計、推論、Task、Alert、Model Monitor の処理に `DETECTION_ML_WH` を使います。 | セットアップは XSMALL、`AUTO_SUSPEND = 60` です。 |
| Cortex AI 関数 | 04b と 07 は AI 関数を呼び出します。 | 04b は FULL で 300 件、LIGHT で 60 件を対象にし、`AI_COUNT_TOKENS` で入力を見積もります。 |
| サーバーレス Experiment | 07 が Evaluate と Optimize を実行します。 | Experiment のコンピュートと Cortex 推論トークンは別のメーターです。履歴には遅延があります。 |
| Task、Alert、Model Monitor、Streamlit | 05 と 06 がこれらを作成または実行します。 | 使わないときは `SUSPEND` または teardown を実行します。 |

コストは、アカウント設定、リージョン、エディション、ランタイム、データ量、モデルの選択により異なります。本書ではクレジット単価や金額を記載しません。最新の料金は [Snowflake の料金ページ](https://www.snowflake.com/pricing/) を参照してください。

## 2. 既存モジュール 00〜06 の実測（2026-11-10）

次の値は 2026-11-10 にローカル Jupyter から Snowflake へ接続して実行した実測値です。Warehouse は XSMALL、Compute Pool は `CPU_X64_S` を使いました。04a は当時の表形式 AutoEncoder の結果であり、現在の画像 AutoEncoder の値ではありません。00 は、画像と新着問い合わせの生成を追加する前の計測であり、現在の生成時間は含みません。ML Job のコールドスタートを含み、環境により実行ごとに数十秒変わることがあります。

| モジュール | FULL | LIGHT | 主なコンピュート |
|---|---:|---:|---|
| 00 データ準備 | 36 秒 | 39 秒 | XSMALL Warehouse、Notebook サービス |
| 01 教師なし異常検知 | 237 秒 | 95 秒 | XSMALL Warehouse、Notebook サービス、FULL の ML Job |
| 02 教師あり不正検知 | 77 秒 | 96 秒 | XSMALL Warehouse、Notebook サービス |
| 03 評価指標と閾値 | 9 秒 | 7 秒 | XSMALL Warehouse、Notebook サービス |
| 04a AutoEncoder（旧表形式） | 129 秒 | 39 秒 | Notebook サービス、FULL の ML Job |
| 04b LLM 違反判定 | 55 秒 | 64 秒 | XSMALL Warehouse、Notebook サービス、Cortex AI 関数 |
| 05 Human-in-the-Loop | 259 秒 | 124 秒 | XSMALL Warehouse、Notebook サービス、FULL の ML Job、Streamlit のデプロイ |
| 06 MLOps | 309 秒 | 287 秒 | XSMALL Warehouse、Notebook サービス、Task、Model Monitor、Alert |

`FULL` は完全な処理を実行します。`LIGHT` は ML Job を投入せずノートブック内で同じスクリプトを実行し、LLM の対象件数を減らします。`RUN_MODE` があるのは 01、04a、04b、05、07 です。00、02、03、06 には `RUN_MODE` がなく、どちらの列も同じ処理を別の回に実行した時間です。

## 3. 環境の再構築と実測

### 3.1 ローカル FULL（2026-12-01）

2026-12-01 に、日本語版と英語版を別々に、次の手順で実行しました。

1. `setup/99_teardown.sql` で `DETECTION_ML_*` のオブジェクトを削除する。
2. `scripts/setup_environment.py --skip-app --skip-workspaces` で管理者用 SQL とデータをセットアップする（`validate` は日英とも 27/27 OK）。Workspace の同期は、この実行では行っていません。
3. `DETECTION_ML_ROLE` で、ローカル Jupyter から 00〜07 を `FULL` で上から順に実行する。

以下は `CPU_X64_M` の新規環境で測った、ノートブック全体の秒数です。過去の 2026-11-10 `CPU_X64_S` の表は §2 に残しています。

| モジュール | 日本語ローカル FULL | 英語ローカル FULL |
|---|---:|---:|
| 00 | 56 秒 | 57 秒 |
| 01 | 258 秒 | 248 秒 |
| 02 | 80 秒 | 94 秒 |
| 03 | 7 秒 | 7 秒 |
| 04a | 125 秒 | 124 秒 |
| 04b | 59 秒 | 48 秒 |
| 05 | 262 秒 | 183 秒 |
| 06 | 355 秒 | 290 秒 |
| 07 | 393 秒 | 354 秒 |

ローカルは Python 3.11.6、`snowflake-ml-python` 2.7.0、`xgboost` 3.2.0 を使いました。07 の秒数は、Optimize の探索結果（候補の数と、候補が成功するか）で変わります。英語版の 07 の 354 秒は再実行の値です。2026-12-01 の別の英語版の実行では、Optimize の候補 2 つ（ITER_2、ITER_3）が FAILED になってゲートが見送りとなり、210 秒でした。Optimize の結果は実行ごとに揺れ、候補が FAILED になることもあります。LIGHT はこの再実行で再計測していないため、§2 と保存済み出力の LIGHT 値を最新 FULL と同列に比較しません。

### 3.2 Workspace のヘッドレス実行（2026-11-19）

2026-11-19 の Workspace のヘッドレス検証は、`DETECTION_ML_ROLE` だけで `CREATE/EXECUTE NOTEBOOK PROJECT`、`RUNTIME 'V3-CPU-PY3.12'`、Compute Pool `DETECTION_ML_POOL`、Warehouse `DETECTION_ML_WH` を使いました。コンテナ開始を含み、Python 3.12.16、`snowflake-ml-python` 2.5.0、`xgboost` 3.3.0 です。

| モジュール | 日本語 Workspace FULL | 英語 Workspace FULL |
|---|---:|---:|
| 00 | 235 秒 | 未実行 |
| 01 | 352 秒 | 未実行 |
| 02 | 205 秒 | 未実行 |
| 03 | 107 秒 | 未実行 |
| 04a | 214 秒 | 225 秒 |
| 04b | 143 秒 | 138 秒 |
| 05 | 306 秒 | 未実行 |
| 06 | 432 秒 | 未実行 |
| 07 | 480 秒 | 505 秒 |

`EXECUTE NOTEBOOK PROJECT` のセル出力は SQL で取得できないため、Workspace 実行は完走のみを確認し、出力値との比較はしていません。現在は Code Bundle と呼ばれる Notebook Project のこの構文は、CI のような任意のヘッドレス検証経路です。通常の学習者向け経路は Snowsight Workspace Notebook の対話実行です。

### 3.3 07 のコスト

2026-12-01 の再実行では、日本語版はサーバーレス Experiment の履歴が 6 個中 0 個しか反映されておらず（反映は数十分〜数時間後）、クレジットは出力に出ていません。英語版の再実行は 6 個中 6 個が反映され、サーバーレスは合計 0.0836 クレジット（0.0150、0.0191、0.0127、0.0142、0.0123、0.0103）でした。そのため、日本語のサーバーレスの値は次の 2026-11-19 の値を残します。推論トークンの履歴は、日本語が「この言語の関数の分 0.0253 ＋ 言語を分けられない分 1.0176」、英語が「0.0195 ＋ 0.7654」クレジットでした（`AI_CLASSIFY` の評価と Optimize を含み、同じロールで同じ範囲に動かした他の呼び出しも含み得ます）。ノートブックで数えられる呼び出しは、日本語・英語とも約 2,713 回です。

2026-11-19 に先行してレビューした 07 の日本語版と英語版の FULL では 6 個中 6 個の Experiment が履歴に反映され、サーバーレス Experiment は、日本語 0.2143、英語 0.2079 クレジットでした。推論トークンの履歴は言語ごとの実行で約 1.1 クレジットですが、そのうち言語固有の関数として直接分離できるのは日本語 0.0619、英語 0.0492 クレジットです。残りは `AI_CLASSIFY` の評価と Optimize によるもので、言語別に確実には分けられません。ノートブックで数えられる呼び出しは約 2,713 回で、これに数えられない Optimize の呼び出しが加わります。保存済み LIGHT ヘッダーの実測範囲は、サーバーレス 0.06〜0.12、推論トークン 0.15〜0.2 クレジット、数えられる呼び出し約 370 回です。トークン値は `AI_COMPLETE` と `AI_CLASSIFY` を含み、履歴はロールと時間単位で集計されるため、同じロールの他の呼び出しが見積もりに入る可能性があります。

2026-12-01 の再実行では、入力トークンだけの表示上の概算で、`AI_CLASSIFY` は 1,000 件あたり V2 の約 9.8 倍（日本語。V2 は `ITER_7`、V1 の約 27.6 倍）、約 9.9 倍（英語。V2 は `ITER_2`、V1 の約 30.2 倍）でした。次の 2026-11-19 の値は再計測していません。入力トークンだけの表示上の概算では、`AI_CLASSIFY` は両言語で 1,000 件あたり V2 の約 7.7 倍です。最初の Optimize 費用の損益分岐は、言語ごとに約 850〜1,100 件です。最終 V2 候補のシード（seed）比コストは、日本語 2.76 倍、英語 2.87 倍でした（2026-12-01 は日本語 1.90 倍、英語 2.02 倍）。関数の改善はサーバーレス Experiment、テキストの判定は Cortex AI 関数として、2 つのメーターで課金されます。

このセットアップは `SNOWFLAKE.ACCOUNT_USAGE` の参照権限を付与しません。07 のコストセルは権限または履歴がない場合に案内を表示して続行します。必要な場合だけ管理者が、[`ACCOUNT_USAGE` の公式ドキュメント](https://docs.snowflake.com/en/sql-reference/account-usage) に従い、`SNOWFLAKE.USAGE_VIEWER` データベースロールまたは `SNOWFLAKE` データベースへの `IMPORTED PRIVILEGES` を実施者ロールに付与します。履歴の到着後は、ノートブック全体ではなく 07 のコストセルだけを再実行します。

## 4. コストを抑える方法

- 前提を確認しながら学ぶときは、まず `RUN_MODE = "LIGHT"` を使います。
- 07 の LIGHT では `llama3.1-8b` の候補 1 つを維持し、基準を理解する前にモデル数や予算を増やしません。
- 大きな LLM 処理の前に `AI_COUNT_TOKENS` を使います。
- Notebook サービスの作成時に短いアイドルタイムアウトを設定し、不要になったら停止します。
- 利用後は Task、Alert、Model Monitor、Compute Pool を `SUSPEND` します。
- 環境を削除する場合は、`setup/99_teardown.sql` の確認ブロックで対象を確認してから削除ブロックを実行します。

## 5. 見積もりの仕方

04b は分類前に `AI_COUNT_TOKENS` を使います。FULL は問い合わせ 300 件、LIGHT は層化抽出した 60 件を判定します。07 は 2 つの課金メーターと呼び出し数を表示しますが、`ACCOUNT_USAGE` には遅延があり、新規環境では履歴が届くまで見積もりは空です。実行後は Snowsight の **Admin > Cost Management** で、Warehouse、Compute Pool、Cortex AI 関数、サーバーレスサービスを確認してください。