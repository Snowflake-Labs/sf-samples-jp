> [!IMPORTANT]
> 
> **Disclaimer / 免責事項**
> 
> This application is not part of the Snowflake Service and is governed by the terms in LICENSE, unless expressly agreed to in writing. You use this application at your own risk, and Snowflake has no obligation to support your use of this application.
> 
> （参考訳）本アプリケーションは Snowflake Service の一部ではなく、書面による明示的な合意がない限り LICENSE の条件に従います。本アプリケーションの利用はご自身の責任で行うものとし、Snowflake は本アプリケーションの利用に関していかなるサポート義務も負いません。
> **※ この日本語訳は参考であり、必ず上記英文を確認してください。**
> 
> [Read more](../../LEGAL.md)

# ML/AI による異常検知・違反検知・不正検知と MLOps ハンズオン

[English](README.en.md)

合成データを使い、異常検知、不正検知、テキストの違反判定、および継続的なモデル運用を実装します。Snowsight の Workspace Notebook を主経路として、検知結果を人の確認と改善へつなげる一連の流れを扱います。

作成者: [@sfc-gh-yshibui](https://github.com/sfc-gh-yshibui)

本書は 2026 年 11 月時点の情報に基づきます。2026-12-01 に環境を作り直し、00〜07 をローカル Jupyter の `FULL` で日本語版・英語版とも確認しました（Workspace のヘッドレス実行は 2026-11-19 の確認です。詳細は「動作確認の状況」）。機能の提供状況、料金、利用可能なモデルは変更され得るため、利用前に [Snowflake 公式ドキュメント](https://docs.snowflake.com/) と [機能の提供状況と前提条件](docs/ja/design/requirements.md) を確認してください。

## 言語 / Language

日本語版と英語版は、同じハンズオンのデータと手順を言語に合わせて使い分けられます。

| 対象 | 使い分け |
|---|---|
| Notebook | 日本語版は `notebooks/ja/`、英語版は `notebooks/en/` を開きます（案内は [notebooks/README.md](notebooks/README.md)）。各 Notebook の `LANG` が共通表示を切り替えます。 |
| 問い合わせ文と 04b | 00 は日本語と英語の問い合わせデータを作成し、04b は `LANG` に応じてデータ、プロンプト、結果テーブルを切り替えます。 |
| レビュー画面 | Streamlit のサイドバーで「日本語」または「English」を選択します。アプリの URL の末尾に `?streamlit-lang=en` を付けて開くと、最初から英語で表示されます。 |
| コードと文書 | Notebook 以外のコードコメントは英語です。公開文書は、日本語版を `docs/ja/`、英語版を `docs/en/` に同じ構成で置いています（案内は [docs/README.md](docs/README.md)）。 |

## このハンズオンで分かること

- ラベルの有無・量とデータ形式から、教師なし学習、教師あり学習、AutoEncoder、LLM の使い分けを説明できます。
- ラベルなしの時系列・多変量データに対して、統計手法と機械学習で異常候補を作り、Precision、Recall、PR-AUC、アラート件数で比較できます。
- 不均衡な取引データを時間順に分割して不正検知モデルを学習し、Model Registry への登録とバッチ推論を実行できます。
- 混同行列、Precision、Recall、F1、PR-AUC、FP/FN の期待コストから、業務に合う閾値を選べます。
- 画像の AutoEncoder で製品外観の異常候補を再構成誤差（reconstruction error）と誤差マップ（error map）で確認し、テキストの違反候補と判定理由を Cortex AI 関数で扱えます。
- レビューキュー、ダブルチェック、確定ラベル、再学習を組み合わせた Human-in-the-Loop（HITL）を設計できます。
- 学習、登録、昇格、定期スコアリング、監視、再学習、ロールバックを含む MLOps の運用ループを構築できます。
- LLM の判定関数を版管理し、版付きの評価データセット、ホールドアウト（holdout）、業務指標、費用のゲートで Evaluate / Optimize / 昇格 / ロールバックを運用できます。

## 対象者と前提

SQL の基本と、pandas を読める程度の Python の基本を想定します。機械学習の実務経験は必須ではありません。対象はデータエンジニア、データサイエンティスト、アナリスト、SE など、ログ、取引、問い合わせ文から確認すべき候補を見つけたい方です。

| 項目 | 前提 |
|---|---|
| エディション | Enterprise Edition 以上を推奨します。ML Lineage（06）は Enterprise Edition が必要です。Standard Edition での Feature Store、Experiment Tracking、Model Monitor の利用可否は未確認です。 |
| リージョン | AWS、Azure、GCP の商用リージョンが対象です。04b の既定モデル `llama3.3-70b` は AWS US West 2、または `CORTEX_ENABLED_CROSS_REGION` が `ANY_REGION`、`AWS_GLOBAL`、`AWS_US` の場合に利用できます。使えない場合はノートブックの `LLM_MODEL` を利用可能なモデルへ変更します。 |
| トライアル | そのままでは完走できない可能性が高いです。External Access Integration（EAI）は使えず、AI 機能はクレジットカードを登録するまで無効です。Compute Pool、Notebooks in Workspaces、ML Jobs、Artifact Repository の可否は未確認です。 |
| 管理者 | 初回だけ `ACCOUNTADMIN` または同等の権限が必要です。ロール、Compute Pool、EAI、`EXECUTE TASK`、`EXECUTE ALERT` を設定します。 |
| 実施者 | 管理者が作成した `DETECTION_ML_ROLE` を使います。個人のアカウントでは、同じ人が管理者と実施者を兼ねられます。 |
| ローカル環境（任意） | Python 3.11 だけを対象にしています（`pyproject.toml` の `requires-python` は `>=3.11,<3.12`。Python 3.12 では `uv.lock` と異なる版の numpy と xgboost に解決されるため、検証していません）。Python は uv が用意します。 |
| Workspace | コマンド 1 つのセットアップは、日本語版・英語版の共有 Workspace を作ります。手動のセットアップでは個人の Workspace を使います。使い分け、Publish の注意、副ロール（secondary roles）を禁止するセッションポリシーの制約は、[notebooks/ja/README.md](notebooks/ja/README.md#どの-workspace-を使うか) に 1 か所でまとめています。 |
| モデルとパッケージ | 07 は `llama3.1-8b`、`claude-haiku-4-5`、改善案を作るモデル（reflection model）の `claude-sonnet-4-6` を使います。クロスリージョン設定と Model RBAC を確認してください。OpenAI モデルは必須ではなく、この検証環境ではクロスリージョン設定のため利用できませんでした。Container Runtime に必要なパッケージがない場合だけ、EAI または Artifact Repository を使って追加します。 |

Workspace の `.ipynb` は Container Runtime と Compute Pool で実行します。Notebook サービスの既定のアイドルタイムアウトは 24 時間です。サービス作成時は短い値を選び、利用後は停止してください。詳細は [requirements.md](docs/ja/design/requirements.md) と [privileges.md](docs/ja/design/privileges.md) を参照してください。

## 全体像

```mermaid
flowchart LR
  S00["00 データ準備"] --> M01["01 教師なし異常検知"]
  S00 --> M02["02 教師あり不正検知"]
  M02 --> M03["03 評価指標と閾値"]
  S00 --> M04A["04a AutoEncoder"]
  S00 --> M04B["04b LLM 違反判定"]
  S00 --> M07["07 LLMOps"]
  M04B -.推奨.-> M07
  M02 --> M05["05 Human-in-the-Loop"]
  M02 --> M06["06 MLOps"]
  M05 --> M06
  M06 --> Z99["99 後片付け"]
```

## モジュールと実行順序

最初に `notebooks/ja/00_setup_data.ipynb`（英語版は `notebooks/en/00_setup_data.ipynb`）を実行してください。01、04a、04b、07 は 00 の後なら個別に実行できます。07 は 04b の後を推奨します。03 は 02 が作るスコアを、05 は 02 のスコアを、06 は 02 と 05 の結果を使います。

| モジュール | テーマ | 題材 | 使う Snowflake の機能 | 所要時間の目安（FULL。日本語版 / 英語版） | 日本語 | English |
|---|---|---|---|---|---|---|
| 00 | データ準備 | 利用量、決済、問い合わせ文の合成データ | Warehouse、Snowpark | 56 秒 / 57 秒 | [`notebooks/ja/00_setup_data.ipynb`](notebooks/ja/00_setup_data.ipynb) | [`notebooks/en/00_setup_data.ipynb`](notebooks/en/00_setup_data.ipynb) |
| 01 | 教師なし異常検知 | 日次利用量の異常 | `SNOWFLAKE.ML.ANOMALY_DETECTION`、Z スコア、Isolation Forest、LOF、ML Jobs | 258 秒 / 248 秒 | [`notebooks/ja/01_anomaly_detection.ipynb`](notebooks/ja/01_anomaly_detection.ipynb) | [`notebooks/en/01_anomaly_detection.ipynb`](notebooks/en/01_anomaly_detection.ipynb) |
| 02 | 教師あり不正検知 | カード決済の不正リスク | XGBoost、Model Registry、SQL バッチ推論 | 80 秒 / 94 秒 | [`notebooks/ja/02_fraud_detection.ipynb`](notebooks/ja/02_fraud_detection.ipynb) | [`notebooks/en/02_fraud_detection.ipynb`](notebooks/en/02_fraud_detection.ipynb) |
| 03 | 評価指標と閾値 | 02 のリスクスコア | SQL 集計、評価関数 | 7 秒 / 7 秒 | [`notebooks/ja/03_metrics_and_threshold.ipynb`](notebooks/ja/03_metrics_and_threshold.ipynb) | [`notebooks/en/03_metrics_and_threshold.ipynb`](notebooks/en/03_metrics_and_threshold.ipynb) |
| 04a | AutoEncoder | 製品画像の外観異常 | PyTorch、ML Jobs、Model Registry | 125 秒 / 124 秒 | [`notebooks/ja/04a_autoencoder.ipynb`](notebooks/ja/04a_autoencoder.ipynb) | [`notebooks/en/04a_autoencoder.ipynb`](notebooks/en/04a_autoencoder.ipynb) |
| 04b | LLM 違反判定 | 日本語・英語の問い合わせ文 | `AI_FILTER`、`AI_CLASSIFY`、`AI_COMPLETE`、`AI_COUNT_TOKENS` | 59 秒 / 48 秒 | [`notebooks/ja/04b_llm_compliance.ipynb`](notebooks/ja/04b_llm_compliance.ipynb) | [`notebooks/en/04b_llm_compliance.ipynb`](notebooks/en/04b_llm_compliance.ipynb) |
| 05 | Human-in-the-Loop | レビューキューと再学習 | SQL、Streamlit in Snowflake、ML Jobs | 262 秒 / 183 秒 | [`notebooks/ja/05_human_in_the_loop.ipynb`](notebooks/ja/05_human_in_the_loop.ipynb) | [`notebooks/en/05_human_in_the_loop.ipynb`](notebooks/en/05_human_in_the_loop.ipynb) |
| 06 | MLOps | 不正検知モデルの継続運用 | Feature Store、Experiment Tracking、Model Registry、Task、Model Monitor、Alert、ML Lineage | 355 秒 / 290 秒 | [`notebooks/ja/06_mlops.ipynb`](notebooks/ja/06_mlops.ipynb) | [`notebooks/en/06_mlops.ipynb`](notebooks/en/06_mlops.ipynb) |
| 07 | LLMOps | 問い合わせ判定の評価、改善、昇格、ロールバック | AI 関数、Datasets、AI Function Evaluation / Optimization、Experiments | 393 秒 / 354 秒 | [`notebooks/ja/07_llmops.ipynb`](notebooks/ja/07_llmops.ipynb) | [`notebooks/en/07_llmops.ipynb`](notebooks/en/07_llmops.ipynb) |
| 99 | 後片付け | 作成したリソースの停止・削除 | SQL | 実行対象を確認してから実行 | [`setup/99_teardown.sql`](setup/99_teardown.sql) | [`setup/99_teardown.sql`](setup/99_teardown.sql) |

所要時間は、2026-12-01 に `CPU_X64_M` の新規環境で、ローカル Jupyter から日本語版・英語版をそれぞれ `FULL` で実行した、ノートブック全体の実測値です（Python 3.11.6、`snowflake-ml-python` 2.7.0、`xgboost` 3.2.0）。ML Job のコールドスタートを含み、実行ごとに数十秒変わることがあります。07 は Optimize の探索結果で変わり、実行ごとに揺れます。値は [コストと所要時間](docs/ja/cost.md) の §3.1 と同じです。

Snowsight の Workspace（`RUNTIME 'V3-CPU-PY3.12'`）でヘッドレス実行した `FULL` の秒数は次のとおりです（2026-11-19。コンテナの開始を含みます。日本語版は 00〜07、英語版は 04a・04b・07 だけ実行しました。2026-12-01 の再実行では実行していません）。

| Workspace ヘッドレス（FULL） | 00 | 01 | 02 | 03 | 04a | 04b | 05 | 06 | 07 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 日本語版 | 235 秒 | 352 秒 | 205 秒 | 107 秒 | 214 秒 | 143 秒 | 306 秒 | 432 秒 | 480 秒 |
| 英語版 | 未実行 | 未実行 | 未実行 | 未実行 | 225 秒 | 138 秒 | 未実行 | 未実行 | 505 秒 |

`RUN_MODE` は 01、04a、04b、05、07 にあります。07 の `LIGHT` は候補モデルと評価件数を縮小しますが、Optimize は非同期で実行し、状態確認セルを再実行できます。00、02、03、06 には `RUN_MODE` がなく、毎回同じ処理（06 の Task グラフを含む）を実行します。`LIGHT` は 2026-12-01 の再実行では測っていません。2026-11-10 に測った `LIGHT` の値（04a は旧表形式、07 は未計測）は [コストと所要時間](docs/ja/cost.md) の §2 を参照してください。

## セットアップ

### 手順 1: リポジトリを取得する

リポジトリを clone するか、ZIP をダウンロードし、`handson/detection-with-ml/` を使用します。

```bash
git clone https://github.com/Snowflake-Labs/sf-samples-jp.git
cd sf-samples-jp/handson/detection-with-ml
```

### 管理者向けの推奨: コマンド 1 つでセットアップする

手順 2 から手順 3 までを、`scripts/setup_environment.py` 1 つで実行できます。管理者用 SQL の実行、データの生成とロード、日本語版・英語版の共有 Workspace の作成とアップロード（公開）、レビュー画面のデプロイまでを順に行い、オブジェクトは削除（DROP）しませんが、再実行すると次のものが変わります。同期対象のフォルダにある Workspace 上のファイルのうち、リポジトリに無いものは削除され（prune。`--no-prune` で無効化）、リポジトリにあるファイルは上書きされます。

データの段階（`RAW`、`FEATURES`、結果・レビュー・監視のテーブル）は、データがすでに揃っていて（行数が期待どおりで）結果テーブルに行がないときは、作り直さずに確認だけを行います。他のモジュールの結果（`RESULTS.FRAUD_SCORES`、`RESULTS.INQUIRY_JUDGEMENTS(_EN)`）が残っている環境では停止します。作り直してよいときだけ `--confirm-reset` を付け、作り直したくないときは `--skip-data` で省略します。`--confirm-reset` を付けると、`RAW` と `FEATURES` は同じデータ（乱数シード 42）で作り直されます。`RESULTS`・`REVIEW`・`MONITORING` は、[`setup/02_tables.sql`](setup/02_tables.sql) で `CREATE OR REPLACE` を使うもの（不正スコア `RESULTS.FRAUD_SCORES`、04b の判定結果 `RESULTS.INQUIRY_JUDGEMENTS(_EN)`、ビュー `REVIEW.LABELS`）だけが作り直されます。`CREATE TABLE IF NOT EXISTS` を使うもの（レビューキューとレビュー結果、推論ログ、指標の履歴、昇格ログ、04a の `RESULTS.AE_IMAGE_*`、07 の表など）は、作り直されず中身が残ります。作り直された結果テーブルに合わせて、使うモジュール（02 以降）を順に実行し直してください。すべて初期化して最初からやり直すときは、`setup/99_teardown.sql` で削除してから実行します。学習者がすでに使っている環境では、`--skip-data --no-prune` を付けてください。

前提：リポジトリを取得済みで、[認証](#認証) の手順（uv のインストール、鍵ペアの作成と登録、`connections.toml` の接続）を済ませていること。接続したユーザーが `ACCOUNTADMIN` を使え、管理者用 SQL の衝突確認に使える既存の Warehouse（例: `COMPUTE_WH`）があること。

```bash
uv sync
export SNOWFLAKE_CONNECTION_NAME=<your_connection>
export SNOWFLAKE_PRIVATE_KEY_FILE=<path_to_private_key>
uv run python scripts/setup_environment.py --dry-run --admin-warehouse <warehouse>   # 計画だけを表示する（接続しない）
uv run python scripts/setup_environment.py --admin-warehouse <warehouse>             # 実行する
```

| オプション | 内容 |
|---|---|
| `--lang ja\|en\|both` | 作成する共有 Workspace。既定は `both`（`DETECTION_ML_STUDY.PUBLIC.DETECTION_ML_JA` と `DETECTION_ML_EN`）。名前は `--workspace-ja`、`--workspace-en` で変更できます。 |
| `--with-pypi` | `setup/01a_admin_pypi_access.sql` も実行します（PyPI から追加パッケージを取得する場合のみ）。 |
| `--skip-admin`、`--skip-data`、`--skip-workspaces`、`--skip-app` | 該当する段階を省きます。 |
| `--admin-warehouse <warehouse>` | 管理者用 SQL の衝突確認に使う、既存の Warehouse。省略すると環境変数 `SNOWFLAKE_WAREHOUSE` を使います。`--skip-admin` または `--dry-run` のときは不要です。 |
| `--dry-run` | 実行する計画だけを表示し、Snowflake には接続しません。 |
| `--confirm-reset` | データの段階で、他のモジュールの結果テーブルに行がある場合も作り直すことを許可します（既定は停止。データが揃っていて結果テーブルが空なら、指定しなくても作り直さず確認だけを行います）。`RAW` と `FEATURES` が作り直され、`CREATE OR REPLACE` の結果テーブルの行が消えます。 |
| `--no-prune` | Workspace から、リポジトリに無いファイルを削除しません（既定は削除します）。 |
| `--force` | Workspace に未公開の変更（ライブバージョン。誰かが作業中の内容）があっても同期します。既定では、未公開の変更があると同期を止め、終了コード 2 で終わります。作業中の内容が公開または削除されるため、確実なときだけ使ってください。 |
| `--admin-role`、`--role` | 管理者用 SQL を実行するセッションの最初のロール（既定 `ACCOUNTADMIN`）と実施者のロール（既定 `DETECTION_ML_ROLE`）。管理者用 SQL は自分で `USE ROLE ACCOUNTADMIN` を実行するため、`ACCOUNTADMIN` が必要です。`--admin-role` で別のロールを選ぶことはできません。実施者の段階は `DETECTION_ML_ROLE` で実行するので、Workspace の所有者も `DETECTION_ML_ROLE` になります。 |

実行後、Workspace ごとに、最初に開くファイルとその Snowsight の URL が表示されます（URL の形式は公式ドキュメントに記載がないため best effort です。開けない場合は、Workspace でファイルの **Share » Copy URL** を使ってください。URL は画面に表示するだけで、ファイルには保存しません）。`--dry-run` では `--admin-warehouse` は不要です。実施者は Snowsight で Workspace を開き、日本語は [`notebooks/ja/README.md`](notebooks/ja/README.md)、英語は [`notebooks/en/README.md`](notebooks/en/README.md) の案内に従って進めます。Workspace には、ノートブックのほか `README.md`、`README.en.md`、`docs/` もアップロードされます。

### 手順 2: 管理者が初期設定を行う

Snowsight で SQL ファイルまたはワークシートを開き、`setup/01_admin_setup.sql` を `ACCOUNTADMIN` で上から順に実行します。この SQL の衝突確認には Warehouse が必要なため、実行前に使用可能な Warehouse（例: `COMPUTE_WH`）を選択してください。`DETECTION_ML_WH` はこの時点ではまだ作成されていません。ローカルから実行する場合は、`SNOWFLAKE_WAREHOUSE=<warehouse> uv run python scripts/run_sql.py setup/01_admin_setup.sql` を使います。個人のアカウントでは、同じ人が管理者と実施者を兼ねられます。

| 名前 | 用途 |
|---|---|
| `DETECTION_ML_ROLE` | 実施者用の専用ロール |
| `DETECTION_ML_STUDY` | ハンズオン用のデータベース。`RAW`、`FEATURES`、`MODELS`、`RESULTS`、`REVIEW`、`MONITORING`、`PIPELINES` を含みます。 |
| `DETECTION_ML_WH` | SQL、Snowpark、推論用の XSMALL Warehouse。`AUTO_SUSPEND = 60` です。 |
| `DETECTION_ML_POOL` | Notebook と ML Jobs 用の CPU Compute Pool。インスタンスは `CPU_X64_M`、1 から 3 ノード、`AUTO_SUSPEND_SECS = 600` です。 |
| `DETECTION_ML_STUDY.MODELS.JOB_STAGE` | ML Jobs のコードと成果物用の Stage |

追加パッケージを PyPI から取得する必要がある場合だけ、管理者は `setup/01a_admin_pypi_access.sql` も実行します。Container Runtime のプリインストール済みパッケージで足りる場合、通常この手順は不要です。トライアルアカウントでは EAI を作成できません。

### 手順 3: 実施者が Workspace を準備する

1. ロールを `DETECTION_ML_ROLE` に切り替えます。
2. 個人の Workspace を作成します（共有 Workspace との違いは [notebooks/ja/README.md](notebooks/ja/README.md#どの-workspace-を使うか) を参照してください）。
3. `README.md`、`README.en.md`、`docs/`（`docs/ja/` と `docs/en/` を含む）、`notebooks/`（`notebooks/ja/` と `notebooks/en/`、およびそれぞれの `README.md` を含む）、`common/`、`jobs/`、`data/`、`setup/`、`pipelines/`、`monitoring/`、`review_app/` を、フォルダ構成を保ったままアップロードします。パッケージを追加する可能性がある場合は、`requirements.txt` も同じ階層に置きます（日本語版・英語版ノートブックのコメントアウトされた `!pip install -q -r ../../requirements.txt` が参照します）。
4. `notebooks/ja/`（日本語）または `notebooks/en/`（英語）のノートブックを開き、Container Runtime、Compute Pool `DETECTION_ML_POOL`、Warehouse `DETECTION_ML_WH` を選びます。
5. Notebook サービスのアイドルタイムアウトを短く設定します。既定は 24 時間で、その間も課金されます。

この手順は、上の `scripts/setup_environment.py` を使わない場合の手動の代替です。管理者は、`uv run python scripts/sync_workspace.py --workspace <DB>.<SCHEMA>.<WORKSPACE>` で共有 Workspace にファイルを配置することもできます（旧レイアウトのファイルを Workspace から取り除くには `--prune` を付けます）。既定の Workspace は `DETECTION_ML_STUDY.PUBLIC.DETECTION_ML_JA` です。Workspace は実行したロールが所有するため、`SNOWFLAKE_ROLE=DETECTION_ML_ROLE` を付けて実行してください（別のロールで実行すると警告が出ます。その場合、参加者には `GRANT READ/WRITE ON WORKSPACE ...` が必要です）。

Git から Workspace を作る方法もありますが、API Integration が必要です。Snowsight の画面表記は変わることがあるため、[Workspace Notebook の公式ドキュメント](https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-compute-setup) も確認してください。

### 手順 4: ノートブックを順に実行する

`notebooks/ja/00_setup_data.ipynb`（日本語。英語版は `notebooks/en/00_setup_data.ipynb`）から開始し、[モジュールと実行順序](#モジュールと実行順序) の依存関係に従って実行します。各ノートブックは上から順に実行します。データは乱数シード 42 で生成され、外部データセットは使いません。

### 手順 5: ローカルで実行する（任意、開発者向け）

ローカルの Jupyter 実行は、Workspace を使えない場合の任意の経路です。パッケージ管理には [uv](https://docs.astral.sh/uv/) を使います。依存関係は `pyproject.toml` に、動作確認した版は `uv.lock` に記録してあり、`uv sync` で同じ環境を再現できます（Python 3.11 のみ。`.python-version` で指定）。`xgboost` 3.2.0 と `plotly` 7.1.0 は `pyproject.toml` と `requirements.txt` で、`torch` 2.15.0 は `pyproject.toml` で版を固定しています（`requirements.txt` は Container Runtime の `torch` を置き換えないよう固定しません）。[認証](#認証) の手順で鍵ペア認証を設定してから、`.venv` を使うローカル Jupyter 環境で `notebooks/ja/` または `notebooks/en/` のノートブックを開き、上から順に実行してください。

```bash
uv sync                      # .venv を作り、uv.lock の版でインストールする
export SNOWFLAKE_CONNECTION_NAME=<your_connection>
export SNOWFLAKE_PRIVATE_KEY_FILE=<path_to_private_key>
export SNOWFLAKE_ROLE=DETECTION_ML_ROLE
```

`<your_connection>` は `connections.toml` に定義した接続名（account と user を読みます）、`<path_to_private_key>` は秘密鍵のパスに置き換えます。認証には JWT の鍵ペアを使います（手順は次の「認証」）。ローカル実行は Workspace の主経路を置き換えるものではありません。

## 認証

ローカルから Snowflake に接続するとき（コマンド 1 つのセットアップ、`scripts/run_sql.py`、`scripts/sync_workspace.py`、ローカルの Jupyter）は、パスワードやブラウザの SSO ではなく、**鍵ペア認証（JWT）** を使います。OS のキーチェーンも使いません。Snowsight の Workspace Notebook で実行するだけなら、この節は不要です。

### 1. uv をインストールする

[uv の公式ドキュメント](https://docs.astral.sh/uv/getting-started/installation/) に従ってインストールします。macOS / Linux の例です。

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
uv --version
```

リポジトリのフォルダ（`handson/detection-with-ml/`）で `uv sync` を実行すると、`.venv` が作られ、`uv.lock` の版でパッケージがインストールされます。必要な Python（3.11）は uv が取得します。

### 2. 鍵ペアを作る

```bash
mkdir -p ~/.snowflake
openssl genrsa 2048 | openssl pkcs8 -topk8 -inform PEM -out ~/.snowflake/rsa_key.p8 -nocrypt
openssl rsa -in ~/.snowflake/rsa_key.p8 -pubout -out ~/.snowflake/rsa_key.pub
chmod 600 ~/.snowflake/rsa_key.p8
```

手順を単純にするため、暗号化しない秘密鍵を作ります。秘密鍵（`rsa_key.p8`）は他人に渡さず、リポジトリにも置かないでください。詳しくは [鍵ペア認証の公式ドキュメント](https://docs.snowflake.com/en/user-guide/key-pair-auth) を参照してください。

### 3. 公開鍵を Snowflake のユーザーに登録する

公開鍵の本文（`-----BEGIN PUBLIC KEY-----` と `-----END PUBLIC KEY-----` の行を除いた部分）を取り出します。

```bash
grep -v "PUBLIC KEY" ~/.snowflake/rsa_key.pub | tr -d '\n'
```

Snowsight のワークシートで、ユーザーを変更できるロール（例: `SECURITYADMIN`）で次を実行します。`<your_user>` は接続に使うユーザー名です。

```sql
ALTER USER <your_user> SET RSA_PUBLIC_KEY = '<公開鍵の本文>';
DESC USER <your_user>;   -- RSA_PUBLIC_KEY_FP に値が表示されれば登録できています
```

### 4. 接続を `connections.toml` に定義する

`~/.snowflake/connections.toml` に、接続名とアカウントを書きます。値は自分の環境のものに置き換えてください。ファイルの権限は `chmod 600 ~/.snowflake/connections.toml` で自分だけが読める設定にします。

```toml
[your_connection]
account = "<your_organization>-<your_account>"
user = "<your_user>"
```

ハンズオンのコードは、この接続から `account`、`user`、`role` を読み、認証方式は JWT と秘密鍵に上書きします（パスワードや SSO の設定があっても使いません）。

### 5. 環境変数を設定して接続を確かめる

```bash
export SNOWFLAKE_CONNECTION_NAME=your_connection
export SNOWFLAKE_PRIVATE_KEY_FILE=~/.snowflake/rsa_key.p8
export SNOWFLAKE_ROLE=DETECTION_ML_ROLE   # 管理者がロールを作成した後に設定します
uv run python -c "from snowflake.snowpark import Session; from common.session import local_connection_config as c; print(Session.builder.configs(c()).create().sql('SELECT CURRENT_ROLE()').collect())"
```

環境変数を設定しないときの既定値は、接続名 `DETECTION_ML`、秘密鍵 `~/.snowflake/rsa_key.p8` です。`SNOWFLAKE_ROLE` を設定しない場合は、接続に定義したロール（またはユーザーの既定のロール）が使われます。管理者がロール `DETECTION_ML_ROLE` を作成する前（[手順 2](#手順-2-管理者が初期設定を行う) の前）は、`SNOWFLAKE_ROLE` を設定せずに確認してください。`秘密鍵が見つかりません` というエラーが出たときは、`SNOWFLAKE_PRIVATE_KEY_FILE` のパスを確認します。

## 作成される主なオブジェクト

- 04a: `RAW.INSPECTION_IMAGES`、`RESULTS.AE_IMAGE_SCORES`、`RESULTS.AE_IMAGE_RECON_SAMPLES`、Model Registry の `INSPECTION_AE`。
- 07: `RAW.INQUIRIES_NEW(_EN)`、`RESULTS.LLM_JUDGEMENTS(_EN)`、`REVIEW.LLM_REVIEW_QUEUE(_EN)`、AI 関数 `MODELS.JUDGE_INQUIRY_V1` / `_V2` / `_PROD`（英語版は `_EN`）、Datasets `INQUIRY_DEV_DS` / `INQUIRY_HOLDOUT_DS`（英語版は `_EN`）、UDF `LLMOPS_BUSINESS_SCORE(_EN)`、Experiments `LLMOPS_EVAL_*` / `LLMOPS_OPT_*`。

## コストと後片付け

課金に注意する主な対象は、Notebook サービスのアイドル状態、Compute Pool、ML Jobs、Warehouse、Cortex AI 関数、Task、Alert、Model Monitor、Streamlit です。07 はサーバーレス Experiment と Cortex トークンの 2 つのメーターで課金され、2026-11-19（JST）の FULL 実測はサーバーレスが英語 0.208、日本語 0.214 クレジットでした。推論トークンは、言語ごとの実行で約 1.1 クレジットです（言語別に分離できない部分を含みます）。2026-12-01 の再実行では、英語版のサーバーレス Experiment の履歴は反映済みで 0.0836 クレジット、日本語版は履歴が反映される前だったためクレジットは出ておらず、推論トークンは日本語が約 1.04、英語が約 0.78 クレジットでした。`LIGHT` モードを使い、アイドルタイムアウトを短くし、不要になった Compute Pool と定期実行を止めてください。詳しくは [コストと所要時間](docs/ja/cost.md) を参照してください。

作業を一時停止する場合は `setup/99_teardown.sql` の[1 Stop / 停止]を実行します。[2 Check / 確認]で `DETECTION_ML_` で始まる対象だけであることを確認した後、環境を完全に削除する場合にだけ[3 Delete / 削除]を実行します。削除は取り消せない操作です。

[3 Delete / 削除]はデータベース `DETECTION_ML_STUDY` を削除し、その中の共有 Workspace も一緒に削除されます。そのため、`setup/99_teardown.sql` は共有 Workspace 内のファイルからではなく、**My Workspace** の SQL ファイルから実行します（**Copy to** で `setup/99_teardown.sql` を My Workspace にコピーするか、新しい SQL ファイルを作成して内容を貼り付けます）。`ACCOUNTADMIN` を使えるロールで、各ブロックを選択して **Run selected**（Cmd+Return / Ctrl+Enter）で順に実行します。各ブロックの先頭で `USE ROLE ACCOUNTADMIN` を実行するため、ブロック単体でも実行できます。

**[3 Delete / 削除] を実行する前に、ワークシートの Warehouse を `DETECTION_ML_WH` 以外（例：`COMPUTE_WH` など、自分が使える既存の Warehouse）にしてください。** このブロックは `SHOW` の結果を読むために Warehouse を使い、`DETECTION_ML_WH` 自体は同じブロックの最後に削除されます。ブロックは、先にすべての対象の印を確認し、1 つでも印が無ければ何も削除せずに止まります。確認が通ると、データベース、Compute Pool、EAI、ロール、Warehouse の順に削除します。

## 動作確認の状況

2026-12-01 に、日本語版と英語版を別々に、`setup/99_teardown.sql` で `DETECTION_ML_*` を削除し、`scripts/setup_environment.py --skip-app --skip-workspaces` で再セットアップ（`validate` は 27/27 OK）してから、ローカル Jupyter の `FULL` で 00〜07 を実行しました。`DETECTION_ML_ROLE` だけで、日本語・英語とも 00〜07 を完走しました。ローカル環境は Python 3.11.6、`snowflake-ml-python` 2.7.0、`xgboost` 3.2.0 でした。07 は日本語・英語ともゲートを通過して V2 を昇格しました（日本語は `V2:ITER_7`、英語は `V2:ITER_2`。英語の出力は再実行のもので、2026-12-01 の別の英語版の実行では Optimize の候補 2 つが失敗してゲートが見送りになりました）。この実行では Workspace の同期は行っていません。2026-11-19 には、両方の Workspace をバックアップして環境を再作成し、日本語・英語の Workspace へのファイル同期とレビュー画面のデプロイまで確認しました。

Workspace ランタイムも、`DETECTION_ML_ROLE` だけで Notebook Project を作成し、`EXECUTE NOTEBOOK PROJECT`、`RUNTIME 'V3-CPU-PY3.12'`、Compute Pool `DETECTION_ML_POOL`、Warehouse `DETECTION_ML_WH` を使って検証しました。日本語は 00〜07、英語は 04a・04b・07 が成功しました。ランタイムのプローブ値は Python 3.12.16、`snowflake-ml-python` 2.5.0、`xgboost` 3.3.0 です。`EXECUTE NOTEBOOK PROJECT` のセル出力は SQL で取得できないため、この検証は完走の確認であり、出力数値の一致は確認していません。Notebook Project は現在 Code Bundle と呼ばれ、この方式は CI のような任意のヘッドレス検証経路です。`RUNTIME 'V3-CPU-PY3.12'` は動作しましたが、`'V3.0-CPU-PY3.12'` は動作しませんでした（2026-11-19 の観測）。

未確認なのは、英語の 00〜03・05・06 の Workspace 実行、Snowsight のブラウザでの対話操作（学習者の主経路）、トライアルアカウントと Standard Edition での動作です。ランタイム差は 2026-11-19 に実測済みで、そのときは 02 の V1 が Workspace ランタイムで最初に登録されたため、その後のローカル結果にも影響しました。2026-12-01 の再実行では、V1 はローカル環境で登録しました。数値と差異の詳細は [実行結果の要約](docs/ja/results/summary.md) を参照してください。

### Snowsight での対話実行を確認する（未確認の項目）

学習者の主経路である「Snowsight の Workspace Notebook を対話で実行する」操作は、上のとおりヘッドレス実行でしか確認していません。公開前または初めて使うときに、次の手順で確認し、気づいた差異は Issue などで共有してください。

1. `DETECTION_ML_ROLE` に切り替え、共有 Workspace `DETECTION_ML_JA` を開きます（[notebooks/ja/README.md](notebooks/ja/README.md) の手順 1〜3）。
2. `notebooks/ja/00_setup_data.ipynb` を、Container Runtime、Compute Pool `DETECTION_ML_POOL`、Warehouse `DETECTION_ML_WH` で、上から順に実行します。
3. 00 から 07 まで順に実行し、チェックポイントのセルが通ること、Plotly のグラフと日本語の表示が崩れないこと、05 のレビュー画面と 06 の Task グラフ・Model Monitor・Alert の画面が開くことを確認します。
4. 英語版は `DETECTION_ML_EN` で同じ手順を繰り返します。
5. 確認後に、作成したサービスと Task・Alert・Model Monitor を停止します（「コストと後片付け」）。

## ドキュメント

文書は `docs/ja/（日本語）と `docs/en/`（英語）に、同じ構成・同じファイル名で置いています。英語版 README からは英語版の文書を参照してください。

| 文書 | 内容 |
|---|---|
| [手法の選び方](docs/ja/concepts/method_selection.md) | ラベル、データ形式、業務要件からの手法選択 |
| [評価指標と閾値の決め方](docs/ja/concepts/metrics_and_thresholds.md) | 混同行列、PR-AUC、期待コスト、レビュー容量 |
| [Human-in-the-Loop の設計](docs/ja/concepts/hitl_design.md) | 帯分け、ダブルチェック、レビューラベル |
| [本番運用のチェックリスト](docs/ja/concepts/mlops_checklist.md) | 昇格、監視、再学習、ロールバック |
| [責任ある利用](docs/ja/concepts/responsible_use.md) | 誤検知、公平性、個人情報、LLM の限界 |
| [機能の提供状況と前提条件](docs/ja/design/requirements.md) | エディション、リージョン、権限、トライアルの制約 |
| [権限設計](docs/ja/design/privileges.md) | 管理者と実施者の必要権限 |
| [実装方式の記録](docs/ja/design/implementation_matrix.md) | 手法ごとの実装方式と理由 |
| [データ設計](docs/ja/design/data_spec.md) | 合成データ、ラベル、特徴量の仕様 |
| [トラブルシューティング](docs/ja/troubleshooting.md) | よくあるエラーと対処 |
| [コストと所要時間](docs/ja/cost.md) | コンピュート、実測時間、削減方法 |
| [実行結果の要約](docs/ja/results/summary.md) | 最終 FULL 実行の主要な数値、FULL と LIGHT の差 |

## フォルダ構成

```text
handson/detection-with-ml/
├── README.md / README.en.md # 日本語 / 英語の入口
├── requirements.txt
├── pyproject.toml / uv.lock / .python-version   # uv によるローカル環境の定義
├── setup/                 # 管理者設定、テーブル、特徴量、後片付け
├── notebooks/             # 00〜07 の Notebook（案内は README.md）
│   ├── ja/                # 日本語版
│   └── en/                # 英語版
├── common/                # 共有の Python モジュール
├── jobs/                  # ML Jobs 用スクリプト
├── review_app/            # Streamlit のレビュー画面
├── pipelines/             # Task グラフの SQL
├── monitoring/            # Model Monitor と Alert の SQL
├── data/                  # 合成データ生成コード
├── docs/                  # 概念、設計、結果、トラブルシューティング（案内は README.md）
│   ├── ja/                # 日本語版
│   └── en/                # 英語版
└── scripts/               # 環境構築、Workspace 同期、SQL 実行
```

## ライセンス

このハンズオンは [Apache License 2.0](../../LICENSE) に従います。使用する主なライブラリのライセンスは次のとおりです。2026-12-01 に、`uv.lock` に記録した版（Python 3.11 の環境）のパッケージメタデータで確認しました。Streamlit は `uv.lock` に含まれないため、PyPI の最新版（1.67.0）のメタデータで確認しました。

| ライブラリ | 確認した版 | ライセンス |
|---|---|---|
| `snowflake-ml-python` | 2.7.0 | Apache-2.0 |
| `snowflake-snowpark-python` | 1.56.0 | Apache-2.0 |
| scikit-learn | 1.9.1 | BSD-3-Clause |
| XGBoost | 3.2.0 | Apache-2.0 |
| PyTorch | 2.15.0 | 複数のライセンスの組み合わせ（Apache-2.0、BSD-2-Clause、BSD-3-Clause、MIT など。同梱物ごとに異なります） |
| pandas | 2.3.3 | BSD-3-Clause |
| NumPy | 2.4.6 | BSD-3-Clause を中心とした複数のライセンスの組み合わせ（0BSD、MIT、Zlib、CC0-1.0 を含みます） |
| Plotly | 7.1.0 | MIT |
| Streamlit | 1.67.0 | Apache-2.0 |

Container Runtime や ML Job のコンテナにはこれと異なる版が入ることがあります。利用する版のライセンスは、各プロジェクトの配布物を参照してください。

データはすべて合成データであり、外部のデータセットは使用していません。
