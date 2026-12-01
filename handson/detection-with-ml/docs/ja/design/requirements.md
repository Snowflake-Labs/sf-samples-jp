# 機能の提供状況と前提条件

[English](../../en/design/requirements.md)

## この文書の位置づけ

この文書は、このハンズオンを利用する方が、必要な Snowflake 機能、アカウント設定、制約を事前に確認するための参考資料です。
記載内容は、2026-11-10 の公式ドキュメントと読み取り専用 SQL の調査、**2026-11-19 の環境再構築と検証**、および 2026-12-01 のローカル FULL の再実行を反映しています。機能の提供状況は変わるため、利用前に公式ドキュメントも確認してください。

- 表記: 「GA」は一般提供（Generally Available）、「Preview」はプレビュー、「未確認」は今回の調査で根拠を得られなかった項目です。「Preview 表示なし」はページに Preview の表示はないものの、GA の告知までは確認していない項目です。
- 権限の詳細は [`privileges.md`](./privileges.md) を参照してください。ブラウザを使わない任意の検証には、最新の公式 Code Bundle ドキュメントを確認してください。

---

## 1. 機能と前提の一覧

| 機能 | 状態（2026-11-10） | 必要なもの | 備考 | 公式ドキュメント |
|---|---|---|---|---|
| Workspaces（Snowsight） | GA（2025-09-11）。共有 Workspace も GA（2026-01-20） | 共有 Workspace の作成: スキーマの OWNERSHIP、または USAGE + `CREATE WORKSPACE` | アカウントのセッションポリシーが副ロール（secondary roles）を禁止していると、**共有 Workspace ではノートブックを実行できない** | https://docs.snowflake.com/en/user-guide/ui-snowsight/workspaces-shared |
| Notebooks in Workspaces | GA。AWS・Azure・GCP の商用リージョンすべて | Compute Pool の USAGE（`ALLOWED_SPCS_WORKLOAD_TYPES` に NOTEBOOK を含むこと。既定は ALL）、Warehouse の USAGE | `.ipynb` は Container Runtime（Compute Pool）でのみ動く。Notebook サービスは**ユーザーごと**に個人データベースに作られ、1 ノードを占有する。**アイドルタイムアウトの既定は 24 時間** | https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-compute-setup |
| （参考）Legacy Notebooks | 廃止中 | - | 2026 年 4 月以降に作成されたアカウントでは作成できない。2026 年 11 月から実行・編集ができなくなる。`snow notebook` コマンドも Legacy 用で非推奨 | https://docs.snowflake.com/en/developer-guide/snowflake-cli/command-reference/notebook-commands/overview |
| Compute Pool（Snowpark Container Services） | GA。AWS・Azure・GCP の商用リージョン（一部例外あり） | 作成: アカウントの `CREATE COMPUTE POOL`（通常は管理者）。利用: USAGE | アカウントには `SYSTEM_COMPUTE_POOL_CPU` / `SYSTEM_COMPUTE_POOL_GPU` が自動で用意される。**トライアルでの可否は未確認**（下記 §3） | https://docs.snowflake.com/en/developer-guide/snowpark-container-services/overview |
| パッケージの追加（External Access Integration） | GA | 管理者による EAI の作成（`SNOWFLAKE.EXTERNAL_ACCESS.PYPI_RULE`）と USAGE の付与 | **トライアルアカウントでは外部ネットワークアクセスが使えない**。代替は Artifact Repository、またはランタイムにプリインストールされたパッケージを使う | https://docs.snowflake.com/en/user-guide/admin-trial-account |
| パッケージの追加（Artifact Repository: `snowflake.snowpark.pypi_shared_repository`） | Preview（Notebooks のパッケージ管理ページの表記） | データベースロール `SNOWFLAKE.PYPI_REPOSITORY_USER`（既定で PUBLIC に付与） | Notebook サービスの作成時に選ぶ。選ぶと EAI 経由のインストールは使われない。トライアルでの可否は未確認 | https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-artifact-repositories |
| Container Runtime のプリインストール | - | - | Container Runtime 3.0（2026-10-27）の CPU 版に `plotly 7.1.0`、`xgboost 3.3.0`、`torch 2.13.0+cpu`、`scikit-learn 1.9.1`、`lightgbm 4.7.0`、`snowflake-ml-python 2.5.0` が含まれる（Python 3.12）。リリースは段階的に適用される | https://docs.snowflake.com/en/developer-guide/container-runtime/release-notes |
| ML Jobs（`snowflake.ml.jobs`） | GA（2025-08-12） | `snowflake-ml-python` 1.26.0 以上。DB・スキーマの USAGE、スキーマの `CREATE SERVICE`、Compute Pool の USAGE、ステージの USAGE（無ければ `CREATE STAGE`） | `pip_requirements` を使う場合は EAI が必要。Code Bundle（`type: ml`）から SQL で投入する方法は Preview | https://docs.snowflake.com/en/developer-guide/snowflake-ml/ml-jobs/access-control-requirements |
| Feature Store | GA（2024-09-25、全リージョン） | 作成者（Producer）: スキーマの `CREATE VIEW` / `CREATE DYNAMIC TABLE` / `CREATE TAG` / `CREATE TABLE` / `CREATE DATASET`、Warehouse の USAGE | データベースロールでは権限を管理できない。内部でタグを使う（オブジェクトタグは Enterprise 機能のため、**Standard Edition で使えるかは未確認**） | https://docs.snowflake.com/en/developer-guide/snowflake-ml/feature-store/rbac |
| Experiment Tracking（`snowflake.ml.experiment`） | GA（2026-02-19） | `snowflake-ml-python` 1.19.0 以上。スキーマの `CREATE EXPERIMENT` | 結果は Snowsight の AI & ML » Experiments で見る。07 が追加で使う SQL の `EXPERIMENT` のページ上の状態は §6.5 を参照 | https://docs.snowflake.com/en/developer-guide/snowflake-ml/experiments |
| Model Registry（バージョン・エイリアス・メトリクス） | GA（2024-05-03） | スキーマの `CREATE MODEL`。推論だけならモデルの USAGE | エイリアスは 1 つのバージョンに 1 つ。メタデータ（メトリクスを含む）は 1 バージョン 100KB まで。**タグはオブジェクトタグ（Enterprise 機能）** | https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/overview |
| Model Monitor（`CREATE MODEL MONITOR`） | Preview 表示なし（GA の告知は未取得） | スキーマの `CREATE MODEL MONITOR`、ソースの SELECT、DB・スキーマ・Warehouse・モデルの USAGE | タイムスタンプ列は `TIMESTAMP_NTZ`、予測・正解列は NUMBER。NULL/NaN や 0〜1 外の確率で失敗・停止する。ベースラインは後から追加できない（作り直し）。集計窓は日単位。1 アカウント 250 個まで。作成・更新ごとと Snowsight のダッシュボード表示で Warehouse を使う | https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/model-observability |
| `SNOWFLAKE.ML.ANOMALY_DETECTION` | Preview 表示なし（GA の告知は未取得） | スキーマの `CREATE SNOWFLAKE.ML.ANOMALY_DETECTION` | 学習時のデータは `SYSTEM$REFERENCE` などで渡す（関数は既定ではデータにアクセスできない）。autocommit が必要 | https://docs.snowflake.com/en/user-guide/ml-functions/anomaly-detection |
| Cortex AI 関数（`AI_CLASSIFY` / `AI_FILTER` / `AI_COMPLETE`） | GA（2025-11-04） | アカウントの `USE AI FUNCTIONS` + データベースロール `SNOWFLAKE.CORTEX_USER`（どちらも既定で PUBLIC に付与） | **セルフサービスのトライアルでは、クレジットカードを登録するまで AI 機能が無効**。`AI_CLASSIFY` / `AI_FILTER`（テキスト）は東京を含む主要リージョンとクロスリージョンで利用可 | https://docs.snowflake.com/en/user-guide/snowflake-cortex/aisql-privileges-and-access |
| `AI_COUNT_TOKENS` | GA（2026-01-27） | 同上 | モデルがリージョンに無くても、すべてのリージョンで呼べる | https://docs.snowflake.com/en/sql-reference/functions/ai_count_tokens |
| クロスリージョン推論（`CORTEX_ENABLED_CROSS_REGION`） | GA | 設定はアカウントパラメータ（ACCOUNTADMIN） | 既定はアカウントにより異なる（2026-03-09 以降の新しい組織は `ANY_REGION`、それ以外は同じクラウド・地域の値など）。データは保存されず、課金はアカウントのリージョン | https://docs.snowflake.com/en/user-guide/snowflake-cortex/cross-region-inference |
| モデル `llama3.3-70b`（04b の `AI_COMPLETE`） | GA（`SHOW CORTEX BASE MODELS`） | - | **リージョン内で動くのは AWS US West 2 のみ。クロスリージョンは `ANY_REGION` / `AWS_GLOBAL` / `AWS_US` のときだけ**。`AWS_JP` / `AWS_APJ` や `DISABLED` の日本のアカウントでは使えない（下記 §2.4） | https://docs.snowflake.com/en/user-guide/snowflake-cortex/aisql-regional-availability |
| Streamlit in Snowflake（Container Runtime） | GA（2026-03-09。商用リージョン。政府・中国リージョンは別） | スキーマの `CREATE STREAMLIT`、Warehouse の USAGE、Compute Pool の USAGE、ソースのステージの READ | `RUNTIME_NAME = 'SYSTEM$ST_CONTAINER_RUNTIME_PY3_11'`（Python 3.11）。所有者の権限で動く。`SYSTEM_COMPUTE_POOL_CPU` なら 1 ノードに 3 アプリ、それ以外の Pool では 1 アプリが 1 ノードを使う。閲覧者が 3 日アクセスしないと停止 | https://docs.snowflake.com/en/developer-guide/streamlit/app-development/runtime-environments |
| Streamlit in Workspaces（Workspace からのデプロイ） | Preview 表示なし（状態は未確認） | Compute Pool の USAGE、**アカウントの既定の Compute Pool の設定**、ユーザーの既定の Warehouse。デプロイ先の `CREATE STREAMLIT` | 共有 Workspace では、デプロイできるのは Workspace の所有者ロールだけ。開発用アプリは 3 時間操作が無いとノードを解放 | https://docs.snowflake.com/en/developer-guide/streamlit/streamlit-in-workspaces/streamlit-in-workspaces-overview |
| Task グラフ（SQL の `CREATE TASK ... AFTER`） | Preview 表示なし | スキーマの `CREATE TASK`、Warehouse の USAGE、**アカウントの `EXECUTE TASK`**（サーバーレスなら `EXECUTE MANAGED TASK`） | このハンズオンは SQL で定義する。Python API は `snowflake.core.task.dagv1`（`DAG` / `DAGTask` / `DAGOperation`）で、`snowflake.core.task.dag` ではない | https://docs.snowflake.com/en/user-guide/tasks-intro |
| Alert（`CREATE ALERT` / `EXECUTE ALERT`） | Preview 表示なし | **アカウントの `EXECUTE ALERT`（ACCOUNTADMIN だけが付与できる）**、スキーマの `CREATE ALERT`、Warehouse の USAGE（サーバーレスなら `EXECUTE MANAGED ALERT`）、条件で読む表の SELECT | 通知を使わず表への INSERT にすれば、通知用の統合は不要 | https://docs.snowflake.com/en/user-guide/alerts |
| ML Lineage（`SNOWFLAKE.CORE.GET_LINEAGE`） | GA（データリネージ。2025-02） | **Enterprise Edition 以上**。`VIEW LINEAGE`（既定で PUBLIC に付与） | `snowflake-ml-python` 1.6.0 以上 | https://docs.snowflake.com/en/developer-guide/snowflake-ml/ml-lineage |
| Code Bundles（ノートブックのヘッドレス実行。旧 Notebook Project） | Compute Pool での実行は GA。Warehouse での実行、`type: ml`、インライン指定（`WITH SPECIFICATION`）、CLI / Python API / REST API は Preview | スキーマの `CREATE CODE BUNDLE`、Code Bundle の USAGE、Warehouse の USAGE と MONITOR、Compute Pool の USAGE、EAI の USAGE | 任意の検証手段です。利用時は最新の公式 Code Bundle ドキュメントを確認します | https://docs.snowflake.com/en/developer-guide/code-bundles/code-bundles |

