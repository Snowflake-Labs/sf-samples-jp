# 実装方式の記録

[English](../../en/design/implementation_matrix.md)

手法ごとに、次の優先順位で実装方式を選びました。

1. **Snowflake の組み込み機能**（SQL の ML 関数、Cortex AI 関数）
2. **`snowflake.ml` の API**（Model Registry、Feature Store、Experiment Tracking、Jobs など）
3. **独自の Python 実装を ML Jobs で実行**（`snowflake.ml` にない手法）

学習・推論・集計は Snowflake 側のコンピュート（Warehouse、Container Runtime のノートブック、Compute Pool）で行い、`to_pandas()` は可視化や評価のために集計した小さな結果にだけ使います。

| モジュール | 手法 | 実装方式 | 実行場所 | 選んだ理由 |
|---|---|---|---|---|
| 01 | Z スコア | SQL（窓関数） | Warehouse | 説明しやすく、基準線として必要 |
| 01 | 時系列の異常検知 | `SNOWFLAKE.ML.ANOMALY_DETECTION`（SQL） | Warehouse | 組み込み機能。複数系列を 1 つのモデルで扱える |
| 01 | Isolation Forest | scikit-learn（ノートブック内） | Container Runtime のノートブック | データが小さく（数千行）、ML Job にするとコールドスタートの待ちが学習時間を上回る |
| 01 | LOF | scikit-learn（`jobs/lof.py`） | ML Job（LIGHT ではノートブック内） | 独自のスクリプトを ML Jobs で動かす手順（投入・状態・ログ）を体験するための例。`snowflake.ml.modeling` にも `LocalOutlierFactor` / `IsolationForest` のラッパーはあるが、ここでは scikit-learn を直接使う |
| 02 | ロジスティック回帰、XGBoost | scikit-learn / xgboost（`common/fraud_train.py`）→ Model Registry に登録 | Container Runtime のノートブック | 公開済みの scikit-learn 互換 API を使い、登録後は SQL から推論できる |
| 02 | バッチ推論 | Model Registry の `run()` / SQL の `MODEL(...)!PREDICT_PROBA` | Warehouse | データを外に出さずに推論 |
| 03 | 評価指標、閾値 | `common/metrics.py`（pandas）と SQL 集計 | ノートブック、Warehouse | 混同行列などは SQL でも出せることを見せる |
| 04a | 画像 AutoEncoder | PyTorch（`jobs/train_image_autoencoder.py`）→ Model Registry | ML Job（LIGHT ではノートブック内） | 畳み込み AutoEncoder は `snowflake.ml.modeling` にないため、PyTorch を ML Jobs で実行する。内側領域の平均 MSE と上位 k の誤差を比較し、小さな不良が平均誤差で薄まる課題を示す |
| 04b | LLM による違反判定 | `AI_FILTER` / `AI_CLASSIFY` / `AI_COMPLETE` / `AI_COUNT_TOKENS` | Warehouse（Cortex AI 関数） | 組み込み機能。SQL 1 行で判定でき、コストを事前に見積もれる |
| 05 | レビューキュー、振り分け | SQL | Warehouse | 帯の閾値を SQL で管理し、Task からも使える |
| 05 | レビュー画面 | Streamlit in Snowflake（`review_app/`） | Streamlit（コンテナ実行） | 人が判定する画面を同じアカウントの中に置く。レビュアーは `st.user` で識別し（所有者権限では `CURRENT_USER()` が全員同じ）、上長は `REVIEW.MANAGERS` の許可リストで制限する |
| 05 | 再学習 | xgboost（`jobs/retrain.py`）→ Model Registry に登録 | ML Job（LIGHT ではノートブック内） | レビュー結果をラベルとして取り込む再学習 |
| 06 | 特徴量の管理 | Feature Store（`snowflake.ml.feature_store`） | Warehouse | 特徴量の再利用と、学習・推論での一貫性 |
| 06 | 実験の比較 | Experiment Tracking（`snowflake.ml.experiment`） | ノートブック | 学習条件ごとの指標の比較 |
| 06 | バージョン管理と昇格 | Model Registry のバージョン、エイリアス（`PRODUCTION` / `CHALLENGER`） | Warehouse | 昇格・ロールバックをエイリアスの付け替えで行う |
| 06 | 定期処理 | Task グラフ（`pipelines/fraud_dag.sql`） | Warehouse | スコアリング → キュー → 指標 → ドリフト確認。`RESULTS.INFERENCE_LOG` と `MONITORING.BAND_CONFIG` の DDL は `setup/02_tables.sql` にまとめ、Task グラフは定義しない |
| 06 | 監視 | Model Monitor（`monitoring/monitor.sql`）、Alert（`monitoring/alert.sql`）、PSI（`common/mlops.py`） | Warehouse | 性能・ドリフトの監視とアラート |
| 06 | リネージ | ML Lineage | Warehouse | データからモデルまでの追跡 |
| 07 | LLMOps | `CREATE AI FUNCTION`、Datasets、`AI_FUNCTION_EVALUATION` / `AI_FUNCTION_OPTIMIZATION` | サーバーレス Experiment、Warehouse | 組み込みの Evaluate / Optimize と AI 関数の版管理で、評価、品質・費用の選択、ホールドアウト（holdout）ゲート、昇格、ロールバックを実演する。`AI_CLASSIFY` は比較用の組み込みベースラインであり、Optimize は `AI_COMPLETE` を 1 回だけ呼ぶカスタム AI 関数または関数本体を対象にする。昇格ゲートは、holdout の業務スコアの改善幅 0.02 以上、シード比コスト 5 倍以下、新着スライスの低下が 0.05 以内、の 3 つをすべて満たすこと。組み込み関数との比較の許容幅 ε も 0.02（ゲートの改善幅と同じ値）にしている。 |

## RUN_MODE（FULL / LIGHT）

- ML Job を使うモジュール（01、04a、05）は、`FULL` で `jobs.submit` により Compute Pool に投入し、`LIGHT` では同じスクリプトを `jobs.run_local` でノートブックのプロセス内で実行します。スクリプトは `main(argv, session)` を持ち、どちらの経路でも同じ結果テーブル・モデルの版を作ります。06 には `RUN_MODE` がなく、`RETRAIN_JOB = True` のときだけ `jobs/retrain.py` を ML Job として投入します（既定は `False` で、05 が登録した V2 を使います）。
- 04b は、`FULL` で 300 件すべてを、`LIGHT` で層化抽出した 60 件を LLM で判定します。
- 07 は `FULL` で `llama3.1-8b` と `claude-haiku-4-5` を候補にし、`LIGHT` では `llama3.1-8b` だけにします。両方とも `claude-sonnet-4-6` を改善案を作るモデル（reflection model）に、`balanced` と `ultra-light` を使います。Evaluate の繰り返しは FULL で 3 回、LIGHT で 1 回です。

## 機能の提供状況

機能の提供状況（GA / Preview）、必要なエディション・リージョン・権限は変わります。確認した内容と日付は [`requirements.md`](requirements.md) に記録しています。
