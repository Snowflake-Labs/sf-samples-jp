# 権限設計: 実施者ロール `DETECTION_ML_ROLE`

[English](../../en/design/privileges.md)

## この文書の位置づけ

この文書は、ハンズオンを専用ロール `DETECTION_ML_ROLE` で実行するための権限設計を説明します。
管理者が行う初期設定と、実施者ロールに付与する最小権限を分けています。実際の付与は `setup/01_admin_setup.sql` を参照してください。

- 作成日: 2026-11-10。最終確認: 2026-12-01（`DETECTION_ML_ROLE` だけで、日本語・英語とも 00〜07 を完走）。根拠の公式ドキュメントは [`requirements.md`](./requirements.md) を参照してください。
- 別のアカウントでは、セッションポリシーなどの環境差があるため、GRANT 文と最小権限での実行を環境で確認してください。

---

## 1. 方針

| 方針 | 理由 |
|---|---|
| **データベース `DETECTION_ML_STUDY` とその全スキーマ（`PUBLIC` を含む）を `DETECTION_ML_ROLE` の所有にする** | スキーマの所有者は、スキーマ内に任意のオブジェクトを作れます。このハンズオンでは表、ビュー、ステージ、モデル、Monitor、Experiment、Task、Alert、Streamlit、サービス、`ANOMALY_DETECTION`、Dataset、Code Bundle などを作るため、個別の `CREATE <種類>` より漏れを抑えられます。他の DB には権限を与えません。 |
| **アカウント単位のオブジェクト（Warehouse、Compute Pool、EAI）は管理者が作り、必要な権限だけを付ける** | `CREATE COMPUTE POOL` と `CREATE INTEGRATION` はアカウント権限です。Warehouse と Compute Pool の所有権を渡すと、サイズやノード数を変更でき、コスト上限を外せます。 |
| **アカウント単位の権限は必要最小限にする** | Task グラフと Alert の実行には `EXECUTE TASK` と `EXECUTE ALERT` が必要です。サーバーレスの `EXECUTE MANAGED TASK` と `EXECUTE MANAGED ALERT` は使いません。 |
| **既定で PUBLIC に付く権限も明示する** | 組織によっては `SNOWFLAKE.CORTEX_USER`、`USE AI FUNCTIONS`、`VIEW LINEAGE` が PUBLIC から外されています。`setup/01_admin_setup.sql` はこの 3 つを明示的に付与し、環境差を減らします。レビュー画面（Streamlit のコンテナランタイム）が `pyproject.toml` の依存関係を取得するための `SNOWFLAKE.PYPI_REPOSITORY_USER`（Artifact Repository）も、同じ理由で明示的に付与します。 |
| **最小権限の検証は、`DETECTION_ML_ROLE` だけを持つユーザーで行う** | Notebooks と Code Bundle は副ロール（secondary roles）を有効にして実行する場合があります。管理者ロールを持つユーザーで検証すると、その権限で通過する可能性があります。 |

---

## 2. ハンズオンで使う操作と必要な権限

