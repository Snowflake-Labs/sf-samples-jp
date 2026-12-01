# トラブルシューティング

[English](../en/troubleshooting.md)

ハンズオンで出会いやすいエラーと対処をまとめます。症状から探してください。

## 前提・環境

### `PrerequisiteError: 前提が満たされていません`
ノートブックの準備セルが、先に実行すべきモジュールの結果が無いことを検出して止まっています。メッセージに、足りないテーブルと先に実行するモジュールが書かれています。依存関係は [README](../../README.md#モジュールと実行順序) の図を参照してください。

### `DETECTION_ML_STUDY は、このハンズオンの管理者向け設定で作られたものではありません`
同名のデータベースが既にあり、コメントに印（`DETECTION_ML_HANDSON`）がありません。既存のデータを壊さないよう、ここで止まります。
- 既存のデータベースが不要なら、削除（または名前を変更）してから `setup/01_admin_setup.sql` を実行します。
- 管理者向けの `setup/01_admin_setup.sql` も、同名の既存オブジェクト（Warehouse、Compute Pool、ロール）に印が無いと、何も作らずに止まります。

### `ModuleNotFoundError: No module named 'common'`
ノートブックは、親のフォルダにある `common/` を読み込みます。日本語ノートブック（`notebooks/ja/`）も英語ノートブック（`notebooks/en/`）も、`sys.path.append(os.path.abspath("../.."))` を使います。
- Workspace に、フォルダとファイルの構成（`README.md`、`README.en.md`、`docs/`、`notebooks/`、`common/`、`jobs/`、`data/`、`setup/`、`pipelines/`、`monitoring/`、`review_app/`、`requirements.txt`）をそのままアップロードしてください。ノートブックだけを別の場所に置くと見つかりません。
- `common/` のファイルを編集した後は、カーネルを再起動してください（import 済みのモジュールは自動では更新されません）。

### 権限のエラー（`Insufficient privileges`、`does not exist or not authorized`）
- ノートブックのセッションのロールが `DETECTION_ML_ROLE` になっているか確認します（`SELECT CURRENT_ROLE()`）。`ACCOUNTADMIN` など別のロールで実行すると、作られた表・ビュー・モデルなどがそのロールの所有になり、`DETECTION_ML_ROLE` からは見えません。レビュー画面（Streamlit。`DETECTION_ML_ROLE` の権限で動く）や、副ロールを使えない ML 関数が `Object '...' does not exist or not authorized` で失敗するのは、この状態です。`SELECT table_schema, table_name, table_owner FROM DETECTION_ML_STUDY.INFORMATION_SCHEMA.TABLES WHERE table_owner <> 'DETECTION_ML_ROLE' AND table_schema <> 'INFORMATION_SCHEMA'` で所有者を確認できます。直すには、管理者が `setup/01_admin_setup.sql` をもう一度実行します（既存の表・ビュー・関数・モデル・Experiment・Dataset・Model Monitor・Alert・Task の所有者を `DETECTION_ML_ROLE` に移します。データは消えません）。以後は `DETECTION_ML_ROLE` で実行してください。
- 管理者向けの設定が最後まで実行されたか確認します。`SHOW GRANTS TO ROLE DETECTION_ML_ROLE` で、データベースの OWNERSHIP、Warehouse と Compute Pool の USAGE があるはずです。権限の設計は [privileges.md](design/privileges.md) を参照してください。
- 共有 Workspace では、アカウントのセッションポリシーが副ロール（secondary roles）を禁止しているとノートブックを実行できません。個人の Workspace を使ってください（[どの Workspace を使うか](../../notebooks/ja/README.md#どの-workspace-を使うか)）。

### `pip install` が失敗する
External Access Integration（EAI）が無い、またはノートブックの実行環境に設定していない可能性があります。ほとんどの場合、必要なパッケージはあらかじめ入っているため `pip install` は不要です。必要な場合だけ、管理者が `setup/01a_admin_pypi_access.sql` を実行し、ノートブックのサービスの設定で EAI `DETECTION_ML_PYPI_ACCESS` を有効にします。トライアルアカウントでは EAI を作れません。

### Workspace Notebook で `snowflake-ml-python` の API や引数のエラーが出る
2026-11-19 に、Workspace ランタイム（Python 3.12.16、`snowflake-ml-python` 2.5.0、`xgboost` 3.3.0）と、ローカル FULL（Python 3.11.6、`snowflake-ml-python` 2.7.0、`xgboost` 3.2.0）の両方を検証しました。02 の V1 は Workspace ランタイムで最初に登録され、その後ローカルで再利用されたため、下流のスコアが変わりました。xgboost の版とスレッド数の寄与は分離していません。2026-12-01 の再実行では、V1 を 02 がローカル環境で新規に登録しました。
- `from snowflake.ml import version; print(version.VERSION)` で版を確認します。
- 保存済みの数値に依存する前に、対応するランタイムを使うか、依存関係の変更を検証します。
- 正確な Workspace の検証範囲は [requirements](design/requirements.md) を確認してください。ブラウザの対話操作はこの検証に含みません。

### 保存済みの出力が Snowsight で表示されない
ノートブックの出力は、ユーザーごとに保存されます。他のユーザーが実行して保存した出力は、自分の画面には表示されません。セルを実行して出力を作るか、GitHub 上のノートブック（保存済みの出力付き）を開いて確認してください。

### 更新後に `notebooks/` 直下にも古いノートブックが残って重複する
共有 Workspace を更新した後、`notebooks/*.ipynb`（旧レイアウト）と `notebooks/ja/`・`notebooks/en/` のノートブックが両方見える場合があります。`sync_workspace.py` は既定ではアップロードだけを行い、古いファイルを削除しないためです（`scripts/setup_environment.py` は `--prune` 付きで同期するので、これを再実行しても取り除けます。ただし、データの段階は既存データがあると止まるため、`--skip-data`（または作り直してよいときだけ `--confirm-reset`）を付けてください）。`uv run python scripts/sync_workspace.py --workspace <DB>.<SCHEMA>.<WORKSPACE> --prune` で再同期するか、Snowsight で古いファイルを削除してください。先に `--dry-run` を付けると、アップロードと削除の対象だけを確認できます。

## ML Job（モジュール 01、04a、05。06 は `RETRAIN_JOB = True` のときだけ）

### Job が `PENDING` のまま進まない
- Compute Pool が起動中です。初回はコンテナの準備に 1〜2 分かかります。`jobs.wait()` が状態の変化を表示します。
- Compute Pool のノード数が足りません。ノートブックのサービスが 1 ノード、Job がもう 1 ノードを使います（モジュール 05 は 2 つの Job を同時に投入します）。`SHOW COMPUTE POOLS LIKE 'DETECTION_ML_POOL'` で `active_nodes` と `max_nodes` を確認してください。上限は `setup/01_admin_setup.sql` の `MAX_NODES`（既定は 3）です。
- `RUN_MODE = "LIGHT"` にすると、Job を投入せずノートブックの中で実行できます。

### Job が `FAILED` になる
`job.get_logs()` または `jobs.show_logs(job)` でログを確認します。ただし取得できるのは末尾 999 行です。パッケージ（`torch`、`xgboost`）が無いというエラーなら、EAI を有効にして `pip_requirements` で追加するか、`RUN_MODE = "LIGHT"` を使います。

### ローカル実行で `OpenSSL.SSL.WantReadError` が出る
ローカルの Jupyter から Snowflake に接続して実行したとき、まれに一時的な通信エラーで Model Registry への登録が失敗することがありました。同じセルを再実行すると成功しました。

## モジュール別

### 02: `REPLACE = True` で再実行したら `V1` の登録で止まる
`FRAUD_XGB` の `V1` には、初回の実行で `PRODUCTION` エイリアスが付いています。`PRODUCTION` が付いた版は、安全のため置き換えません。既定の `REPLACE = False` では、登録済みの `V1` をそのまま使って先に進みます。学習し直したモデルを登録したい場合は、新しい版名を使うか、後片付け（`setup/99_teardown.sql`）で環境を作り直してください。

### 04b: AI 関数のエラー（モデルが使えない、権限が無い）
- 準備セルが `AI_COMPLETE` を 1 件呼んで、使えるかを確認します。失敗すると、原因の候補と対処が表示されます。
- 使うモデルは、パラメータセルの `LLM_MODEL` です。アカウントのリージョンとクロスリージョン推論の設定によっては、使えないモデルがあります。`SHOW CORTEX BASE MODELS` で、使えるモデルを確認してください。`SHOW PARAMETERS LIKE 'CORTEX_ENABLED_CROSS_REGION' IN ACCOUNT` でクロスリージョンの設定を確認できます（変更はデータの処理場所に関わるため、管理者に相談してください）。
- 権限（`USE AI FUNCTIONS`、`SNOWFLAKE.CORTEX_USER`）は `setup/01_admin_setup.sql` で付与します。
- 詳しくは [requirements.md](design/requirements.md) を参照してください。
- 英語の問い合わせデータ `RAW.INQUIRIES_EN` は、各 `INQUIRY_ID` のカテゴリと違反ラベルが `RAW.INQUIRIES` と同じです。英語版のノートブックは `LANG` に応じてデータとプロンプトを選択し、結果を `RESULTS.INQUIRY_JUDGEMENTS_EN` に保存します。

### 05: 再実行したら、レビューキューが作り直された（レビュー画面で入力した判定は残るか）
モジュール 05 のキュー作成セルは、`REVIEW.QUEUE` を全削除して作り直します（`TRUNCATE`）。`REVIEW.DECISIONS`（レビュー画面で入力した判定を含む）は、既定では削除しません。パラメータ `RESET_DECISIONS = True` にしたときだけ全削除します。画面の判定が残っていると、シナリオの判定と一緒に確定ラベルに使われます。シナリオだけで再現したいときは `RESET_DECISIONS = True` にして、そのセルから実行し直してください（画面で入力した判定も消えます）。

### 05: レビュー画面で、2 人目の判定が「同じレビュアー」として拒否される／全員が同じ名前で記録される
レビュー画面は所有者権限（owner's rights）で動くため、SQL の `CURRENT_USER()` は誰が使ってもアプリの所有者になります。このため画面は、レビュアーを Streamlit の `st.user`（ユーザー名、無ければメールアドレス）で記録します。`st.user` から名前を取れないとき（ローカル実行など）だけ `CURRENT_USER()` で代用し、「全員が同じ名前になる」という警告を表示します。この状態では 2 人目の判定が拒否されます。ダブルチェックと上長判断を試すときは、別のユーザーでログインしてください。

### 05: 上長の最終判断が記録できない／誰でも記録できる
3 人目の最終判断は、表 `REVIEW.MANAGERS`（列 `USER_NAME`）に登録したユーザーだけが記録できます。登録されていないユーザーは拒否されます。表が空の間は許可リストが未設定として扱われ、誰でも記録できて、画面に警告が出ます（1 人で試す学習用）。登録は、画面に表示されるレビュアー名と同じ文字列で行います（例：`INSERT INTO DETECTION_ML_STUDY.REVIEW.MANAGERS VALUES ('<user_name>');`）。

### 05: レビュー画面を英語にするには `?streamlit-lang=en` を付ける（`?lang=en` では切り替わらない）
Streamlit in Snowflake では、URL のクエリパラメータのキーに `streamlit-` が付きます。アプリの URL の末尾には `?streamlit-lang=en` を付けてください（アプリのコードからは、キー `lang` として見えます）。または、サイドバーの言語セレクタで「English」を選択します。

### 05: レビュー画面が開かない
- Streamlit のアプリは初回の起動に数分かかります。Snowsight の **Projects > Streamlit** から `DETECTION_ML_REVIEW_APP` を開いてください。
- アプリは `SYSTEM_COMPUTE_POOL_CPU` で動きます。`setup/01_admin_setup.sql` がその USAGE を付与しているか確認してください。
- アプリは所有者（`DETECTION_ML_ROLE`）の権限で動きます。別のロールのユーザーに共有する場合は、アプリへの USAGE が必要です。
- アプリが起動しない（エラー画面のまま）場合は、アプリのコンテナのログを確認します。コンテナはアプリを初めて開いたときに作られます。

  ```sql
  SHOW SERVICES IN SCHEMA DETECTION_ML_STUDY.REVIEW;  -- managing_object_name が DETECTION_ML_REVIEW_APP の行の name を使う
  SELECT SYSTEM$GET_SERVICE_LOGS('DETECTION_ML_STUDY.REVIEW.<name>', 0, '<name を小文字にしたもの>', 200);
  ```

  `Could not find a pyproject.toml or requirements.txt` と出る場合は、ステージ `@DETECTION_ML_STUDY.REVIEW.STREAMLIT_STAGE/app/` に `pyproject.toml` がありません（`LIST` で確認）。`uv run python scripts/setup_environment.py --skip-admin --skip-data --skip-workspaces` で作り直します（`review_app/pyproject.toml` を置いて Artifact Repository を付けます）。
- パッケージの取得に失敗する場合は、`SHOW STREAMLITS` の `artifact_repositories` が空でないことと、`DETECTION_ML_ROLE` に `SNOWFLAKE.PYPI_REPOSITORY_USER` が付与されていることを確認します（管理者が `setup/01_admin_setup.sql` を実行していれば付与済みです）。
- アプリを作り直す前に、旧アプリの所有者を確認します。ノートブック 05 を `ACCOUNTADMIN` で実行すると、アプリが `ACCOUNTADMIN` 所有になり、`DETECTION_ML_ROLE` では作り直せません。その場合は管理者が `DROP STREAMLIT DETECTION_ML_STUDY.REVIEW.DETECTION_ML_REVIEW_APP;` してから、`DETECTION_ML_ROLE` で作り直します。

### 06: Task、Alert、Model Monitor に関するエラー
- Task と Alert を動かすには、アカウントの `EXECUTE TASK` と `EXECUTE ALERT` が必要です（`EXECUTE ALERT` は ACCOUNTADMIN だけが付与できます）。管理者向けの設定に含まれています。
- Model Monitor に指標が出ない場合は、監視の対象期間に注意してください。Monitor は直近の期間の集計を表示します。合成データの期間が古いと、表示されないことがあります（ノートブックの説明を参照）。返る期間は実行日で変わり、2026-12-01 の実行では 2026-10-03〜2026-10-31 の 29 日分の日次指標が返りました。
- ML Lineage（`SNOWFLAKE.CORE.GET_LINEAGE`）は Enterprise Edition 以上の機能です。使えない環境では、リネージのセルが「リネージを取得できませんでした」と表示して先に進みます。
- 終了時に Task、Alert、Model Monitor が `SUSPEND` になっていることを確認してください。`SHOW TASKS IN DATABASE DETECTION_ML_STUDY` の `state` が `suspended` であればよいです。

### 04a: 既存環境で画像または結果の表が無い
2026-11-19 より前に構築した環境では、まず 00 を実行します。00 を再実行できない場合だけ、`from common import data_load; data_load.load_images(session)` と `USE DATABASE DETECTION_ML_STUDY;` を実行してから、`setup/02_tables.sql` の `RESULTS.AE_IMAGE_SCORES` と `RESULTS.AE_IMAGE_RECON_SAMPLES` のテーブル定義（ファイルの中ほどにあります）だけを実行します。旧 `FRAUD_AE`、`RESULTS.AE_SCORES`、`AE_RECON_SAMPLES` はアップグレード済み環境に残ることがありますが、teardown で削除されます。

### 07: Evaluate / Optimize が完了しない、またはコストが表示されない
- Optimize は非同期です。状態確認セルを再実行し、完了（`COMPLETED`）を示すまで後続セルを実行しません。
- `EXECUTE EXPERIMENT` は一度だけです。再試行には `CREATE OR REPLACE EXPERIMENT` が必要です。Dataset の `ADD VERSION` にも `IF NOT EXISTS` はないため、ノートブックの再実行手順に従います。
- 2026-11-18/19 のこのアカウントでは、公式に出力指標として記載される `test_score` と `is_frontier` が返らなかったため、ノートブックは `DESCRIBE EXPERIMENT` の `pareto_frontier_runs` を使います。
- `SERVERLESS_EXPERIMENT_HISTORY` と Cortex の利用履歴には遅延があります。履歴が不完全なら、コストセルだけを後から再実行します。プラットフォーム記録の時刻は米国太平洋時間（PST、UTC-8）で、計測日は JST です。
- 同じ条件でも Optimize の候補はばらつくため、holdout と業務指標のゲートで昇格を判定します。
- OpenAI モデルはクロスリージョン設定によって利用できない場合があります。07 は OpenAI モデルを必要としません。

### 07: 既存環境で新着または結果の表が無い
07 の前提メッセージに従い、まず 00 を実行します。00 を再実行できない場合だけ、`from common import data_load; data_load.load_inquiries_new(session)` を実行してから、`setup/02_tables.sql` 末尾の 07 用定義（`LLM_JUDGEMENTS`、`LLM_REVIEW_QUEUE`）を実行します。

## コスト

### 使っていないのに課金が続く
- Workspace のノートブックのサービスは、操作が無くても既定のアイドルタイムアウト（24 時間）まで動き続け、その間 Compute Pool が課金されます。使い終わったらサービスを停止してください。サービスを作るときに短いタイムアウトを選ぶこともできます。
- 動いている Task や Alert が無いかを確認します（`SHOW TASKS`、`SHOW ALERTS`）。
- 作業を終えたら `setup/99_teardown.sql` の[1 Stop / 停止]を実行します。環境を完全に削除する場合は[3 Delete / 削除]まで実行します。

### 後片付け: [3 Delete / 削除] の前に Warehouse を `DETECTION_ML_WH` 以外にする
`setup/99_teardown.sql` の [3 Delete / 削除] は、先にすべての対象（データベース、Compute Pool、EAI、ロール、Warehouse）の印（コメントの `DETECTION_ML_HANDSON`）を確認し、1 つでも印が無ければ何も削除せずに停止します。確認が通ると、データベース、Compute Pool、EAI、ロール、Warehouse の順に削除し、`DETECTION_ML_WH` は最後に削除します。このブロックは `SHOW` の結果を `RESULT_SCAN` で読むため、Warehouse が必要です。実行する前に、Snowsight のワークシートで `DETECTION_ML_WH` 以外の Warehouse（例：`COMPUTE_WH` など、自分が使える既存の Warehouse）を選んでください。`DETECTION_ML_WH` を選んだままだと、同じブロックの中でその Warehouse が削除されます。印が無くて停止したときは、[2 Check / 確認] の `SHOW` で対象を確認してください。
