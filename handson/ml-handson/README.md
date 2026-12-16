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

# Snowflake ML ハンズオン：需要予測で学ぶ ML 開発から MLOps まで

サプライチェーンの**需要予測（時系列）**を題材に、Snowflake 上で **特徴量 → 学習 → 登録 → 推論 → 説明 → 監視 → 再学習 → 系譜** までを 1 本の Notebook で通して実行します。データは Snowflake 内で生成する合成データなので、外部データや個人情報は不要です。

作成者: [@sfc-gh-yshibui](https://github.com/sfc-gh-yshibui)

本書は 2026 年 12 月時点の情報に基づきます。機能の提供状況、料金、利用可能なリージョンは変更され得るため、利用前に [Snowflake 公式ドキュメント](https://docs.snowflake.com/en/developer-guide/snowflake-ml/overview)と、[前提条件](#前提条件)を確認してください。

**目次**: [学べること](#このハンズオンで学べること) ・ [前提条件](#前提条件) ・ [クイックスタート](#クイックスタート) ・ [セットアップ](#セットアップ) ・ [Notebook を実行する](#notebook-を実行する) ・ [Step ごとの内容](#step-ごとの内容) ・ [作成されるリソース](#作成されるリソース) ・ [課金と後片付け](#課金と後片付け) ・ [トラブルシューティング](#トラブルシューティング) ・ [ファイル構成](#ファイル構成)

## このハンズオンで学べること

一般的な ML / MLOps の課題が、Snowflake のどの機能に対応するかを、実際に動かして確認します。

| 一般的な課題 | Snowflake の機能 | Step |
|---|---|---|
| 予測時点より未来の情報が特徴量に混ざる（リーク）／ラグ・移動集計の作成 | **Feature Store**（Tile 集計、point-in-time 結合）、**Datasets** | 2 |
| 実験の記録・比較、ナイーブ予測との比較 | **Experiments**、Container Runtime 上の Notebook（XGBoost） | 3 |
| モデルのバージョン管理 | **Model Registry** | 4 |
| 毎週の全系列の予測、what-if のリアルタイム推論 | バッチ推論（`mv.run()` / SQL）、**Model Serving**（REST / SQL / Python） | 5 |
| 予測の根拠の説明 | **ML Explainability**（Shapley 値） | 6 |
| 精度の劣化・ドリフトの検知 | **ML Observability**（Model Monitor：回帰） | 7 |
| 再学習と品質ゲートによる自動昇格 | **ML Jobs**、Task Graph（**Pipeline Orchestration**）、Model Registry | 8 |
| データ → 特徴量 → モデル → サービスの系譜 | **ML Lineage** | 9 |

時系列の需要予測ならではの論点（予測起点とリーク防止、ナイーブ予測との比較とバックテスト、実績の遅延確定、データドリフトとコンセプトドリフト、品質ゲート付きの再学習）も、Notebook の説明とコードで扱います。機械学習そのものの基礎（アルゴリズム、評価指標の解説）は扱いません。

### シナリオ

- 100 SKU × 20 店舗 = **2,000 系列**の日次販売実績（2024-01-01〜2026-11-01、約 207 万行）から、毎週月曜に「翌 7 日間の需要合計」を予測します（回帰、XGBoost、全系列共通のモデル）。
- モデル V1 は 〜2026-04 のデータで学習します。2026-05〜06 はホールドアウト（Model Monitor のベースライン）として学習に使いません。
- **2026-08-03 の週から**、BEVERAGE・SNACK で販促強化（実施率 8% → 約 35%）と価格改定（+8%）が起こり（**データドリフト**）、さらに販促の効きが 1.4 倍 → 2.8 倍、需要水準が +18% になります（**コンセプトドリフト**）。V1 は過小予測になり、精度が悪化します。
- これを Model Monitor で検知し、再学習パイプライン（Task Graph）で V2 を作って、品質ゲートを通れば既定バージョンを切り替えます。

```mermaid
flowchart LR
  A["Step 2<br/>Feature Store<br/>Dataset"] --> B["Step 3-4<br/>学習・Experiments<br/>Registry に V1 登録"]
  B --> C["Step 5<br/>バッチ推論<br/>Model Serving"]
  C --> D["Step 6<br/>Shapley 値で説明"]
  C --> E["Step 7<br/>Model Monitor<br/>ドリフト検知"]
  E --> F["Step 8<br/>再学習 DAG<br/>品質ゲート → V2 昇格"]
  F --> G["Step 9<br/>Lineage"]
```

## 前提条件

| 項目 | 内容 |
|---|---|
| Snowflake アカウント | **Enterprise Edition 以上**（ML Lineage に必要）。**Snowpark Container Services が使えるリージョン**。Notebooks in Workspaces と Container Runtime が使えること |
| 権限 | セットアップ時に **ACCOUNTADMIN** を使えるユーザー（ロール・ウェアハウス・コンピュートプール・アカウント権限の作成と削除のため）。作成後のハンズオン本体は、専用ロール `ML_HANDSON_ROLE` で実行します |
| ローカル環境 | Python 3.11、`pip`（または `uv`）、bash。[`~/.snowflake/connections.toml` の接続設定](https://docs.snowflake.com/en/developer-guide/snowflake-cli/connecting/configure-connections) |
| 課金 | ウェアハウス（XSMALL）、コンピュートプール（CPU のみ、1〜3 ノード）の利用料が発生します。**GPU は使いません**。終了したら必ず[停止または削除](#課金と後片付け)してください |

> [!NOTE]
> `ML_HANDSON_` で始まるオブジェクトだけを作成・削除します。既存のオブジェクトは変更しません。同名のオブジェクトがあるアカウントでは実行しないでください。

## クイックスタート

```bash
# 1. このフォルダで、Python 環境を作る
cd handson/ml-handson
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. 接続名を指定する（~/.snowflake/connections.toml に定義した接続）
export SNOWFLAKE_CONNECTION_NAME=<your_connection>

# 3. 基盤（ロール・ウェアハウス・コンピュートプール・DB・合成データ・Workspace）を作る
bash setup.sh --base
```

続いて Snowsight で、ロールを `ML_HANDSON_ROLE` に切り替え、Workspace `ML_HANDSON_DEMO` の `notebooks/demand_forecast.ipynb` を**上から順に実行**します（[Notebook を実行する](#notebook-を実行する)）。終わったら `bash teardown.sh` で全リソースを削除します。

## セットアップ

### 1. Python 環境

`setup.sh` と `src/*.py` はローカルの Python から Snowflake に接続して実行します。

```bash
cd handson/ml-handson
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

`setup.sh` は、`.venv` があればそれを、なければ PATH 上の `python` を使います（`PYTHON=<パス>` で指定もできます）。

### 2. Snowflake への接続

`~/.snowflake/connections.toml` に接続を定義します（認証方式は、キーペア・外部ブラウザ認証など、お使いのものに合わせます）。値は自分のアカウントのものに置き換えてください。

```toml
[my_connection]
account = "<your_organization>-<your_account>"
user = "<your_user>"
authenticator = "externalbrowser"
```

`setup.sh` は、ステップごとに別のプロセスで Snowflake に接続します。`externalbrowser` ではステップごとにブラウザでのログインが必要になるため、**キーペア認証**を推奨します（[公式ドキュメント](https://docs.snowflake.com/en/user-guide/key-pair-auth)）。秘密鍵はリポジトリに置かず、ファイルの権限を自分だけが読める設定（`chmod 600`）にしてください。

```toml
[my_connection]
account = "<your_organization>-<your_account>"
user = "<your_user>"
private_key_path = "<path_to_private_key>"
```

```bash
export SNOWFLAKE_CONNECTION_NAME=my_connection
```

接続の確認には、`python src/snowpark_session.py --test` が使えます。

### 3. 構築方法を選ぶ

| 方法 | コマンド | 内容 | こんなときに |
|---|---|---|---|
| **A. 基盤だけ作り、Notebook で全部作る**（おすすめ） | `bash setup.sh --base` | ロール・ウェアハウス・コンピュートプール・DB・合成データ・Workspace を作る。Step 2〜9 は Notebook を実行して自分で作る | 各 Step のコードと説明を読みながら進めたい |
| B. 全部を事前に構築する | `bash setup.sh` | 基盤に加えて、Step 2〜9（再学習の実行を除く）をコマンドラインで実行する（推論サービスの作成を含み、数分〜十数分かかります）。Notebook では結果の確認と、Step 8 の再学習の実行を行う | 時間のかかる処理（V1 の登録、推論サービスの作成、モニターの作成）を待たずに、結果から確認したい |
| B'. 構築して停止する | `bash setup.sh --suspend` | B のあとに、課金を止めるため一時停止する（再開は `sql/97_resume.sql`） | 前もって構築しておきたい |

途中で失敗したときは、表示される `bash setup.sh --from <ステップ ID>` で、そのステップから再開できます。各ステップのログは `setup.log` に記録されます。

#### 再実行したときの影響

`setup.sh` は、既存のオブジェクトを再利用するように作ってあり、途中から再開できます。ただし、次の点に注意してください。

| 対象 | 再実行時の挙動 |
|---|---|
| ロール・ウェアハウス・コンピュートプール・DB・ステージ（`00_setup.sql`） | `IF NOT EXISTS`。既存のものは変更されません |
| 合成データのテーブルと関数（`01_data.sql`） | `CREATE OR REPLACE` で、同じデータ（`HASH` から生成するため決定的）に作り直されます。構築済みの環境で `setup.sh` 全体を再実行しても、後続のステップは成功します。データの作り直しが不要なときは、`--from 02` から再開してください |
| Feature View、Dataset、モデル V1、推論サービス、モニター、予測ログ | 作成済みなら再利用します（予測ログを作り直すときは `REBUILD_LOGS`）。Step 3 は、学習を毎回やり直します（V1 の登録は、登録済みならスキップします） |
| Workspace のファイル | 上書きされます |

すべてを初期化して最初からやり直したいときは、`bash teardown.sh` で全削除してから、もう一度 `setup.sh` を実行します。

## Notebook を実行する

1. Snowsight で、ロールを **`ML_HANDSON_ROLE`** に切り替えます（ACCOUNTADMIN が所有する Container Runtime Notebook は実行できません。Experiments の Compare などもこのロールで表示されます）。
2. **Projects » Workspaces** で Workspace **`ML_HANDSON_DEMO`** を開き、`notebooks/demand_forecast.ipynb` を開きます。
3. Notebook のサービスを次のように設定して起動します。
   - コンピュートプール: `ML_HANDSON_POOL`（CPU。GPU は使いません）
   - Query warehouse: `ML_HANDSON_WH`
   - ランタイム: Latest（CPU）
4. 先頭から順にセルを実行します。各 Step は、**説明（やること・ポイント・使っている機能と公式ドキュメント URL）→ コード → 結果（表・図）** の繰り返しです。図は Plotly、Shapley 値の図は shap で描きます。

冒頭の「実行設定」セルで、Step 8 の再学習の実行を切り替えられます（既定は実行する）。

| 設定 | 既定 | 意味 |
|---|---|---|
| `RUN_RETRAIN` | `True` | Step 8: 再学習 DAG を実行する（数分かかります）。`False` なら、デプロイだけ行う |
| `DEPLOY_DAG` | `True` | Step 8: DAG を（再）デプロイする。`False` なら、デプロイ済みの DAG をそのまま実行する |
| `REBUILD_LOGS` | `False` | Step 5: 予測ログとベースラインを作り直す |

> [!NOTE]
> Step 8 は、実行するたびに新しいモデルバージョン（V2、V3…）を登録し、品質ゲートに合格すると既定バージョンを切り替えます。もう一度最初からやり直すときは、`python src/run_sql.py sql/90_reset_to_v1.sql` で V1 の状態に戻します（Dataset のバージョンも削除されます）。

## Step ごとの内容

| Step | 内容 | 主な機能 | 確認できる Snowsight の画面 |
|---|---|---|---|
| 2 | Entity（SKU × 店舗）と 3 種類の Feature View を作る。**Tile 集計**で、予測起点より前の実績だけから 7 / 28 / 91 日の集計を作る（リーク防止）。point-in-time 結合で不変の学習用 **Dataset** を作る | Feature Store、Datasets | AI & ML » Features、Dataset の Lineage |
| 3–4 | ナイーブ予測（前週と同じ）とローリングオリジンのバックテストで基準を作り、XGBoost を学習する。結果を **Experiments** に記録し、**Model Registry** に V1 を登録する | Experiments、Model Registry | AI & ML » Experiments（run の Compare）、Models » DEMAND_MODEL |
| 5-1 | 毎週の全系列をバッチ予測する（Python の `mv.run()`、SQL の `MODEL()!PREDICT`）。予測ログとベースラインを残す | Model Registry | Models » DEMAND_MODEL » Versions |
| 5-2 | 推論サービスを作る（コンテナイメージのビルドを含み、数分かかります） | Model Serving、Snowpark Container Services | Models » DEMAND_MODEL » V1 » Inference Services |
| 5-3 | 価格・販促を変えた what-if を、サービスに問い合わせる（Python / SQL / REST） | Model Serving | 同上 |
| 6 | 予測の根拠を **Shapley 値**で説明する（全体の重要度、分布、1 件の予測のウォーターフォール） | ML Explainability | – |
| 7 | **Model Monitor** で、MAPE の悪化、バイアス（過小予測）、PSI などのドリフト、カテゴリ別の劣化を確認する | ML Observability | Models » DEMAND_MODEL » Monitors |
| 8 | 再学習 → 品質ゲート → 既定バージョンの切替を **Task Graph** にして実行する。品質ゲートは「現行より MAPE が 10% 以上改善し、かつナイーブ予測より良い」 | ML Jobs、Pipeline Orchestration、Model Registry | Catalog » Explorer » ML_HANDSON_DB » DEMAND » Tasks » DEMAND_RETRAIN_DAG |
| 9 | ソース → Feature View → Dataset → モデル → サービス / モニターの**系譜**を表と図（Sankey）で確認する | ML Lineage | Models » DEMAND_MODEL » Lineage |

結果の見どころ:

- Step 7 で、V1 の MAPE が 2026-08 の週から悪化します（特に BEVERAGE・SNACK）。実績が確定する前に、入力の分布の変化（価格指数・販促フラグの PSI）も見えます。
- Step 8 で、再学習した V2 は、品質ゲート（現行より MAPE が 10% 以上改善し、かつナイーブ予測より良い）を通って既定バージョンになります。
- 合成データは決定的ですが、学習は乱数（サブサンプリング）を含むため、再現時に指標の値が小数第 3〜4 位程度変わることがあります。

## 作成されるリソース

すべて `ML_HANDSON_` プレフィックス（または、DB / スキーマ `ML_HANDSON_DB.DEMAND` の中）です。

| 種類 | オブジェクト | 説明 |
|---|---|---|
| ロール | `ML_HANDSON_ROLE` | ハンズオンの全操作に使います。SYSADMIN の下に付与します |
| アカウント権限 | BIND SERVICE ENDPOINT、EXECUTE TASK、EXECUTE MANAGED TASK | `ML_HANDSON_ROLE` に付与します（ロールの削除で消えます） |
| ウェアハウス | `ML_HANDSON_WH`（XSMALL、60 秒で自動停止） | SQL、バッチ推論、モニターの集計 |
| コンピュートプール | `ML_HANDSON_POOL`（CPU_X64_M、1〜3 ノード） | Notebook、ML Jobs、Model Serving。**GPU は使いません** |
| DB / スキーマ | `ML_HANDSON_DB.DEMAND` | Feature Store、Model Registry、Model Monitor をすべてここに置きます |
| テーブル | `PRODUCTS`（100 SKU）、`STORES`（20 店舗）、`PRICE_PROMO_PLAN`（週次の計画価格・販促・祝日）、`DAILY_SALES`（日次実績）、`DEMAND_LABELS`（予測起点 × 系列 × 正解） | 合成データ（`sql/01_data.sql`。乱数は `HASH` から作るため、何度実行しても同じデータ） |
| Feature Store | Entity `SKU_STORE`、Feature View `SKU_STORE_PROFILE_FV`、`SALES_TILES_FV`（Tile 集計）、`PRICE_PROMO_PLAN_FV` | |
| Dataset | `DEMAND_TRAINING_DS` V1（再学習で V2 以降） | |
| Experiment | `DEMAND_EXPERIMENT` | ナイーブ予測、候補 2 構成、V1 の run |
| モデル | `DEMAND_MODEL`（V1。再学習で V2 以降） | XGBoost 回帰（全系列共通）。`PREDICT` / `EXPLAIN` |
| サービス | `ML_HANDSON_DEMAND_SVC` | V1 の what-if（REST / SQL / Python） |
| 予測ログ | `DEMAND_FORECAST_LOG`、`DEMAND_MONITOR_SRC_V1`、`DEMAND_BASELINE` など | Model Monitor のソースとベースライン |
| モニター | `DEMAND_MODEL_V1_MONITOR`（再学習後は `DEMAND_MODEL_V2_MONITOR`） | 回帰（MAPE、RMSE、MAE、PSI など） |
| Task Graph | `DEMAND_RETRAIN_DAG` | 再学習 → 品質ゲート → 昇格（毎週月曜 9:00 JST。**スケジュールは常に停止状態**で、手動で実行します） |
| Workspace | `ML_HANDSON_DB.DEMAND.ML_HANDSON_DEMO` | Notebook、SQL、この README |

## 課金と後片付け

コンピュートプールは、サービスが動いていなくても IDLE 状態で課金されることがあります。作業を中断・終了するときは、次のどちらかを実行してください。

| 目的 | コマンド | 内容 |
|---|---|---|
| 一時停止（環境は残す） | `python src/run_sql.py sql/98_suspend.sql` | 推論サービス、モニター、Dynamic Table、コンピュートプールを停止します（削除しません）。再開は `python src/run_sql.py sql/97_resume.sql`（サービスが RUNNING になるまで数分） |
| **全削除** | `bash teardown.sh` | 削除対象を一覧表示し、`DELETE` と入力して確認してから、依存関係の順に全削除して、残存がないことを検証します。`--yes` で確認を省略できます |

- Snowsight の Notebook サービスは、Notebook の画面から **Stop** してください（Notebook を動かすコンピュートプールの利用が止まります）。
- `teardown.sh` が削除するのは、`ML_HANDSON_ROLE`、`ML_HANDSON_WH`、`ML_HANDSON_POOL`（プール上のサービス・ジョブを含む）、`ML_HANDSON_DB`（中のモデル・Feature Store・Dataset・Experiment・モニター・Task Graph・Workspace を含む）です。**元に戻せません**。
- Snowsight で自分で作った別の Workspace は削除されません。
- 注意: `ALTER COMPUTE POOL ... STOP ALL` は、サービスを**削除**します。一時停止には使わないでください。

## トラブルシューティング

| 症状 | 対処 |
|---|---|
| Notebook が起動しない | ロールが `ML_HANDSON_ROLE` か、コンピュートプールが RESUME 済みかを確認します |
| Experiments で run を選んで Compare すると「Error loading runs」 | Snowsight のロールを `ML_HANDSON_ROLE`（実験 `DEMAND_EXPERIMENT` の所有ロール）に切り替えます |
| Step 2・3 で `ds.read.to_pandas()` が `FileNotFoundError` を繰り返す | Container Runtime では、Ray ワーカーが別の接続で Dataset を読みます。Notebook サービスの **Query warehouse** が未設定だと失敗するので、`ML_HANDSON_WH` を設定してください（このハンズオンのコードは、セッション経由で読む `common.read_dataset_pandas()` を使うため、通常は発生しません） |
| 推論サービスが SUSPENDED / 応答しない | `ALTER SERVICE ML_HANDSON_DEMAND_SVC RESUME;`（数分かかります） |
| サービスが存在しない | `python src/run_demo.py --step 05b` で再作成します（数分かかります） |
| モニターが SUSPENDED | `DESC MODEL MONITOR ...` の `aggregation_last_error` を確認し、`ALTER MODEL MONITOR ... RESUME;` |
| Task Graph が失敗 | Snowsight の Monitoring » Task History でエラーを確認します。ML Job のログは `snowflake.ml.jobs.get_job(<id>).get_logs()` |
| `RETRAIN_MODEL` がいつまでも EXECUTING（通常は数分） | ML Job がコンピュートプールの空き待ちの可能性があります。`ML_HANDSON_POOL`（最大 3 ノード）は、推論サービス、Notebook のセッション、ML Job でそれぞれ 1 ノードを使います。使っていない Notebook のセッションを止めるか、一時的に `ALTER COMPUTE POOL ML_HANDSON_POOL SET MAX_NODES = 4;`（終わったら 3 に戻す） |
| 再学習の後に、V1 の状態へ戻したい | `python src/run_sql.py sql/90_reset_to_v1.sql`（既定・エイリアスを V1 に戻し、V2・V3 のモデル・Dataset・モニターを削除します。**Dataset のバージョンも削除しないと、次の再学習でバージョン名が重複して失敗します**） |
| `setup.sh` が途中で失敗した | 表示される `bash setup.sh --from <ステップ ID>` で再開します。原因は `setup.log` を確認します |
| ブラウザ認証（OAuth）の待ち時間切れ | `setup.sh` は 1 回だけ自動で再実行します。ブラウザでログインを完了してください。キーペア認証にすると、ステップごとのログインが不要になります |

## ファイル構成

```
ml-handson/
├── README.md                  # この手順書
├── requirements.txt           # ローカル実行に必要なパッケージ
├── setup.sh                   # 構築（事前チェック → 全ステップ → 検証。ログは setup.log）
├── teardown.sh                # 全削除（一覧表示 → 確認 → 99_teardown.sql → 検証）
├── sql/
│   ├── 00_setup.sql           # ロール・WH・DB・コンピュートプール・アカウント権限・ステージ（ACCOUNTADMIN）
│   ├── 01_data.sql            # 合成データの生成
│   ├── 07_model_monitor.sql   # Step 7: Model Monitor の作成とメトリクスの確認（Notebook と同じ文）
│   ├── 90_reset_to_v1.sql     # 再学習後に V1 の状態へ戻す
│   ├── 97_resume.sql          # 一時停止からの再開
│   ├── 98_suspend.sql         # 一時停止（削除しない）
│   └── 99_teardown.sql        # 全削除
├── notebooks/                 # Notebooks in Workspaces 用（src から生成。直接編集しない）
│   ├── demand_forecast.ipynb  # ハンズオンの Notebook（1 本。上から順に実行）
│   ├── common.py              # 定数・セッション取得・表示ヘルパー（Notebook と同じフォルダに置く）
│   └── code_bundle.yml        # Code Bundle（非対話実行）の設定。Container Runtime V3-CPU-PY3.12
└── src/
    ├── demand_forecast.py     # Notebook のソース（`# %%` セル形式。説明 Markdown とコードの唯一の正）
    ├── run_demo.py            # コマンドラインから、選んだ Step のセルを実行する（setup.sh が使う）
    ├── notebook_cells.py      # demand_forecast.py のパーサ
    ├── build_notebooks.py     # demand_forecast.py → notebooks/demand_forecast.ipynb を生成
    ├── upload_workspace.py    # Workspace を作り、Notebook・SQL・README をアップロード
    ├── check_env.py           # 作成したリソースの一覧と検証（--expect present / absent）
    ├── wait_dag.py            # Task Graph の完了待ち（Snowsight から手動実行したとき用）
    ├── run_sql.py             # SQL ファイルの実行ランナー
    ├── snowpark_session.py    # ローカル実行用の接続ヘルパー（connections.toml を読む）
    └── common.py              # notebooks/common.py の元
```

### コマンドラインから Step を実行する

`setup.sh` は、Notebook と同じセルを `run_demo.py` で実行しています。個別に実行することもできます。

```bash
cd src
python run_demo.py --list                 # Step の一覧
python run_demo.py --step 02,03           # 選んだ Step のセルを実行
python run_demo.py --step 08 --run        # Step 8 で再学習 DAG も実行する（既定はデプロイのみ）
python run_demo.py --step 08 --run-only   # 再デプロイせずに実行だけする
```

### ソースを編集する場合

Notebook は `src/demand_forecast.py` から生成します。**Notebook を直接編集せず、`.py` を編集して再生成**してください。

```bash
python src/build_notebooks.py    # notebooks/ に ipynb と common.py を生成
python src/upload_workspace.py   # Workspace に再アップロード（上書き）
```

セルの種類（`[setup]`、`[config]`、`[nb]`、`[cli]`）は `src/notebook_cells.py` の先頭を参照してください。

### Notebook の非対話実行（Code Bundle）

```sql
USE ROLE ML_HANDSON_ROLE; USE SCHEMA ML_HANDSON_DB.DEMAND;
PUT file://notebooks/* @ML_HANDSON_NOTEBOOK_STAGE/bundle/ AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
CREATE OR REPLACE CODE BUNDLE ML_HANDSON_DEMO_BUNDLE FROM '@ML_HANDSON_NOTEBOOK_STAGE/bundle/';
EXECUTE CODE BUNDLE ML_HANDSON_DEMO_BUNDLE ENTRYPOINT = 'demand_forecast.ipynb';
```

## 参考資料

- [Snowflake ML（概要）](https://docs.snowflake.com/en/developer-guide/snowflake-ml/overview)
- [Feature Store](https://docs.snowflake.com/en/developer-guide/snowflake-ml/feature-store/overview)
- [Model Registry](https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/overview)
- [ML Observability（Model Monitor）](https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/model-observability)
- [Notebooks in Workspaces](https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-overview)
- [Snowpark Container Services](https://docs.snowflake.com/en/developer-guide/snowpark-container-services/overview)

各 Step で使っている機能の公式ドキュメントの URL は、Notebook の各セルの説明に記載しています。

## データとライセンス

- 使用するデータはすべて `sql/01_data.sql` が Snowflake 内で生成する**架空の合成データ**です。外部データや個人情報は含みません。
- 本資材は、リポジトリの [LICENSE](../../LICENSE) に従います。

### 利用するライブラリ

ローカルでインストールするライブラリ（`requirements.txt`）の、主なライセンスです。Notebook は Container Runtime にインストール済みのライブラリを使います。

| ライブラリ | ライセンス |
|---|---|
| snowflake-ml-python、snowflake-snowpark-python、snowflake-core、snowflake-connector-python | Apache License 2.0 |
| xgboost | Apache License 2.0 |
| scikit-learn、pandas、nbformat | BSD 3-Clause |
| numba | BSD |
| plotly、shap | MIT |
| matplotlib | Matplotlib License（Python Software Foundation License に基づく） |