| モジュール | 操作 | 必要な権限 | 根拠（公式ドキュメント） |
|---|---|---|---|
| 00 データ生成 | `CREATE OR REPLACE TABLE`（RAW・FEATURES）、`CREATE SCHEMA IF NOT EXISTS` | スキーマの所有。`CREATE SCHEMA IF NOT EXISTS` は既存でも DB の `CREATE SCHEMA` 権限を要するため、DB の所有で満たします | - |
| 01 教師なし | `CREATE OR REPLACE SNOWFLAKE.ML.ANOMALY_DETECTION`、`SYSTEM$REFERENCE`、表・ビューの作成 | スキーマの所有、参照する表・ビューの SELECT | Anomaly Detection |
| 01 教師なし | LOF の ML Job、`job.status`、`job.get_logs()` | Compute Pool の USAGE、ジョブを作るスキーマの `CREATE SERVICE`、ペイロード用ステージの USAGE / READ / WRITE、サービスの MONITOR | ML Jobs access control |
| 02 教師あり | `Registry.log_model(...)`、`mv.run(...)`、`SHOW VERSIONS IN MODEL`、`MODEL(...)!PREDICT_PROBA` | スキーマの所有、Warehouse の USAGE | Model Registry overview |
| 03 評価 | `CREATE OR REPLACE TABLE RESULTS.EVAL_SCORES` | スキーマの所有 | - |
| 04a AutoEncoder | ML Job、Registry へのカスタムモデル登録 | 01・02 と同じ。`pip_requirements` を使う場合は EAI の USAGE | ML Jobs |
| 04b LLM | `AI_CLASSIFY`、`AI_FILTER(PROMPT(...))`、`AI_COMPLETE`、`AI_COUNT_TOKENS`、表の作成・変更 | `USE AI FUNCTIONS`、`SNOWFLAKE.CORTEX_USER`。モデルの RBAC を使う組織では `SNOWFLAKE."CORTEX-MODEL-ROLE-<モデル>"` | Privileges and model access for Cortex AI Functions |
| 05 HITL | 表の作成、Streamlit のデプロイ、再学習の ML Job | スキーマの `CREATE STREAMLIT` と `CREATE STAGE`、ステージの READ、Warehouse の USAGE、`SYSTEM_COMPUTE_POOL_CPU` の USAGE。再学習の ML Job は 01 と同じ | Privileges required to create and use a Streamlit app |
| 06 Feature Store | Entity と Feature View の登録、学習用データの作成、ビューの作成 | `CREATE VIEW`、`CREATE TAG`、`CREATE TABLE`、`CREATE DATASET`、Warehouse の USAGE | Feature Store access control model |
| 06 Experiment | Experiment の作成、実行、指標記録、削除 | スキーマの `CREATE EXPERIMENT`、削除する Experiment の OWNERSHIP | Run an experiment |
| 06 Registry | モデル版のエイリアス・メトリクス管理、版の削除 | モデルの OWNERSHIP | Managing models |
| 06 Task グラフ | `CREATE TASK ... AFTER`、`ALTER TASK`、`EXECUTE TASK`、履歴参照 | スキーマの所有、Warehouse の USAGE、アカウントの `EXECUTE TASK` | Introduction to tasks |
| 06 Model Monitor | `CREATE MODEL MONITOR`、停止、状態確認 | スキーマの `CREATE MODEL MONITOR`、ソースの SELECT、DB・スキーマ・Warehouse・モデルの USAGE | ML Observability |
| 06 Alert | `CREATE ALERT`、`EXECUTE ALERT`、停止、状態確認 | アカウントの `EXECUTE ALERT`、スキーマの `CREATE ALERT`、Warehouse の USAGE、条件で読む表の SELECT | Setting up alerts |
| 06 Lineage | `SNOWFLAKE.CORE.GET_LINEAGE(...)` | アカウントの `VIEW LINEAGE`、Enterprise Edition 以上 | ML Lineage |
| 07 LLMOps | AI 関数、Dataset、Evaluate / Optimize Experiment の作成と実行 | スキーマの OWNERSHIP（`CREATE FUNCTION` / `CREATE DATASET` / `CREATE EXPERIMENT` を含む）、`SNOWFLAKE.CORTEX_USER`、`USE AI FUNCTIONS`。モデル RBAC の組織では `llama3.1-8b`、`claude-haiku-4-5`、`claude-sonnet-4-6` の各アプリケーションロール | AI Function Evaluation and Optimization |
| ヘッドレス実行（任意） | `CREATE CODE BUNDLE`、`EXECUTE CODE BUNDLE` | スキーマの `CREATE CODE BUNDLE`、Code Bundle の USAGE、Warehouse の USAGE と MONITOR、Compute Pool と EAI の USAGE | 最新の Code Bundle 公式ドキュメントを参照 |

スキーマの OWNERSHIP だけで `ANOMALY_DETECTION`、`MODEL MONITOR`、`EXPERIMENT` を作成できることは、2026-11-19 に `DETECTION_ML_ROLE` で 00〜07 を完走して確認しました（ローカル Jupyter の FULL。`CODE BUNDLE` もヘッドレス実行で使えました）。別のアカウントでは、環境差があるため、利用するアカウントで確認してください。

---

## 3. 管理者が行う初期設定

管理者は `setup/01_admin_setup.sql` を初回に 1 度実行します。個人のアカウントでは、同じ人が管理者と実施者を兼ねることがあります。

