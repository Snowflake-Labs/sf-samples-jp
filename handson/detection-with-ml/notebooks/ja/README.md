> [!IMPORTANT]
> 
> **Disclaimer / 免責事項**
> 
> This application is not part of the Snowflake Service and is governed by the terms in LICENSE, unless expressly agreed to in writing. You use this application at your own risk, and Snowflake has no obligation to support your use of this application.
> 
> （参考訳）本アプリケーションは Snowflake Service の一部ではなく、書面による明示的な合意がない限り LICENSE の条件に従います。本アプリケーションの利用はご自身の責任で行うものとし、Snowflake は本アプリケーションの利用に関していかなるサポート義務も負いません。
> **※ この日本語訳は参考であり、必ず上記英文を確認してください。**
> 
> [Read more](../../../../LEGAL.md)

[English](../en/README.md) | [フォルダ案内](../README.md) | [メイン README](../../README.md)

# Snowsight で進めるハンズオン

作成者: [@sfc-gh-yshibui](https://github.com/sfc-gh-yshibui)

このガイドは、管理者が `scripts/setup_environment.py` またはメイン README のセットアップ手順 2〜3 を完了した**後**に、参加者が Snowsight で Notebook を実行するための手順です。モジュールごとの所要時間は、[メイン README の実行順序表](../../README.md#モジュールと実行順序)を参照してください。画面の表記は 2026 年 11 月時点の英語 UI ラベルです。

| 担当 | 行うこと |
|---|---|
| 管理者 | 環境、共有 Workspace、ロール、データ、レビューアプリを準備し、必要に応じて後片付けを行います。 |
| 参加者 | `DETECTION_ML_ROLE` で Workspace を開き、Notebook を順番に実行します。 |

> [!IMPORTANT]
> **1 人の参加者につき 1 環境を使ってください。** 参加者は同じ `DETECTION_ML_STUDY` を共有するため、複数人が同時に Notebook を実行すると、互いの結果を書き換えます。学習者ごとにアカウント／環境を分けるか、順番に実行してください。

別の利用者を参加させる場合（順番に実行するとき）、管理者は次を実行してロールを付与します。共有 Workspace は `DETECTION_ML_ROLE` が所有します。

```sql
GRANT ROLE DETECTION_ML_ROLE TO USER <user>;
```

## 1. Snowsight にサインインしてロールを切り替える

1. `https://app.snowflake.com/<org>/<account>` にサインインします。
2. 左下の自分の名前から **Switch role** を選び、`DETECTION_ML_ROLE` に切り替えます。
3. 表示される Workspace は現在のロールで決まります。Notebook 内のロール選択だけでは、表示される Workspace は切り替わりません。詳しくは[Workspace の公式ドキュメント](https://docs.snowflake.com/en/user-guide/ui-snowsight/workspaces)を参照してください。

## 2. Workspace を開く

### どの Workspace を使うか

| 場面 | 使う Workspace | 補足 |
|---|---|---|
| 管理者がコマンド 1 つのセットアップ（`scripts/setup_environment.py`）を実行した | 共有 Workspace。日本語版は `DETECTION_ML_JA`、英語版は `DETECTION_ML_EN` | Snowsight の **Workspaces » Shared** にあります。`DETECTION_ML_ROLE` が所有し、同じロールを持つ全員が同じファイルを使います。 |
| メイン README の手順 3（手動）でファイルをアップロードした | 自分の個人 Workspace（My Workspace） | 他の人とファイルを共有しません。 |
| 共有 Workspace でノートブックを実行できない | 共有 Workspace の全フォルダを **Copy to** で自分の My Workspace にコピーして、そこで実行します | アカウントのセッションポリシーが副ロール（secondary roles）を禁止していると、共有 Workspace ではノートブックを実行できません。個人の Workspace には、この制限が当てはまりません。 |

共有 Workspace を使うときの注意（Publish を選ばない、管理者の再同期で上書きされる）は、このあとの警告にまとめています。他の文書は、Workspace の使い分けについてこの節を参照します。

### 開く手順

1. **Projects » Workspaces** を開きます。
2. **Workspaces** メニューを開き、**Shared** を選択します。
3. 日本語版は `DETECTION_ML_JA`、英語版は `DETECTION_ML_EN` を選びます。これらは `setup_environment.py` が作成します。
4. メイン README の手順 3 に従い、自分の個人 Workspace にファイルをアップロードした場合は、代わりにその Workspace を開きます。
5. `notebooks/ja/`、`notebooks/en/`、`common/`、`jobs/` などのフォルダがあることを確認します。

`setup_environment.py` が最後に表示する Workspace の URL は best effort です（URL の形式は公式ドキュメントに記載がありません）。開けない場合は、上の手順で Workspace を開き、ファイルの **Share » Copy URL** で URL を取得してください。このリンクは、Workspace にアクセスできる利用者なら開けます。[共有 Workspace の公式ドキュメント](https://docs.snowflake.com/en/user-guide/ui-snowsight/workspaces-shared)も参照してください。

> [!WARNING]
> **共有 Workspace のファイルは、`DETECTION_ML_ROLE` を持つ全員が編集・公開できます。** 共有 Workspace のノートブックでパラメータ（`RUN_MODE` など）を変更すると、下書きが作られます。**Publish は選ばないでください**（他の参加者のファイルが変わります）。自分の編集を残したいときは、すべてのフォルダ（ツリー全体）を **Copy to** で自分の **My Workspace** にコピーし、そこで作業します。副ロールの制限（後述のトラブルシューティング）が当てはまるのは共有 Workspace だけです。
> 管理者が `setup_environment.py` を再実行すると、共有 Workspace が再同期されます（prune と COMMIT）。同期対象のフォルダ内のファイルは、上書きまたは削除されることがあります。

## 3. Notebook サービスを作る

1. `notebooks/ja/00_setup_data.ipynb` を開きます。
2. 実行を求める画面が表示されたら、Notebook サービスへの接続を選び、新しいサービスを作成します。
3. 次の設定を選びます。

| 項目 | 設定 |
|---|---|
| **Runtime version** | 既定の **Latest (3.0)** のままにします（推奨）。 |
| Compute pool | `DETECTION_ML_POOL` |
| **Idle timeout** | 短い値を選びます。例: 60 分。既定の 24 時間では、アイドル中も課金が続きます。 |
| **External access integrations** | 管理者が `DETECTION_ML_PYPI_ACCESS` を作成済みで、追加パッケージが必要なときだけ選びます。 |

1 ユーザーにつき 1 サービスが作られ、サービスは Compute Pool の 1 ノードを使います。設定の詳細は[Notebook のコンピュート設定](https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-compute-setup)を参照してください。

4. Notebook エディターの左上で、ロールに `DETECTION_ML_ROLE`、Warehouse に `DETECTION_ML_WH` を選びます。

> [!NOTE]
> 2026-11-19 に、`RUNTIME 'V3-CPU-PY3.12'`（Python 3.12.16、`snowflake-ml-python` 2.5.0、`xgboost` 3.3.0）の Workspace ヘッドレス実行で、日本語 00〜07 を完走しました。ローカル FULL は Python 3.11.6、`snowflake-ml-python` 2.7.0、`xgboost` 3.2.0 です。ランタイムの違いにより 02 の Registry V1 と下流の数値が変わることを観測しました。英語の 00〜03・05・06、Snowsight のブラウザ上の対話操作は未確認です。API エラーが出たときは[トラブルシューティング](../../docs/ja/troubleshooting.md)を参照してください。2.7.0 を `!pip install` で追加するには PyPI EAI が必要です。[パッケージの公式ドキュメント](https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-packages-runtime)を参照してください。

## 4. Notebook を実行する

1. **Run all** で上から最後まで実行するか、各セルを **Shift+Return** で実行します。**Run all** のショートカットは Cmd/Ctrl+Shift+Return です。
2. 実行を止めるときは、Notebook 上部の **Stop** を選びます。
3. `common/` 内のファイルを編集した後は、**Connected » Restart kernel** を選びます。既に import 済みのモジュールは、通常は自動更新されません。
4. パラメータセルで、存在する Notebook では `RUN_MODE` を `FULL` または `LIGHT` に設定します。日本語 Notebook の `LANG` は必ず `"ja"` のままにします。
5. チェックポイントのセルは前提を `assert` で確認し、止まった理由と修正方法を表示します。メッセージに従って、先行モジュールを実行してください。

Notebook の出力は実行した利用者ごとに表示されます。アップロード済み `.ipynb` の保存済み出力が Snowsight に表示されるかは文書化されていません。表示されない場合はセルを実行するか、GitHub 上のファイルを確認してください。実行・停止・カーネル再起動の詳細は[Notebook の実行方法](https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-edit-run)を参照してください。

## 5. モジュールを順に実行し、結果を確認する

最初に 00 を実行します。`setup_environment.py` はデータをすでにロード済みなので、00 はデータを作り直さず、内容の確認だけを行います（約 15 秒）。他のモジュールを実行した後に 00 を最初からやり直すときは、`CONFIRM_RESET = True` を指定します。そのとき `RAW` と `FEATURES` は、同じデータ（乱数シード 42）で作り直されます。結果・レビュー・監視のうち、[`setup/02_tables.sql`](../../setup/02_tables.sql) で `CREATE OR REPLACE` を使うもの（表 `RESULTS.FRAUD_SCORES`、`RESULTS.INQUIRY_JUDGEMENTS(_EN)`、ビュー `REVIEW.LABELS`）は作り直され、`CREATE TABLE IF NOT EXISTS` を使うもの（レビュー結果、監査ログ、推論ログ、04a・07 の表など）は中身が残ります。作り直される表に結果がすでにある場合は `CONFIRM_RESET = True` が必要になる（ガードで止まる）ため、00 は最初に実行してください。01、04a、04b、07 は 00 の後なら独立して実行できます。07 は 04b の後を推奨します。03 は 02、05 は 02、06 は 02 と 05 が必要です。

| モジュール | 実行後に見る場所または結果 |
|---|---|
| 00 | `RAW.*`（`RAW.INQUIRIES_EN`、`RAW.INQUIRIES_NEW(_EN)`、`RAW.INSPECTION_IMAGES` を含む）のデータを作成します。 |
| 01 | ML Job の状態とログは、ノートブックの出力で確認します。 |
| 02 | **AI & ML » Models** で `FRAUD_XGB` を開きます。 |
| 03 | 02 のスコアを使い、Notebook 内で評価指標と閾値を確認します。 |
| 04a | **AI & ML » Models** で `INSPECTION_AE` を開きます。ノートブックで、入力画像、再構成画像、誤差マップを比較します。 |
| 04b | `LANG` が日本語データ・プロンプト・結果テーブルを選びます。Notebook 内の結果表を確認します。 |
| 05 | **Projects » Streamlit** で `DETECTION_ML_REVIEW_APP` を開きます。英語 UI はサイドバーで選ぶか、アプリ URL の末尾に `?streamlit-lang=en` を付けます。 |
| 06 | **AI & ML » Features**、**AI & ML » Experiments**、**AI & ML » Models → FRAUD_XGB → Monitors**、**Transformation » Tasks → Task Graphs**、**Monitoring » Alerts**、**Catalog » Explorer → Lineage** を確認します。Lineage には Enterprise Edition と `VIEW LINEAGE` 権限が必要です。 |
| 07 | Notebook で AI 関数、Evaluate / Optimize の実験、ホールドアウト（holdout）ゲート、`PROMOTION_LOG` を確認します。`SNOWFLAKE.CORTEX_USER`、`USE AI FUNCTIONS`、Model RBAC を使う組織では `llama3.1-8b`、`claude-haiku-4-5`、`claude-sonnet-4-6` へのアクセスが必要で、クロスリージョンの利用可否も確認します。Optimize は非同期です。状態確認セルを繰り返し実行し、完了後に先へ進みます。2026-11-19 の日本語版 FULL は 349 秒（ローカル）と 480 秒（Workspace ヘッドレス）でした。LIGHT は再計測していません。両方のモードで Cortex とサーバーレス Experiment の 2 つのメーターに課金され、`ACCOUNT_USAGE` の履歴が届いた後はコストセルだけを再実行します。 |

Streamlit in Snowflake の URL パラメータは `streamlit-` 接頭辞を使います。そのため `?lang=en` ではなく `?streamlit-lang=en` を使います。[Streamlit の制約](https://docs.snowflake.com/en/developer-guide/streamlit/limitations)を参照してください。Model Registry と Model Monitor の画面は、それぞれ[Models UI](https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/snowsight-ui)と[Model Observability](https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/model-observability)を参照してください。

> [!NOTE]
> 2026-11-19 より前に構築した環境で 04a の画像または画像結果の表が無い場合、まず 00 を実行します。00 を再実行できない場合だけ、`from common import data_load; data_load.load_images(session)` を実行し、`USE DATABASE DETECTION_ML_STUDY;` を実行してから、`setup/02_tables.sql` の `RESULTS.AE_IMAGE_SCORES` と `RESULTS.AE_IMAGE_RECON_SAMPLES` のテーブル定義（ファイルの中ほどにあります）だけを実行します。
>
> 2026-11-19 より前に構築した環境で 07 の前提チェックが新着表または結果表の不足で止まる場合、まず 00 を実行します。00 を再実行できない場合だけ、Notebook の案内どおり `from common import data_load; data_load.load_inquiries_new(session)` を実行し、`USE DATABASE DETECTION_ML_STUDY;` を実行してから、`setup/02_tables.sql` 末尾の 07 用テーブル定義（`LLM_JUDGEMENTS(_EN)`、`LLM_REVIEW_QUEUE(_EN)`）だけを実行します。

## 6. 終了時にサービスと環境を停止する

1. Notebook の利用を終えたら、**Connected** を開き、サービス名にマウスを置いて **Suspend** を選びます。
2. サービスを削除する場合は、**Connected » Manage service** を開き、**Services & jobs** で対象サービスのメニューから **Drop** を選びます。
3. モジュール 06 は終了時に Task グラフ、Alert、Model Monitor を `SUSPEND` に戻します。出力で状態を確認してください。
4. Compute Pool は 600 秒、Warehouse は 60 秒で自動停止する設定です。ただし、Notebook サービスは先に停止してください。

環境全体を削除するのは管理者だけです。`setup/99_teardown.sql` の `[3 Delete / 削除]` はデータベース `DETECTION_ML_STUDY` を削除し、データベース内の共有 Workspace も一緒に削除されます。そのため、共有 Workspace 内のファイルからは実行しないでください。次の手順で、**My Workspace** の SQL ファイルから実行します。

1. `setup/99_teardown.sql` を **Copy to** で My Workspace にコピーします。または、My Workspace で新しい SQL ファイルを作成して内容を貼り付けます。
2. `ACCOUNTADMIN` を使えるロールに切り替えます（各ブロックの先頭で `USE ROLE ACCOUNTADMIN` を実行します）。あわせて、ワークシートの Warehouse を `DETECTION_ML_WH` 以外（例：`COMPUTE_WH` など、使える既存の Warehouse）にします。`[3 Delete / 削除]` はデータベース、Compute Pool、EAI、ロールの順に削除し、`DETECTION_ML_WH` を最後に削除します。ブロックは `SHOW` の結果を読むために Warehouse を使うため、削除対象の Warehouse を選んだままにしないでください。
3. 各ブロックを選択し、**Run selected**（Cmd+Return / Ctrl+Enter）で次の順に実行します。ファイル全体を上から実行しても構いません。
   - `[1 Stop / 停止]`
   - `[2 Check / 確認]`
   - `[3 Delete / 削除]`（取り消せません）

## 7. よくある問題

| 症状 | 対処 |
|---|---|
| Workspace が見えない | `DETECTION_ML_ROLE` に切り替え、管理者からロールを付与されているか確認します。 |
| 共有 Workspace で Notebook を実行できない | アカウントのセッションポリシーが副ロールを禁止していると、共有 Workspace では Notebook を実行できません。[どの Workspace を使うか](#どの-workspace-を使うか) のとおり、個人の Workspace（My Workspace）にファイルをコピーまたはアップロードして実行します。 |
| 前提チェックで止まる | エラーに示された先行モジュールを実行します。 |
| AI 関数でエラーになる | 権限、モデルの利用可否、リージョンを確認します。04b のメッセージとトラブルシューティングを参照してください。 |
| パッケージまたは API の版でエラーになる | 上記の Container Runtime の版の注意を確認し、必要な場合だけ PyPI EAI を使って追加します。 |
| アイドル中のサービスが課金され続ける | **Connected** からサービスを **Suspend** します。 |

詳しくは[トラブルシューティング](../../docs/ja/troubleshooting.md)と[コストと所要時間](../../docs/ja/cost.md)を参照してください。