### アカウントの前提

| 項目 | 結論 | 根拠 |
|---|---|---|
| エディション | **Enterprise Edition 以上を推奨**。ML Lineage（06）は Enterprise 必須。Feature Store と Model Registry のタグはオブジェクトタグ（Enterprise 機能）に依存する可能性があり、Standard Edition での可否は未確認 | ML Lineage・Object tagging のページの Enterprise 表記 |
| リージョン | AWS・Azure・GCP の商用リージョン。04b の `llama3.3-70b` を使うには、AWS US West 2、またはクロスリージョンが `ANY_REGION` / `AWS_GLOBAL` / `AWS_US` であることが必要（それ以外では、ノートブックのパラメータでモデルを差し替える） | §2.4 |
| トライアルアカウント | **そのままでは完走できない可能性が高い**。外部ネットワークアクセス（EAI）が使えず、AI 機能はクレジットカードの登録まで無効です。Snowpark Container Services のチュートリアルには「トライアルアカウントはサポートされない」とあり、Compute Pool 自体の可否は未確認です | §3 |
| 管理者 | 初回のみ ACCOUNTADMIN が必要（ロール、Compute Pool、EAI、`EXECUTE TASK` / `EXECUTE ALERT` の付与） | [`privileges.md`](./privileges.md) |
| 副ロール | 共有 Workspace を使う場合、セッションポリシーで副ロールが禁止されていないこと | Notebooks in Workspaces limitations |