| 操作 | なぜ管理者権限が必要か | なぜ必要か |
|---|---|---|
| `CREATE ROLE DETECTION_ML_ROLE`、ロールの付与 | ロールの作成・付与はアカウント権限 | 実施者用の専用ロールです |
| `CREATE DATABASE DETECTION_ML_STUDY` とスキーマ、所有権の移管 | 実施者にアカウント全体の `CREATE DATABASE` を与えないため | 専用の作業領域を作ります |
| `CREATE WAREHOUSE DETECTION_ML_WH`（XSMALL、`AUTO_SUSPEND = 60`） | `CREATE WAREHOUSE` はアカウント権限 | SQL、Snowpark、推論、Task、Alert、Monitor に使います |
| `CREATE COMPUTE POOL DETECTION_ML_POOL`（CPU） | `CREATE COMPUTE POOL` はアカウント権限 | ノートブックと ML Jobs に使います |
| `CREATE EXTERNAL ACCESS INTEGRATION DETECTION_ML_PYPI_ACCESS`（任意） | `CREATE INTEGRATION` はアカウント権限 | `pip install` と ML Job の `pip_requirements` に必要です。プリインストール済みパッケージで足りる場合は不要です |
| `GRANT EXECUTE TASK ON ACCOUNT` | アカウント単位の権限 | Task グラフを実行します |
| `GRANT EXECUTE ALERT ON ACCOUNT` | ACCOUNTADMIN だけが付与可能 | Alert を作成・実行します |
| `GRANT DATABASE ROLE SNOWFLAKE.CORTEX_USER`、`GRANT USE AI FUNCTIONS ON ACCOUNT` | AI 関数の管理は ACCOUNTADMIN に制限されます | Cortex AI 関数を使います |
| モデル用アプリケーションロールの付与（該当組織のみ） | モデルアクセス制御は管理者が行います | 04b の `AI_COMPLETE` と、07 の `llama3.1-8b`、`claude-haiku-4-5`、`claude-sonnet-4-6` にアクセスします |
| `GRANT VIEW LINEAGE ON ACCOUNT` | アカウント単位の権限 | 06 の Lineage を表示します |
| Git から Workspace を作るための API Integration（任意） | `CREATE API INTEGRATION` はアカウント権限 | 公開リポジトリから教材を取り込む場合に使います |

---

## 4. 実施者ロールに付与する権限

| 対象 | 権限 | なぜ必要か |
|---|---|---|
| Database `DETECTION_ML_STUDY` | OWNERSHIP | スキーマ作成と DB 内の後片付け |
| 全スキーマ（`RAW`、`FEATURES`、`MODELS`、`RESULTS`、`REVIEW`、`MONITORING`、`PIPELINES`、`PUBLIC`） | OWNERSHIP | スキーマ内のオブジェクトを作成します。ML Job は現在のスキーマにサービスを作るため `PUBLIC` も対象です |
| DB 内の Stage | OWNERSHIP | ML Job のペイロードと Streamlit のソースを使います |
| Warehouse `DETECTION_ML_WH` | USAGE、MONITOR、OPERATE | SQL・Task・Alert・Monitor の実行、ヘッドレス実行、状態確認、停止・再開 |
| Compute Pool `DETECTION_ML_POOL` | USAGE、MONITOR、OPERATE | Notebook サービスと ML Jobs の実行、状態確認、停止・再開 |
| Compute Pool `SYSTEM_COMPUTE_POOL_CPU` | USAGE | Streamlit を実行します |
| EAI `DETECTION_ML_PYPI_ACCESS` | USAGE（作成した場合） | Notebook サービスと ML Job のパッケージ取得 |
| アカウント | `EXECUTE TASK`、`EXECUTE ALERT` | Task グラフと Alert を実行します |
| アカウント | `USE AI FUNCTIONS`、`VIEW LINEAGE` | Cortex AI 関数と Lineage を使います |
| `SNOWFLAKE` データベース（任意） | `SNOWFLAKE.USAGE_VIEWER` データベースロール、または `GRANT IMPORTED PRIVILEGES ON DATABASE SNOWFLAKE` | 07 のコストセルで `ACCOUNT_USAGE` の Experiment / AI 関数利用履歴を読む場合だけ、管理者が付与します。現在の `setup/` は付与しません。権限または履歴がなければセルは案内を表示して続行します。 |
| データベースロール | `SNOWFLAKE.CORTEX_USER`、`SNOWFLAKE.PYPI_REPOSITORY_USER` | Cortex AI 関数、およびレビュー画面（Streamlit）の依存関係の取得（Artifact Repository） |

### 現在の初期設定

`setup/01_admin_setup.sql` は、Warehouse と Compute Pool の所有権を実施者ロールへ渡さず、USAGE、MONITOR、OPERATE を付与します。これにより、実施者は利用、状態確認、停止・再開を行えますが、Warehouse のサイズや Compute Pool のノード構成は変更できません。

Compute Pool `DETECTION_ML_POOL` は `MAX_NODES = 3` です。Streamlit は `SYSTEM_COMPUTE_POOL_CPU` に配置し、専用 Pool のノードを占有しません。EAI は任意であり、必要な場合だけ `setup/01a_admin_pypi_access.sql` で作成します。

### 意図的に付けない権限

| 権限 | 付けない理由 |
|---|---|
| Warehouse・Compute Pool の OWNERSHIP / MODIFY | サイズ、ノード数、インスタンスの種類を変えられ、コスト上限を外せるため |
| `CREATE DATABASE`、`CREATE WAREHOUSE`、`CREATE COMPUTE POOL`、`CREATE INTEGRATION`（アカウント） | 他のプロジェクトにも影響するため。管理者が作成します |
| `EXECUTE MANAGED TASK`、`EXECUTE MANAGED ALERT` | Task と Alert は Warehouse で動かします |
| `IMPERSONATE`、`MANAGE GRANTS`、`APPLY TAG`（アカウント） | このハンズオンでは使いません |

---

## 5. Workspace の選択

| 選択肢 | 必要な権限 | 長所 | 注意点 |
|---|---|---|---|
| **個人の Workspace**（手動のセットアップ。副ロール制限を避けたいとき） | 追加なし（Compute Pool・Warehouse の USAGE） | セッションポリシーによる副ロール制限の影響を受けません。Streamlit を本人がデプロイできます | 他の人と同じファイルを共有できません |
| 共有 Workspace（コマンド 1 つのセットアップの既定） | Workspace のあるスキーマの所有、または USAGE + `CREATE WORKSPACE`。共有先には DB の USAGE と Workspace の READ / WRITE | 複数の実施者に同じファイルを配る場合に使えます | 副ロールを禁止するセッションポリシーではノートブックを実行できません。Streamlit をデプロイできるのは Workspace の所有ロールだけです。`COMMIT`、アップロード、削除は即時に共有されます |