---

## 2. 機能別の詳細

### 2.1 Workspaces と Notebooks in Workspaces

- `.ipynb` は Container Runtime（Compute Pool）でのみ動きます。主経路では **Compute Pool の USAGE が必須**です。Warehouse Runtime は Legacy Notebooks、Workspace の Python ファイル（`.py`）のスケジュール実行、Code Bundle の Warehouse 実行で使われます。出典: https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/python-files-in-workspaces 、https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-migrate
- Notebook サービスはユーザーごとに個人データベース（PDB）に作られます。1 サービスが Compute Pool の 1 ノードを占有し、RUNNING の間は Compute Pool のクレジットが発生します。サービスを停止すると、メモリ上の状態、インストールしたパッケージ、Workspace のファイルシステムに書いたファイルと `/tmp` は消えます。
- アイドルタイムアウトの既定は 24 時間です。サービス作成時は短いタイムアウト（例: 30〜60 分）を選んでください。`NOTEBOOK_VNEXT_IDLE_TIMEOUT_OPTIONS_MINUTES` は ACCOUNTADMIN が設定できますが、アカウント全体に影響するため、このハンズオンでは変更を求めません。
- 共有 Workspace では、セッションポリシーが副ロールを禁止している場合にノートブックを実行できません。コマンド 1 つのセットアップは共有 Workspace を作り、手動のセットアップは個人の Workspace を使います。使い分けは [notebooks/ja/README.md](../../../notebooks/ja/README.md#どの-workspace-を使うか) にまとめています。
- 共有 Workspace のファイル権限は READ、WRITE、OWNERSHIP です。ファイルへのアクセス権はデータやコンピュートへのアクセス権を与えず、実行は各自の権限で行われます。アップロード、名前変更、削除、移動、コピーは即時に公開され、`COMMIT` は他者の変更を上書きする可能性があります。
- Python セルの出力は 20MB までです。ノートブックが import する `.py` の変更はカーネル再起動か `%autoreload` なしには反映されません。実行コンテキスト（DB・スキーマ）または Warehouse が未設定だと表の表示やセル参照が正しく動かない場合があります。

### 2.2 Compute Pool とパッケージ

- `SYSTEM_COMPUTE_POOL_CPU` と `SYSTEM_COMPUTE_POOL_GPU` は各アカウントに用意されます。専用 Pool をロールごとに作ると、ロール単位の消費を確認できます。
- Notebook サービスは 1 ノード、ノートブックから投入する ML Job は少なくとも 1 ノードを使います。このハンズオンでは、Streamlit を `SYSTEM_COMPUTE_POOL_CPU` に置き、専用 Pool のノードを占有しないようにしています。専用 Pool は `MAX_NODES = 3` です。
- Container Runtime 3.0 の CPU 版には `plotly`、`xgboost`、`torch`、`scikit-learn` がプリインストールされています。ランタイムのバージョンによっては `requirements.txt` での追加インストールは不要です。バージョンを固定してインストールする場合は EAI または Artifact Repository が必要です。
- ローカルの開発・検証環境（任意）は Python 3.11 だけを対象にしています（`pyproject.toml` の `requires-python` は `>=3.11,<3.12`）。Python 3.12 では `uv.lock` と異なる版の numpy と xgboost に解決されるため、検証していません。
- `requirements.txt` は `xgboost` 3.2.0 と `plotly` 7.1.0 に固定し、`torch` は固定していません（Container Runtime に `torch 2.13.0+cpu` がプリインストールされているため）。`pyproject.toml`（ローカル用）は `torch` 2.15.0 に固定しています。検証した版は、ローカルが `torch` 2.15.0、ML Job が `torch` 2.13.0+cpu です。Container Runtime のプリインストール版の `xgboost` は 3.3.0 のため、`pip install -r requirements.txt` を実行すると `xgboost` は 3.2.0 に置き換わります。通常は不要です。
- EAI と Artifact Repository を両方指定すると、Artifact Repository からだけインストールされます。外部ステージからのパッケージのインストールはできません。

### 2.3 ML Jobs

- ML Jobs は GA（2025-08-12）で、`snowflake-ml-python` 1.26.0 以上が必要です。
- 既存環境で実行するには、DB・スキーマの USAGE、ジョブを作るスキーマの `CREATE SERVICE`、Compute Pool の USAGE、ペイロード用ステージの USAGE、使用するデータと Warehouse への権限が必要です。
- ジョブ（サービス）はセッションの現在の DB・スキーマに作られます。このハンズオンでは `PUBLIC` スキーマも実施者ロールが所有します。
- `pip_requirements` で追加のパッケージを入れるには EAI が必要です。05 の再学習の ML Job は、EAI `DETECTION_ML_PYPI_ACCESS` が存在する場合だけ、`xgboost==3.2.0` と `snowflake-ml-python==2.7.0` を固定して投入します（`common/jobs.py`）。EAI が無い環境では、コンテナにプリインストールされたパッケージで実行します。`job.result()` は終了まで待ち、失敗時は例外を出します。

### 2.4 Cortex AI 関数とモデル

- Cortex AI 関数には、アカウントの `USE AI FUNCTIONS`（または関数ごとの `USE AI FUNCTION <name>`）と、データベースロール `SNOWFLAKE.CORTEX_USER`（または `AI_FUNCTIONS_USER`）の両方が必要です。どちらも既定で PUBLIC に付与されていますが、管理者が外している組織があります。
- `llama3.3-70b` は 2026-11-10 時点で GA です。リージョン内では `AWS_US_WEST_2` のみ、クロスリージョンでは `ANY_REGION`、`AWS_GLOBAL`、`AWS_US` の場合だけ利用できます。東京などで `CORTEX_ENABLED_CROSS_REGION` が `DISABLED`、`AWS_JP`、`AWS_APJ` の場合は利用できません。
- `AWS_JP` で使える GA モデルの例は、`claude-sonnet-4-6`、`claude-sonnet-4-5`、`claude-haiku-4-5`、`mistral-large3`、`qwen3-32b` です。東京のリージョン内で使える GA のテキスト生成モデルは `llama3.1-8b` です。04b は `LLM_MODEL` を変更でき、利用できないモデルの場合は利用可能なモデルと設定を案内します。
- `AI_CLASSIFY` とテキストに対する `AI_FILTER` は東京を含む主要リージョンとクロスリージョンで利用できます。モデルは Legacy、End of life の順に退役するため、利用できない場合はモデルの提供状況を確認してください。

### 2.5 Workspace ランタイムの検証（2026-11-19）

2026-11-19 の検証では、追加権限なしの `DETECTION_ML_ROLE` で Notebook Project を作成し、`EXECUTE NOTEBOOK PROJECT`、`RUNTIME 'V3-CPU-PY3.12'`、Compute Pool `DETECTION_ML_POOL`、Warehouse `DETECTION_ML_WH` を使って実行しました。日本語は 00〜07 がすべて成功し、英語は 04a・04b・07 が成功しました。英語の 00〜03・05・06 はこの Workspace 経路で実行していません。ランタイムのプローブ値は Python 3.12.16、`snowflake-ml-python` 2.5.0、`xgboost` 3.3.0 です。

Notebook Project は現在 Code Bundle と呼ばれます。旧 Notebook Project の構文は、ノートブックをヘッドレスで実行する CI のような任意経路です。[`EXECUTE NOTEBOOK PROJECT` の公式リファレンス](https://docs.snowflake.com/en/sql-reference/sql/execute-notebook-project)を参照してください。`RUNTIME 'V3-CPU-PY3.12'` は動作し、`'V3.0-CPU-PY3.12'` は動作しませんでした（2026-11-19 の観測）。セル出力は SQL で取り出せないため、これは完走のみの確認であり、出力数値の一致は確認していません。Snowsight のブラウザでの対話操作は未確認です。

### 2.6 Feature Store、Experiment Tracking、Model Registry、Model Monitor、Lineage

- Feature Store の作成者は `CREATE VIEW`、`CREATE DYNAMIC TABLE`、`CREATE TAG`、`CREATE TASK`、`CREATE TABLE`、`CREATE DATASET` と Warehouse の USAGE を必要とします。このハンズオンは外部管理（ビュー）の Feature View を使うため、Dynamic Table の OPERATE は不要です。
- Experiment Tracking にはスキーマの `CREATE EXPERIMENT` が必要です。`EXPERIMENT` は FUTURE 付与に未対応ですが、このハンズオンでは実施者ロールが所有するため影響しません。
- Model Registry の作成には `CREATE MODEL` が必要です。タグを利用する場合は Enterprise Edition のオブジェクトタグと権限が必要ですが、このハンズオンのバージョンごとの記録は `set_metric` を使うためタグに依存しません。
- Model Monitor の設定（ソース・ベースラインなど）は `ALTER` で変更できず、作り直しが必要です。Monitor のデータ保持期間は今回の調査では未確認です。
- ML Lineage は Enterprise Edition 以上で利用でき、`VIEW LINEAGE` が必要です。

### 2.7 Streamlit in Snowflake

- Container Runtime は GA（2026-03-09）です。Python 3.11、Streamlit 1.50 以上を使い、追加の依存関係を取得する場合は EAI が必要です。アプリは所有者の権限で動き、閲覧者全員で 1 インスタンスを共有します。
- `CREATE STREAMLIT ... FROM '@stage/...' RUNTIME_NAME = 'SYSTEM$ST_CONTAINER_RUNTIME_PY3_11' COMPUTE_POOL = ... QUERY_WAREHOUSE = ...` の SQL でデプロイできます。
- コンテナランタイムは、アプリのソースに `pyproject.toml` か `requirements.txt` が無いと、依存関係のインストールで失敗してアプリが起動しません（ログ: `Could not find a pyproject.toml or requirements.txt in the project folder`。2026-12-01 に実機で確認）。
- このハンズオンのレビュー画面は `review_app/pyproject.toml`（`streamlit[snowflake]`）を同梱し、組み込みの PyPI ミラー（Artifact Repository `snowflake.snowpark.pypi_shared_repository`）を付けて、`SYSTEM_COMPUTE_POOL_CPU` に配置します。そのため EAI は不要です。Artifact Repository を付けるには `SNOWFLAKE.PYPI_REPOSITORY_USER` が必要です（`setup/01_admin_setup.sql` が付与します）。

### 2.8 Task グラフと Alert

- Task の作成にはスキーマの `CREATE TASK` と Warehouse の USAGE、実行にはアカウントの `EXECUTE TASK` が必要です。サーバーレスの Task に必要な `EXECUTE MANAGED TASK` は使いません。
- 子 Task を RESUME してからルートを `EXECUTE TASK ... USING CONFIG` で実行します。`SUSPEND_TASK_AFTER_NUM_FAILURES` はルートにだけ設定できます。
- Alert の作成と実行には、アカウントの `EXECUTE ALERT`、スキーマの `CREATE ALERT`、Warehouse の USAGE、条件で読む表の SELECT が必要です。`EXECUTE ALERT` は ACCOUNTADMIN だけが付与できます。

---

## 3. トライアルアカウントでの可否

| 項目 | 結論 | 根拠 |
|---|---|---|
| 外部ネットワークアクセス（EAI） | **使えない** | 「Current limitations for trial accounts」に External network access |
| Cortex AI 関数 | **既定では無効**。クレジットカードを登録すると有効（トライアル期間は続く） | Trial accounts のページ |
| Compute Pool / Notebooks in Workspaces / ML Jobs | **未確認**。SPCS のチュートリアルの前提に「trial accounts are not supported」とあるが、トライアルの制限の一覧には SPCS は無い | https://docs.snowflake.com/en/developer-guide/snowpark-container-services/tutorials/common-setup 、https://docs.snowflake.com/en/user-guide/admin-trial-account |
| Artifact Repository | 未確認 | - |
| Enterprise 機能（Lineage、タグ） | トライアル作成時に Enterprise を選べば使える（エディションの選択はトライアル作成時） | Trial accounts のページ |

トライアルアカウントでは、EAI が使えず、AI 機能はクレジットカードの登録まで無効です。Compute Pool の利用可否は 2026 年 11 月時点で未確認です。`RUN_MODE = "LIGHT"` でも 04b（LLM）と Compute Pool を使う処理は動かない場合があります。

---

## 4. Preview の機能と代替手段

| Preview の機能 | このハンズオンでの使い方 | 代替手段 |
|---|---|---|
| Artifact Repository（パッケージ） | 任意。トライアル・EAI が無い環境向け | ランタイムのプリインストール版を使う、または EAI |
| Code Bundles の CLI（`snow bundle`）、Python API、REST API、`WITH SPECIFICATION` | 使わない | SQL の `CREATE CODE BUNDLE` / `EXECUTE CODE BUNDLE` と `code_bundle.yml` |
| Code Bundles の Warehouse 実行、`type: ml` | 使わない | Compute Pool での実行（GA）、`snowflake.ml.jobs`（GA） |
| Streamlit の restricted caller's rights | 使わない | 所有者の権限（既定）。レビュー結果の書き込みが所有者権限になる点は [`troubleshooting.md`](../troubleshooting.md) に記載 |
| Model Registry の `model_init_once` など | 使わない | - |

Preview 表示がないが GA の告知を確認できなかった Model Monitor、`ANOMALY_DETECTION`、Task、Alert、Streamlit in Workspaces は、GA / Preview を断定せず、2026 年 11 月時点で利用できることだけを記載しています。Model Monitor が使えない場合は、`MONITORING.METRIC_HISTORY` と `CHECK_DRIFT` Task による SQL の PSI・Recall 監視を利用します。

07 が使う SQL の `CREATE/EXECUTE EXPERIMENT`（サーバーレス Experiment）も、公式ページ上では GA / Preview が示されていません（§6.5）。Optimize には組み込みの代替がないため、利用前に最新の公式ドキュメントと 2026-11-19 の実行結果を確認してください。

---

## 5. このハンズオンでの扱い

| 発見 | 影響 | このハンズオンでの対応 |
|---|---|---|
| `llama3.3-70b` は `AWS_JP` / `AWS_APJ` / `DISABLED` では使えない | 04b の `AI_COMPLETE` が失敗する | **反映済み**。04b と `common/llm_guard.py` は、モデルが使えない場合に `LLM_MODEL` の変更、モデル一覧、クロスリージョン設定の確認を案内します |
| トライアルでは EAI が使えず、AI 機能も既定で無効 | パッケージ追加と LLM 処理が利用できない場合がある | **反映済み**。EAI は任意の `setup/01a_admin_pypi_access.sql` に分離しました。トライアルの制約は README に記載しています |
| Container Runtime 3.0 に主要なパッケージがプリインストールされている | EAI を使わずに実行できる環境がある | **反映済み**。EAI は必須にせず、利用するランタイムのパッケージを確認する前提とします |
| Notebook サービスのアイドルタイムアウト既定は 24 時間 | 不要な Compute Pool の課金が継続する可能性がある | **反映済み**。短いアイドルタイムアウトを選び、利用後にサービスを停止するよう README とノートブックで案内します |
| 共有 Workspace では副ロールを禁止するセッションポリシーにより実行できない場合がある | 共有環境で再現できない可能性がある | **反映済み**。コマンド 1 つのセットアップは共有 Workspace、手動のセットアップは個人の Workspace を使い、副ロール制限で共有 Workspace を使えない場合は個人の Workspace へコピーします（[notebooks/ja/README.md](../../../notebooks/ja/README.md#どの-workspace-を使うか)） |
| Legacy Notebooks は実行できない | 古い CLI や SQL の実行方法は使えない | **反映済み**。Workspace Notebook と Code Bundle を使用し、`EXECUTE NOTEBOOK` と `snow notebook execute` は使いません |
| Notebook、ML Job、Streamlit、Code Bundle を同じ Pool で並行実行すると待機が起こり得る | 実行時間と必要ノード数に影響する | **反映済み**。専用 Pool は `MAX_NODES = 3` とし、Streamlit は `SYSTEM_COMPUTE_POOL_CPU` に置きます |
| ML Lineage は Enterprise 必須。タグもエディションに依存する可能性がある | 06 の一部機能が利用できない場合がある | **未対応（制約として README に記載）**。Enterprise Edition 以上を推奨し、利用できない場合は Lineage の確認を省略します |
| Notebook Project / Code Bundle はノートブックをヘッドレス実行できるが、既定ロールと全副ロールで動く | 最小権限の検証が管理者権限で通る可能性がある | **2026-11-19 に旧 Notebook Project の SQL 構文を `DETECTION_ML_ROLE` だけで検証済み**。新しい Code Bundle を使う場合は最新の公式ドキュメントを確認する |
| Alert には管理者が付与する `EXECUTE ALERT` が必要 | Alert の作成・実行が失敗する | **反映済み**。`setup/01_admin_setup.sql` が `EXECUTE ALERT` を付与します |

---

## 6. 未確認の項目（利用時に確認してください）

1. トライアルアカウントで Compute Pool、Notebooks in Workspaces、ML Jobs、Artifact Repository が使えるか。
2. Standard Edition で Feature Store（内部のタグ）、Experiment Tracking、Model Monitor が使えるか。
3. Model Monitor、`ANOMALY_DETECTION`、Task、Alert、Streamlit in Workspaces の GA / Preview の明示的な表記。
4. Model Monitor のデータ保持期間。
5. 個人の Workspace の Notebook セッションで副ロールが有効になるか。
6. Workspace の Notebook サービスで、ランタイムのバージョンごとにプリインストールのパッケージが変わること。
7. Git から Workspace を作る API Integration がトライアルで使えるか。

以前は未確認としていた「スキーマの OWNERSHIP だけで `CREATE SNOWFLAKE.ML.ANOMALY_DETECTION`、`CREATE MODEL MONITOR`、`CREATE EXPERIMENT` が可能か」は、2026-11-19 の検証で確認できました。`setup/01_admin_setup.sql` が付与する権限だけを持つ `DETECTION_ML_ROLE` で、日本語・英語とも 00〜07 を完走しています（ローカル Jupyter の FULL）。`CREATE CODE BUNDLE`（旧 Notebook Project）も、同じロールで Workspace のヘッドレス実行に使えました。

---

## 6.5 07 LLMOps の提供状況（2026-11-19）

07 は、`CREATE AI FUNCTION`、`SNOWFLAKE.ML.DATASET`、`AI_FUNCTION_EVALUATION`、`AI_FUNCTION_OPTIMIZATION`、および SQL の `EXPERIMENT` を使います。`DETECTION_ML_ROLE` がスキーマを所有し、`SNOWFLAKE.CORTEX_USER` が付与された検証環境で実行しました。Optimize は非同期で、`EXECUTE EXPERIMENT` は各 Experiment で一度だけ実行できます。やり直すには Experiment を作り直します。`ADD VERSION` には `IF NOT EXISTS` がありません。

2026-11-19 に取得した公式ページには、`AI_FUNCTION_EVALUATION`、`AI_FUNCTION_OPTIMIZATION`、`CREATE AI FUNCTION`、SQL の `EXPERIMENT`、AI Function Studio のいずれにも、GA または Preview を明示するバナーが表示されませんでした。これらのページ上の提供状況は不明のため、利用前に最新の公式ドキュメントを確認してください。ページには、版付き `SNOWFLAKE.ML.DATASET`、非同期のサーバーレス評価・最適化、最適化対象の `AI_COMPLETE` 要件、AI Function Studio の作成・評価・最適化の流れが記載されています。

2026-11-18/19 のこのアカウントでは、公式に出力指標として記載される `test_score` と `is_frontier` は Optimize から返りませんでした。パレートフロンティア（Pareto frontier）は `DESCRIBE EXPERIMENT` の `pareto_frontier_runs` から読みます。`eval_detail.json` というファイル名は Snowflake の公式ドキュメントに記載されておらず、2026-11-18（米国太平洋時間）に `snow://experiment` の JSON 配列として観測しました。行に分けるには `LATERAL FLATTEN` を使います。07 の計測日は JST、プラットフォーム記録の時刻は米国太平洋時間（PST、UTC-8）です。OpenAI モデルはこのアカウントのクロスリージョン設定では利用できず、07 に必要ありません。

公式ドキュメント:
- https://docs.snowflake.com/en/sql-reference/functions/ai_function_evaluation
- https://docs.snowflake.com/en/sql-reference/functions/ai_function_optimization
- https://docs.snowflake.com/en/sql-reference/sql/create-ai-function
- https://docs.snowflake.com/en/sql-reference/sql/experiment
- https://docs.snowflake.com/en/user-guide/snowflake-cortex/ai-function-studio

## 7. 参照した公式ドキュメント（主なもの）

- Workspaces GA: https://docs.snowflake.com/en/release-notes/2025/other/2025-09-11-workspaces-ga
- Shared Workspaces GA: https://docs.snowflake.com/en/release-notes/2026/other/2026-01-20-shared-workspaces
- Notebooks in Workspaces: https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-limitations
- Code Bundles: https://docs.snowflake.com/en/developer-guide/code-bundles/code-bundles
- ML Jobs: https://docs.snowflake.com/en/developer-guide/snowflake-ml/ml-jobs/overview
- Feature Store GA: https://docs.snowflake.com/en/release-notes/2024/other/2024-09-25-feature-store-ga
- Model Registry GA: https://docs.snowflake.com/en/release-notes/2024/other/2024-05-03-snowflake-model-registry
- ML Observability: https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/model-observability
- Cortex AI Functions GA: https://docs.snowflake.com/en/release-notes/2025/other/2025-11-04-cortex-aisql-operators-ga
- Model availability: https://docs.snowflake.com/en/user-guide/snowflake-cortex/model-availability
- Trial accounts: https://docs.snowflake.com/en/user-guide/admin-trial-account