使い分けと Publish の注意は [notebooks/ja/README.md](../../../notebooks/ja/README.md#どの-workspace-を使うか) にまとめています。

---

## 6. GRANT 文の例

```sql
-- 管理者が実行します。オブジェクトの作成と衝突検出は省略しています。
USE ROLE ACCOUNTADMIN;

CREATE ROLE IF NOT EXISTS DETECTION_ML_ROLE COMMENT = 'DETECTION_ML_HANDSON: 実施者用';
GRANT ROLE DETECTION_ML_ROLE TO ROLE SYSADMIN;
GRANT ROLE DETECTION_ML_ROLE TO USER IDENTIFIER($HANDSON_USER);

GRANT OWNERSHIP ON DATABASE DETECTION_ML_STUDY TO ROLE DETECTION_ML_ROLE COPY CURRENT GRANTS;
GRANT OWNERSHIP ON ALL SCHEMAS IN DATABASE DETECTION_ML_STUDY TO ROLE DETECTION_ML_ROLE COPY CURRENT GRANTS;
GRANT OWNERSHIP ON ALL STAGES IN DATABASE DETECTION_ML_STUDY TO ROLE DETECTION_ML_ROLE COPY CURRENT GRANTS;
-- すでにあるオブジェクトも実施者ロールの所有にそろえます（新規の環境では対象が 0 件です）。
-- ACCOUNTADMIN でノートブックや SQL を実行して作ったオブジェクトは ACCOUNTADMIN の所有になり、`DETECTION_ML_ROLE` からは見えなくなります。
-- レビュー画面（所有者権限で動く）や、副ロールを使えない ML 関数が「存在しないか権限がない」で失敗するのはこのためです。再実行で直ります。
GRANT OWNERSHIP ON ALL TABLES IN DATABASE DETECTION_ML_STUDY TO ROLE DETECTION_ML_ROLE COPY CURRENT GRANTS;
-- VIEWS / FUNCTIONS / MODELS / EXPERIMENTS / DATASETS / MODEL MONITORS / ALERTS / TASKS も同じ形です（setup/01_admin_setup.sql を参照）。

GRANT USAGE, MONITOR, OPERATE ON WAREHOUSE DETECTION_ML_WH TO ROLE DETECTION_ML_ROLE;
GRANT USAGE, MONITOR, OPERATE ON COMPUTE POOL DETECTION_ML_POOL TO ROLE DETECTION_ML_ROLE;
GRANT USAGE ON COMPUTE POOL SYSTEM_COMPUTE_POOL_CPU TO ROLE DETECTION_ML_ROLE;

-- パッケージ取得が必要な場合だけ、別スクリプト（setup/01a_admin_pypi_access.sql）で EAI を作成してから付与します。
-- GRANT USAGE ON INTEGRATION DETECTION_ML_PYPI_ACCESS TO ROLE DETECTION_ML_ROLE;
-- レビュー画面（Streamlit）の依存関係を取得する Artifact Repository（組み込みの PyPI ミラー）。
GRANT DATABASE ROLE SNOWFLAKE.PYPI_REPOSITORY_USER TO ROLE DETECTION_ML_ROLE;

GRANT EXECUTE TASK ON ACCOUNT TO ROLE DETECTION_ML_ROLE;
GRANT EXECUTE ALERT ON ACCOUNT TO ROLE DETECTION_ML_ROLE;

GRANT USE AI FUNCTIONS ON ACCOUNT TO ROLE DETECTION_ML_ROLE;
GRANT DATABASE ROLE SNOWFLAKE.CORTEX_USER TO ROLE DETECTION_ML_ROLE;
GRANT VIEW LINEAGE ON ACCOUNT TO ROLE DETECTION_ML_ROLE;
```

### 確認用の SQL

```sql
SHOW GRANTS TO ROLE DETECTION_ML_ROLE;
SHOW FUTURE GRANTS IN DATABASE DETECTION_ML_STUDY;

USE ROLE DETECTION_ML_ROLE;
USE SECONDARY ROLES NONE;
```

### 最小権限の検証

1. `DETECTION_ML_ROLE` と PUBLIC だけを持つ検証用ユーザーを用意します。`DEFAULT_ROLE = DETECTION_ML_ROLE` とし、副ロールを設定しません。
2. そのユーザーで個人の Workspace のノートブックを実行します。任意のヘッドレス実行には、最新の Code Bundle 公式ドキュメントを確認してください。
3. 権限エラーが出た場合は、必要な操作と権限をこの文書に追記してから、最小限の GRANT を追加します。不要な権限が見つかった場合は外して再実行します。
4. 成功した操作と拒否された操作を記録します。

---

## 7. 運用上の注意

| 注意点 | 対応 |
|---|---|
| 副ロールに管理者権限があると、想定外の書き込みが通る可能性がある | 専用ユーザーで検証し、`USE SECONDARY ROLES NONE` を併用します |
| `EXPERIMENT` は FUTURE 付与に未対応 | 実施者ロールを所有者にします。読み取り専用ロールを作る場合は、Experiment 作成後に `GRANT USAGE ON ALL EXPERIMENTS` を実行します |
| Streamlit は所有者の権限で動く | 他のロールに共有する場合、閲覧者による保存も所有者権限で実行されることを確認します |
| Notebook サービスは個人データベースに作られる | ノートブックのために `DETECTION_ML_STUDY` の `CREATE SERVICE` は不要です。ただし ML Job のためには必要です |
| Feature Store の利用者権限 | ビューは SELECT + REFERENCES、Dynamic Table は SELECT + MONITOR が必要です |

---

## 8. 参照した公式ドキュメント

- ML Jobs access control: https://docs.snowflake.com/en/developer-guide/snowflake-ml/ml-jobs/access-control-requirements
- Notebooks の Compute とガバナンス: https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-compute-setup
- Shared workspaces: https://docs.snowflake.com/en/user-guide/ui-snowsight/workspaces-shared
- Feature Store access control: https://docs.snowflake.com/en/developer-guide/snowflake-ml/feature-store/rbac
- Model Registry の権限: https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/overview
- ML Observability の権限: https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/model-observability
- Anomaly Detection の権限: https://docs.snowflake.com/en/user-guide/ml-functions/anomaly-detection
- Cortex AI Functions の権限: https://docs.snowflake.com/en/user-guide/snowflake-cortex/aisql-privileges-and-access
- Streamlit の権限: https://docs.snowflake.com/en/developer-guide/streamlit/object-management/privileges
- Task security: https://docs.snowflake.com/en/user-guide/tasks-intro
- Alerts の権限: https://docs.snowflake.com/en/user-guide/alerts
- ML Lineage: https://docs.snowflake.com/en/developer-guide/snowflake-ml/ml-lineage
- EXECUTE CODE BUNDLE の権限: https://docs.snowflake.com/en/sql-reference/sql/execute-code-bundle
