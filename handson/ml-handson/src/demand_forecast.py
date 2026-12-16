# %% [markdown]
# # Snowflake ML で需要予測：学習から MLOps まで（ハンズオン Notebook）
# サプライチェーンの需要予測（時系列）を題材に、**特徴量 → 学習 → 登録 → 推論 → 説明 → 監視 → 再学習 → 系譜**までを 1 本の Notebook で通して実行します。
# 100 SKU × 20 店舗 = 2,000 系列の日次販売実績（2024-01〜2026-11、合成データ）から、毎週月曜に「翌 7 日間の需要合計」を予測します。
#
# **シナリオ**: V1 は 〜2026-04 のデータで学習します。2026-08 の週から販促強化と価格改定で需要の水準と販促の効きが変わり、V1 の精度が落ちます（**ドリフト**）。これを Model Monitor で検知し、再学習パイプラインで V2 に切り替えます。
#
# ## ハンズオンの流れ
# | Step | やること | 主な機能 |
# |---|---|---|
# | 2 | 予測起点より前の実績だけで特徴量を作り（リーク防止）、不変の学習データにする | Feature Store（Tile 集計）、Dataset |
# | 3–4 | ナイーブ予測と比べながら学習し、Experiments に記録して Registry に V1 を登録 | Experiments、Model Registry |
# | 5-1 | 毎週の全系列をバッチ予測（Python / SQL）。予測ログとベースラインを残す | Model Registry（`mv.run`、SQL 関数） |
# | 5-2 | 常駐する推論サービスを作る（Model Serving） | Snowpark Container Services |
# | 5-3 | 価格・販促を変えた what-if を、推論サービスに問い合わせる（Python / SQL / REST） | Model Serving |
# | 6 | 予測が大きい理由を Shapley 値で説明 | ML Explainability |
# | 7 | MAPE の悪化とドリフトを検知（カテゴリ別・バイアスも） | ML Observability（Model Monitor） |
# | 8 | 再学習 → 品質ゲート → 既定バージョンの切替を DAG で自動化して実行 | ML Jobs、Task Graph、Model Registry |
# | 9 | ソース → 特徴量 → Dataset → モデル → サービス / モニターの系譜 | ML Lineage |
#
# ## この Notebook の使い方
# - **上から順に実行**します。各 Step は、説明（Markdown）→ コードの繰り返しで、説明に「やること」「ポイント」「使っている機能と公式ドキュメント URL」を書いています。
# - **ロール**は `ML_HANDSON_ROLE` を使います（ACCOUNTADMIN が所有する Container Runtime Notebook は実行できません）。Snowsight のロールも `ML_HANDSON_ROLE` に切り替えると、Experiments の Compare などが表示されます。
# - **Notebook サービス**の設定: コンピュートプール `ML_HANDSON_POOL`（CPU）、Query warehouse `ML_HANDSON_WH`、ランタイムは Latest（CPU）。GPU は使いません。
# - 時間のかかる処理（V1 の登録、予測ログの書き込み、推論サービスの作成、モニターの作成）は、**作成済みなら自動でスキップ**して結果だけ表示します。`setup.sh` で事前に構築した場合は、短時間で終わります。`setup.sh --base` の場合は、この Notebook がそれらを作るので、その分の時間がかかります。
# - 再学習 DAG の実行（Step 8）だけは、次の「実行設定」セルで切り替えます。
# - 表と図は `common.table()` / `common.show()` で表示します。
#
# **参考**
# - Snowflake ML 全体: https://docs.snowflake.com/en/developer-guide/snowflake-ml/overview
# - Notebooks in Workspaces: https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-overview
# - Plotly（図の描画）: https://plotly.com/python/

# %% [markdown]
# ## 実行設定
# **やること**: 実行を切り替える設定を、ここにまとめています。通常は変えなくて構いません。
#
# | 設定 | 既定 | 意味 |
# |---|---|---|
# | `RUN_RETRAIN` | `True` | Step 8: 再学習 DAG を**実行**する（数分かかります）。`False` なら、DAG の定義とデプロイだけを行い、実行はしない |
# | `DEPLOY_DAG` | `True` | Step 8: DAG を（再）デプロイする。`False` なら、デプロイ済みの DAG をそのまま実行する |
# | `REBUILD_LOGS` | `False` | Step 5: 予測ログとベースラインを作り直す。通常は作成済みのものを再利用する（作り直すのは、ログを初期化したいときだけ） |

# %% [config] 実行設定
RUN_RETRAIN = True      # Step 8: 再学習 DAG を実行する（数分かかります）。False ならデプロイのみ
DEPLOY_DAG = True       # Step 8: DAG を（再）デプロイする。False ならデプロイ済みの DAG をそのまま実行する
REBUILD_LOGS = False    # Step 5: 予測ログ・ベースラインを作り直す（通常は既存を再利用）

# %% [markdown]
# ## 共通の準備: ライブラリと Snowflake セッション
# **やること**: 全 Step で使うライブラリを読み込み、Snowflake のセッションを取得します。
#
# **ポイント**
# - `get_session()`（`common.py`）は、実行中のセッション（`get_active_session()`）を返します。ロール `ML_HANDSON_ROLE`・ウェアハウス `ML_HANDSON_WH`・スキーマ `ML_HANDSON_DB.DEMAND` を設定します。
# - 起動中の Notebook のカーネルに古い `common` が残っていても、`importlib.reload` で最新の `common.py` を読み直します。
#
# **使っている機能・ライブラリ**
# | 機能 / ライブラリ | 役割 | ドキュメント |
# |---|---|---|
# | Snowpark Python `Session` | Snowflake への接続と SQL / DataFrame の実行 | https://docs.snowflake.com/en/developer-guide/snowpark/python/creating-session |
# | Plotly | 図の描画（`fig.show()`） | https://plotly.com/python/ |

# %% [setup] 共通: ライブラリ・定数・Snowflake セッション
import importlib
import json
import sys
import time
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import snowflake.snowpark.functions as F
from plotly.subplots import make_subplots

import common
importlib.reload(common)   # 起動中の Notebook のカーネルに古い common が残っていても、最新の common.py を読み直す
from common import (BASELINE_TRAIN_END, COMPUTE_POOL, DAG_STAGE, DATABASE, DATASET_NAME, DRIFT_START, EXPERIMENT_NAME,
                    FEATURE_COLS, JOB_STAGE, KEY_COLS, LABEL_COL, MODEL_NAME, MONITOR_NAME, SCHEMA, SERVICE_NAME,
                    TS_COL, WAREHOUSE, get_session, in_notebook, read_dataset_pandas, server_now_ms, show, show_plt,
                    table, table_exists, wait_task_graph)

session = get_session()
print("role:", session.get_current_role(), "| warehouse:", session.get_current_warehouse(), "| schema:", session.get_current_schema())

# ==== STEP 02: Feature Store ====

# %% [markdown]
# ## Step 2: Feature Store — 予測起点より前の実績だけで特徴量を作る
# 需要予測では「予測起点より前の実績だけ」から特徴量を作ること（リーク防止）が最重要です。
# - Entity `SKU_STORE`（結合キー `SKU_ID` + `STORE_ID`）= 予測する系列の単位
# - Feature View を 3 種類登録します
#   - `SKU_STORE_PROFILE_FV`: 商品・店舗の属性。**External FV**（`refresh_freq=None` → View として実装）
#   - `SALES_TILES_FV`: 日次販売実績の **Tile 集計**（直近 7 / 28 / 91 日の合計、前週の合計、平均価格、販促率）。日次の Tile を事前集計して保持し、point-in-time で任意の起点の特徴量を作る
#   - `PRICE_PROMO_PLAN_FV`: 翌週の計画価格・販促・祝日。**予測時点で既知の将来変数**（実績ではなく計画値）
# - スパイン（予測起点 × 系列 × 正解）と point-in-time 結合して、学習用の**不変な Dataset**（バージョン付き）を生成します
#
# | 実行の扱い | Snowsight で確認する画面 |
# |---|---|
# | 登録済みの Feature View と Dataset があれば再利用します | AI & ML » Features（Entities・Feature Views）、Dataset の Lineage タブ |
#
# **参考**: Feature Store — https://docs.snowflake.com/en/developer-guide/snowflake-ml/feature-store/overview

# %% [markdown]
# ### 2.1 Feature Store を開く
# **やること**: スキーマ `ML_HANDSON_DB.DEMAND` を Feature Store として開きます。
# `CreationMode.CREATE_IF_NOT_EXIST` なので、無ければ作成し、あれば再利用します（再実行しても安全）。
#
# **ポイント**
# - Feature Store の実体は「スキーマ」です。Feature View は Dynamic Table や View、Entity や Feature View のメタデータはタグとして、そのスキーマに作られます。
#
# **使っている機能・ライブラリ**
# | 機能 / ライブラリ | 役割 | ドキュメント |
# |---|---|---|
# | Snowflake Feature Store（`FeatureStore`） | 特徴量の定義・保存・取得を一元管理 | https://docs.snowflake.com/en/developer-guide/snowflake-ml/feature-store/overview |

# %%
from snowflake.ml.feature_store import CreationMode, Entity, Feature, FeatureStore, FeatureView

# Feature Store の実体はスキーマ。デモでは ML_HANDSON_DB.DEMAND をそのまま Feature Store として使う
fs = FeatureStore(
    session=session,
    database=DATABASE,
    name=SCHEMA,
    default_warehouse=WAREHOUSE,
    creation_mode=CreationMode.CREATE_IF_NOT_EXIST,
)

# %% [markdown]
# ### 2.2 Entity: 特徴量の「主語」と結合キー
# **やること**: 予測する単位である「SKU × 店舗」を Entity `SKU_STORE` として登録します。結合キーは `SKU_ID` と `STORE_ID` です。
#
# **ポイント**
# - Entity は Feature View をつなぐ「主語」です。同じ Entity を持つ Feature View は、結合キーで自動的に結合できます。
# - 結合キーは登録後に変更できません。
# - 2,000 系列（100 SKU × 20 店舗）が、この Entity の 1 行ずつに対応します。
#
# **使っている機能**: `Entity` / `FeatureStore.register_entity` — https://docs.snowflake.com/en/developer-guide/snowflake-ml/feature-store/overview

# %% Entity: 特徴量の「主語」と結合キー（結合キーは登録後に変更できない）
sku_store = Entity(name="SKU_STORE", join_keys=KEY_COLS, desc="需要を予測する系列の単位（SKU × 店舗）")
if "SKU_STORE" not in [r["NAME"] for r in fs.list_entities().collect()]:
    fs.register_entity(sku_store)
registered = {(r["NAME"], r["VERSION"]) for r in fs.list_feature_views().collect()}


def get_or_register(fv, version="V1", **kw):
    """Feature View のパイプライン定義は登録後に変更できない（変更は新バージョン）。登録済みなら再利用する。"""
    if (fv.name, version) in registered:
        return fs.get_feature_view(fv.name, version)
    return fs.register_feature_view(fv, version=version, **kw)


# %% [markdown]
# ### 2.3 External Feature View: 商品・店舗プロファイル
# **やること**: 商品（カテゴリ）と店舗（地域・規模）の静的な属性を、`PRODUCTS × STORES` の全組み合わせとして Feature View にします。
#
# **ポイント**
# - `refresh_freq=None` にすると **External Feature View**（実体は View）になります。属性は変わらないので、追加のストレージもリフレッシュも不要です。
# - カテゴリや地域は、XGBoost に渡せるよう序数（`CATEGORY_CODE`、`REGION_CODE`）にしています。文字列の `CATEGORY` / `REGION` は Model Monitor のセグメント用です。
# - `attach_feature_desc` で各特徴量に説明を付けておくと、Snowsight の Feature Store 画面に表示されます。
#
# **使っている機能**: `FeatureView`（External） — https://docs.snowflake.com/en/developer-guide/snowflake-ml/feature-store/overview

# %% External Feature View: 商品・店舗プロファイル（静的。View として実装され追加ストレージなし）
profile_df = session.sql("""
    SELECT
        p.SKU_ID, s.STORE_ID,
        CASE p.CATEGORY WHEN 'BEVERAGE' THEN 0 WHEN 'SNACK' THEN 1 WHEN 'FROZEN' THEN 2 WHEN 'DAILY' THEN 3 ELSE 4 END AS CATEGORY_CODE,
        CASE s.REGION WHEN 'KANTO' THEN 0 WHEN 'KANSAI' THEN 1 WHEN 'CHUBU' THEN 2 WHEN 'KYUSHU' THEN 3 ELSE 4 END      AS REGION_CODE,
        s.STORE_SIZE,
        p.CATEGORY, s.REGION                              -- モニターのセグメント用（文字列）
    FROM PRODUCTS p CROSS JOIN STORES s
""")
profile_fv = get_or_register(FeatureView(
    name="SKU_STORE_PROFILE_FV",
    entities=[sku_store],
    feature_df=profile_df,
    refresh_freq=None,  # None = External（View）
    desc="商品・店舗の属性（カテゴリ・地域・店舗規模）",
).attach_feature_desc({
    "CATEGORY_CODE": "カテゴリの序数（BEVERAGE=0, SNACK=1, FROZEN=2, DAILY=3, DAIRY=4）",
    "REGION_CODE": "地域の序数",
    "STORE_SIZE": "店舗規模の係数",
    "CATEGORY": "カテゴリ名（モニターのセグメント用）",
    "REGION": "地域名（モニターのセグメント用）",
}))

# %% [markdown]
# ### 2.4 Tile 集計 Feature View: 日次販売実績から「直近 N 日の合計」を作る
# **やること**: 日次の販売実績 `DAILY_SALES` から、予測起点ごとの直近 7 / 28 / 91 日の販売数、前週（7 日前から 7 日分）の販売数、直近 28 日の平均価格・販促率を、**Tile 集計**で作ります。
#
# **ポイント**
# - `feature_granularity="1d"` は Tile（部分集計）の大きさです。日次の Tile を Dynamic Table に保持し、クエリ時に Tile をつなげて「直近 7 日」などを作ります。**生データを毎回全走査しません。**
# - `Feature.sum("UNITS", "7d")` が窓の長さ、`offset="7d"` が「窓を 7 日ずらす」指定です（前週比の特徴量に使う）。
# - 窓は **予測起点の前日まで**（起点当日は含まない）です。これがリーク防止の要で、後の「図 2-2」で確かめます。
# - 要件: snowflake-ml-python 1.24.0 以上。学習データの生成では `join_method="cte"` を指定します（後述）。
#
# **使っている機能**: Tile 集計（`Feature.sum` / `Feature.avg`、`feature_granularity`、`offset`） — https://docs.snowflake.com/en/developer-guide/snowflake-ml/feature-store/advanced-feature-engineering

# %% Tile 集計 Feature View: 日次販売実績から、直近 N 日の合計・平均を point-in-time 正しく計算する
# feature_granularity = Tile の大きさ（1 日）。日次の Tile を refresh_freq ごとに増分更新し、
# クエリ時に Tile をつなげて「直近 7 日 / 28 日 / 91 日」を作る（生データを毎回全走査しない）
sales_fv = get_or_register(FeatureView(
    name="SALES_TILES_FV",
    entities=[sku_store],
    feature_df=session.table("DAILY_SALES"),
    timestamp_col="SALES_DATE",
    feature_granularity="1d",
    refresh_freq="1 day",
    features=[
        Feature.sum("UNITS", "7d").alias("UNITS_7D"),
        Feature.sum("UNITS", "7d", offset="7d").alias("UNITS_PREV_7D"),   # offset: 1 つ前の週（前週比のため）
        Feature.sum("UNITS", "28d").alias("UNITS_28D"),
        Feature.sum("UNITS", "91d").alias("UNITS_91D"),
        Feature.avg("PRICE", "28d").alias("AVG_PRICE_28D"),
        Feature.avg("PROMO_FLAG", "28d").alias("PROMO_RATE_28D"),
    ],
    desc="日次販売実績の Tile 集計（直近 7/28/91 日の販売数、前週の販売数、平均価格、販促率）",
))

# %% [markdown]
# ### 2.5 Managed Feature View: 翌週の計画（予測時点で既知の将来変数）
# **やること**: 予測対象の週の「計画価格・販促の有無・祝日日数」を Feature View にします。
#
# **ポイント**
# - 需要予測では、**予測の時点で分かっている将来の値**（計画価格、販促計画、カレンダー）を特徴量にできます。実績ではなく計画値なので、リークではありません。
# - `timestamp_col="WEEK_START"` は計画の対象週の開始日（= 予測起点）です。スパインの起点と point-in-time で結合されます。
# - `refresh_freq="1 day"` を指定したので **Managed Feature View**（Dynamic Table）になり、元のテーブルの変更が自動で反映されます。`block=True` は初回のリフレッシュ完了まで待ちます。
# - `refresh_mode` を指定しない（AUTO）と、2026-11-20 以降の Dynamic Table は **ADAPTIVE**（増分更新を基本に、必要なら再初期化）で作られます。このハンズオンの Feature View も同じです。増分更新に固定するなら `refresh_mode` を明示します。
#
# **使っている機能**: Managed `FeatureView`（Dynamic Table） — https://docs.snowflake.com/en/developer-guide/snowflake-ml/feature-store/overview ／ Dynamic Tables — https://docs.snowflake.com/en/user-guide/dynamic-tables-about

# %% Managed Feature View: 翌週の計画（予測時点で既知の将来変数）
plan_df = session.sql("""
    SELECT
        pl.SKU_ID, pl.STORE_ID, pl.WEEK_START,
        pl.PLANNED_PRICE, pl.PLANNED_PROMO, pl.HOLIDAY_DAYS,
        pl.PLANNED_PRICE / p.BASE_PRICE            AS PRICE_INDEX,
        WEEKISO(pl.WEEK_START)                     AS WEEK_OF_YEAR,
        MONTH(pl.WEEK_START)                       AS MONTH
    FROM PRICE_PROMO_PLAN pl JOIN PRODUCTS p USING (SKU_ID)
""")
plan_fv = get_or_register(FeatureView(
    name="PRICE_PROMO_PLAN_FV",
    entities=[sku_store],
    feature_df=plan_df,
    timestamp_col="WEEK_START",   # 計画の対象週の開始（= 予測起点）
    refresh_freq="1 day",
    desc="翌週の計画価格・販促・祝日日数（予測時点で既知の将来変数）",
).attach_feature_desc({
    "PLANNED_PRICE": "計画価格（円）",
    "PLANNED_PROMO": "販促の有無（計画）",
    "HOLIDAY_DAYS": "対象週に含まれる祝日・大型連休の日数",
    "PRICE_INDEX": "計画価格 / 基準価格",
    "WEEK_OF_YEAR": "ISO 週番号",
    "MONTH": "月",
}), block=True)

# %% [markdown]
# ### 登録した Feature View の一覧
# `list_feature_views()` で、登録済みの Feature View と、更新頻度（`REFRESH_FREQ`）・状態（`SCHEDULING_STATE`）を確認します。
# External（View）は `REFRESH_FREQ` が空、Managed（Dynamic Table）は `1 day` になっているはずです。
# Snowsight では AI & ML » Features（Entities・Feature Views）からも同じ内容を見られます。

# %%
table(fs.list_feature_views().select("NAME", "VERSION", "REFRESH_FREQ", "SCHEDULING_STATE").to_pandas())

# %% [markdown]
# #### 図 2-1: デモの合成データ — 8 月から何が変わるのか
# **見ること**: 日次販売実績を週・カテゴリごとに集計し、(上) 週間販売数、(下) 販促実施率を描きます。
# 2026-08-03（点線）の週から、**BEVERAGE と SNACK だけ**で販促が増え（約 8% → 約 34%）、販売数の水準が上がります。他のカテゴリは変わりません。
# V1（〜2026-04 の実績で学習）は、この変化を知らないので、8 月以降は過小予測になります（Step 5・7 で確認します）。
#
# **使っているもの**
# - Snowpark DataFrame / SQL で **Snowflake 内で集計**してから、小さな結果だけを pandas に取り出します — https://docs.snowflake.com/en/developer-guide/snowpark/python/working-with-dataframes
# - Plotly（`plotly.express`、`make_subplots`） — https://plotly.com/python/plotly-express/ ／ https://plotly.com/python/subplots/

# %%

weekly = session.sql("""
    SELECT DATE_TRUNC('week', d.SALES_DATE)::DATE AS WEEK, p.CATEGORY,
           SUM(d.UNITS) AS UNITS, AVG(d.PROMO_FLAG) AS PROMO_RATE
    FROM DAILY_SALES d JOIN PRODUCTS p USING (SKU_ID)
    WHERE d.SALES_DATE >= '2025-01-01' AND d.SALES_DATE < '2026-11-01'
    GROUP BY 1, 2 ORDER BY 1, 2
""").to_pandas()

COLORS = {"BEVERAGE": "#1f77b4", "SNACK": "#ff7f0e", "FROZEN": "#7f7f7f", "DAILY": "#9ecae1", "DAIRY": "#bdbdbd"}
fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08,
                    subplot_titles=("週間販売数（カテゴリ別）", "販促実施率（カテゴリ別）"))
for cat, g in weekly.groupby("CATEGORY"):
    fig.add_trace(go.Scatter(x=g["WEEK"], y=g["UNITS"], name=cat, mode="lines", line=dict(color=COLORS.get(cat))), row=1, col=1)
    fig.add_trace(go.Scatter(x=g["WEEK"], y=g["PROMO_RATE"], name=cat, mode="lines", showlegend=False,
                             line=dict(color=COLORS.get(cat))), row=2, col=1)
for r in (1, 2):   # ドリフト開始週（2026-08-03）に縦線
    fig.add_shape(type="line", x0="2026-08-03", x1="2026-08-03", y0=0, y1=1, xref="x", yref="y domain" if r == 1 else "y2 domain",
                  line=dict(color="red", dash="dot"))
fig.add_annotation(x="2026-08-03", y=1, yref="y domain", text="2026-08-03 販促強化・価格改定", showarrow=False,
                   xanchor="right", yanchor="bottom", font=dict(color="red"))
fig.update_layout(height=560, template="plotly_white", legend_title_text="カテゴリ", margin=dict(t=60, b=40))
fig.update_yaxes(title_text="個 / 週", row=1, col=1)
fig.update_yaxes(title_text="割合", tickformat=".0%", row=2, col=1)
show(fig)

# %% [markdown]
# ### 2.6 学習用 Dataset の生成（point-in-time 結合）
# **やること**: 「どの系列の・どの起点の・正解は何か」を表す **スパイン**（`DEMAND_LABELS`）に、3 つの Feature View を point-in-time で結合し、バージョン付きの不変な **Dataset** `V1` として保存します。
#
# **ポイント**
# - Dataset の予測起点は 2024-04〜2026-06 です（V1 の学習に使うのは 〜2026-04。2026-05〜06 はホールドアウト＝ベースライン）。
# - `spine_timestamp_col` を指定すると、各行の予測起点**以前**の特徴量だけが結合されます（**リーク防止**）。
# - `join_method="cte"` は Tile 集計の Feature View を含むときに指定します（ドキュメントは `generate_training_set` で明記。API リファレンスでは内部用の引数とされており、変更される可能性があります）。
# - Dataset は **不変**です。同じ名前・バージョンは作り直せないため、作成済みなら `load_dataset` で再利用します（再実行してもエラーにしません）。
# - 作成した Dataset は ML Lineage の起点になり、Step 4 で登録するモデルとつながります（Step 9）。
#
# **使っている機能**: `FeatureStore.generate_dataset`、`snowflake.ml.dataset` — https://docs.snowflake.com/en/developer-guide/snowflake-ml/dataset ／ https://docs.snowflake.com/en/developer-guide/snowflake-ml/feature-store/advanced-feature-engineering

# %% 学習用 Dataset の生成
# spine = 「どの系列の・どの起点の・正解は何か」。予測起点は 2024-04 〜 2026-06（V1 の学習は 2026-04 まで、2026-05〜06 はホールドアウト）
spine_df = session.table("DEMAND_LABELS").filter("ORIGIN_DATE < '2026-07-01'")
features = [profile_fv.slice(["CATEGORY_CODE", "REGION_CODE", "STORE_SIZE"]), sales_fv, plan_fv]

existing = [r["version"] for r in session.sql(f"SHOW VERSIONS IN DATASET {DATASET_NAME}").collect()] \
    if session.sql(f"SHOW DATASETS LIKE '{DATASET_NAME}'").collect() else []
if "V1" in existing:  # Dataset のバージョンは不変。既にあれば再利用する（再実行してもエラーにしない）
    from snowflake.ml import dataset as sf_dataset
    dataset = sf_dataset.load_dataset(session, DATASET_NAME, "V1")
else:
    dataset = fs.generate_dataset(
        name=DATASET_NAME,
        version="V1",
        spine_df=spine_df,
        features=features,
        spine_timestamp_col=TS_COL,   # 各行の起点以前の特徴量だけを結合（リーク防止）
        spine_label_cols=[LABEL_COL],
        join_method="cte",            # Tile 集計 Feature View を含むときは cte を指定する
        desc="需要予測 学習データ（予測起点 2024-04〜2026-06）",
    )

# %% [markdown]
# ### Dataset を pandas に読み込み、要約する
# **やること**: Dataset V1 を pandas DataFrame に読み込み、形状と、特徴量ごとの平均・最小・最大を表で確認します。
#
# **ポイント**: `common.read_dataset_pandas()` は `to_snowpark_dataframe().to_pandas()` で読みます。Container Runtime の `ds.read.to_pandas()` は Ray ワーカーが別の接続で読むため、Notebook サービスの Query warehouse が未設定だと失敗するためです（詳細は `common.py`）。
#
# **使っているもの**: pandas `DataFrame.describe` — https://pandas.pydata.org/docs/

# %%
train_pdf = read_dataset_pandas(dataset)   # Ray を使わずセッション経由で読む（common.read_dataset_pandas）
print(train_pdf.shape)
table(train_pdf[FEATURE_COLS + [LABEL_COL]].describe().T[["mean", "min", "max"]])

# %% [markdown]
# #### 図 2-2: Tile 集計のしくみ — 窓の合計が Feature Store の値と一致する
# **見ること**: 1 つの系列（`S001` × `T01`）の、最後の予測起点（2026-06-29）の直前 91 日間の日次販売数を棒グラフにします。
# 色は、**直近 7 日（濃い青）**、**その前の 7 日（水色）**、**28 日の残り（薄い青）**、**91 日の残り（灰）**、**これから予測する 7 日（オレンジ）**です。
# 棒グラフから自分で合計した値が、Dataset に入っている `UNITS_7D` / `UNITS_PREV_7D` / `UNITS_28D` / `UNITS_91D` と一致することを確かめます。
# 窓が「起点の前日まで」で、これから予測する週（オレンジ）を含まないこと、つまり**リークしていないこと**が分かります。
#
# **使っているもの**: Plotly `go.Bar` — https://plotly.com/python/bar-charts/

# %%

sku, store = "S001", "T01"
row = train_pdf[(train_pdf["SKU_ID"] == sku) & (train_pdf["STORE_ID"] == store)].sort_values(TS_COL).iloc[-1]
origin = pd.Timestamp(row[TS_COL]).tz_localize(None).normalize()

daily = session.sql(f"""
    SELECT SALES_DATE::DATE AS D, UNITS FROM DAILY_SALES
    WHERE SKU_ID = '{sku}' AND STORE_ID = '{store}'
      AND SALES_DATE >= DATEADD(day, -91, '{origin:%Y-%m-%d}') AND SALES_DATE < DATEADD(day, 7, '{origin:%Y-%m-%d}')
    ORDER BY 1
""").to_pandas()
daily["D"] = pd.to_datetime(daily["D"])
days_before = (origin - daily["D"]).dt.days   # 起点の何日前か（起点当日 = 0）


def window_sum(start, end):   # 起点の start 日前〜end 日前（含む）の合計
    return int(daily.loc[days_before.between(start, end), "UNITS"].sum())


check = pd.DataFrame({
    "特徴量": ["UNITS_7D", "UNITS_PREV_7D", "UNITS_28D", "UNITS_91D"],
    "窓（起点から見て）": ["1〜7 日前", "8〜14 日前", "1〜28 日前", "1〜91 日前"],
    "棒グラフから自分で合計": [window_sum(1, 7), window_sum(8, 14), window_sum(1, 28), window_sum(1, 91)],
    "Dataset の値": [int(row[c]) for c in ("UNITS_7D", "UNITS_PREV_7D", "UNITS_28D", "UNITS_91D")],
})
check["一致"] = check["棒グラフから自分で合計"] == check["Dataset の値"]
table(check)


def bucket(d):
    if d < 0:
        return "予測する 7 日（正解）"
    if 1 <= d <= 7:
        return "直近 7 日（UNITS_7D）"
    if 8 <= d <= 14:
        return "その前の 7 日（UNITS_PREV_7D）"
    if 15 <= d <= 28:
        return "28 日の残り（UNITS_28D）"
    return "91 日の残り（UNITS_91D）"


daily["区分"] = days_before.map(bucket)
palette = {"直近 7 日（UNITS_7D）": "#08519c", "その前の 7 日（UNITS_PREV_7D）": "#6baed6", "28 日の残り（UNITS_28D）": "#c6dbef",
           "91 日の残り（UNITS_91D）": "#bdbdbd", "予測する 7 日（正解）": "#ff7f0e"}
fig = go.Figure()
for name, g in daily.groupby("区分"):
    fig.add_trace(go.Bar(x=g["D"], y=g["UNITS"], name=name, marker_color=palette[name]))
fig.add_shape(type="line", x0=origin, x1=origin, y0=0, y1=1, yref="paper", line=dict(color="red", dash="dot"))
fig.add_annotation(x=origin, y=1, yref="paper", text="予測起点", showarrow=False, xanchor="left", yanchor="bottom", font=dict(color="red"))
fig.update_layout(title=f"{sku} × {store} の日次販売数（予測起点 {origin:%Y-%m-%d} の前 91 日と、これから予測する 7 日）",
                  height=420, template="plotly_white", bargap=0.05, yaxis_title="個 / 日", legend_title_text="特徴量の窓")
show(fig)

# %% [markdown]
# #### 図 2-3: 学習データの分布
# **見ること**: (左) 予測起点の月ごとの行数（系列数 2,000 × 週数）、(右) 正解（翌 7 日間の需要合計）のヒストグラムです。
# 需要は 0 に近い小さな値が多く、右に長い裾を持つ（一部の系列で大きい）分布です。
# だから評価では、誤差の絶対値（RMSE）だけでなく、**系列ごとの誤差率（MAPE）や全体の誤差の割合（WAPE）**を見ます（Step 3）。
#
# **使っているもの**: Plotly `go.Bar`、`go.Histogram`、`make_subplots` — https://plotly.com/python/subplots/

# %%
tp = train_pdf.copy()
tp["起点の月"] = pd.to_datetime(tp[TS_COL]).dt.tz_localize(None).dt.to_period("M").astype(str)
by_month = tp.groupby("起点の月").size().reset_index(name="行数")
fig = make_subplots(rows=1, cols=2, subplot_titles=("予測起点の月ごとの行数", "正解（翌 7 日間の需要合計）の分布"))
fig.add_trace(go.Bar(x=by_month["起点の月"], y=by_month["行数"], marker_color="#1f77b4", showlegend=False), row=1, col=1)
fig.add_trace(go.Histogram(x=tp[LABEL_COL], nbinsx=60, marker_color="#ff7f0e", showlegend=False), row=1, col=2)
fig.update_xaxes(title_text="個 / 7 日", row=1, col=2)
fig.update_yaxes(title_text="行数", row=1, col=1)
fig.update_yaxes(title_text="行数", row=1, col=2)
fig.update_layout(height=380, template="plotly_white", margin=dict(t=60))
show(fig)

# ==== STEP 03: 学習・Experiments・Registry 登録 ====

# %% [markdown]
# ## Step 3–4: 学習・Experiments・Model Registry — ナイーブ予測を基準に V1 を学習して登録する
# 需要予測では、学習したモデルが良いかどうかを、**ナイーブ予測（前週と同じ）**と比べて判断します。
# - Step 2 の Dataset V1 を読み込み、時間で学習期間（〜2026-04）とホールドアウト（2026-05〜06）に分けます
# - ナイーブ予測と XGBoost の候補 2 構成を、ローリングオリジン・バックテストで比べ、**Experiments** に run として記録します
# - 最良の構成を学習期間全体で学習し、**Model Registry** に V1 として登録します（`enable_explainability=True`。登録済みならスキップします）
#
# | 実行の扱い | Snowsight で確認する画面 |
# |---|---|
# | 学習・比較を実行します。V1 が登録済みなら、登録をスキップして結果を表示します | AI & ML » Experiments（run の Compare）、Models » DEMAND_MODEL（Versions・Metrics）。ロールは `ML_HANDSON_ROLE` |
#
# **参考**: Experiments — https://docs.snowflake.com/en/developer-guide/snowflake-ml/experiments ／ Model Registry — https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/overview

# %% [markdown]
# ### 3.1 ライブラリの読み込み
# **やること**: この Step で使うライブラリを読み込みます（セッションは共通の準備で取得済みです）。
#
# **使っている機能・ライブラリ**
# | 機能 / ライブラリ | 役割 | ドキュメント |
# |---|---|---|
# | XGBoost `XGBRegressor` | 勾配ブースティング木による回帰（全 2,000 系列で 1 つのモデルを学習） | https://xgboost.readthedocs.io/en/stable/python/python_api.html |
# | `ExperimentTracking` と `SnowflakeXgboostCallback` | 学習のパラメータとメトリクスを Snowflake の Experiments に記録 | https://docs.snowflake.com/en/developer-guide/snowflake-ml/experiments |
# | `snowflake.ml.dataset` | Step 2 で作った不変なデータセットの読み込み | https://docs.snowflake.com/en/developer-guide/snowflake-ml/dataset |
# | pandas / NumPy | 表の操作と指標の計算 | https://pandas.pydata.org/docs/ ／ https://numpy.org/doc/stable/ |

# %%
from xgboost import XGBRegressor
from snowflake.ml import dataset as sf_dataset
from snowflake.ml.experiment import ExperimentTracking
from snowflake.ml.experiment.callback.xgboost import SnowflakeXgboostCallback
from snowflake.ml.model import task
from snowflake.ml.registry import Registry

# %% [markdown]
# ### 3.2 Dataset の読み込み
# **やること**: Step 2 の Dataset V1 を読み込み、予測起点（`ORIGIN_DATE`）の順に並べます。特徴量 `X` は 15 列、正解 `y` は翌 7 日間の需要合計です。
#
# **ポイント**
# - 時系列では**時間の順序が命**です。`ORIGIN_DATE` でソートし、後で時間による分割をします。
# - `common.read_dataset_pandas()` は、セッション経由（`to_snowpark_dataframe().to_pandas()`）で Dataset を読みます。Container Runtime で Query warehouse の設定に依存しないためです。
#
# **使っている機能**: `load_dataset` — https://docs.snowflake.com/en/developer-guide/snowflake-ml/dataset

# %% Dataset の読み込み
ds = sf_dataset.load_dataset(session, DATASET_NAME, "V1")
pdf = read_dataset_pandas(ds)   # Ray を使わずセッション経由で読む（common.read_dataset_pandas）
pdf[TS_COL] = pd.to_datetime(pdf[TS_COL]).dt.tz_localize(None)
pdf = pdf.sort_values(TS_COL)
X = pdf[FEATURE_COLS].astype("float64")
y = pdf[LABEL_COL].astype("float64")
dates = pdf[TS_COL]


# %% [markdown]
# ### 3.3 評価指標
# **やること**: 需要予測の指標を 1 つの関数にまとめます。
#
# | 指標 | 意味 | 使いどころ |
# |---|---|---|
# | WAPE | 全体の誤差の絶対値の合計 ÷ 実績の合計 | 販売数の多い系列を重く見る。在庫・発注の観点 |
# | MAPE | 系列ごとの誤差率の平均 | 系列を公平に見る。Model Monitor の指標と同じ |
# | bias | （予測 − 実績）の合計 ÷ 実績の合計 | プラスは過大予測、マイナスは過小予測の傾向 |
# | RMSE | 二乗平均平方根誤差 | 大きな外れを重く見る |
#
# 需要が 0 の系列があると MAPE は計算できないため、このデモのデータは最小値を 7 個以上にしています。

# %%
def forecast_metrics(actual, pred) -> dict:
    """需要予測の指標。MAPE は系列ごとの誤差率の平均、WAPE は全体の誤差の割合、bias は過大(+)・過小(−)予測の傾向。"""
    a, p = np.asarray(actual, dtype=float), np.asarray(pred, dtype=float)
    return {
        "wape": round(float(np.abs(a - p).sum() / a.sum()), 4),
        "mape": round(float(np.mean(np.abs(a - p) / a)), 4),
        "bias": round(float((p - a).sum() / a.sum()), 4),
        "rmse": round(float(np.sqrt(np.mean((a - p) ** 2))), 4),
    }


# %% [markdown]
# ### 3.4 時間による分割とローリングオリジン・バックテスト
# **やること**: 学習期間（〜2026-04）とホールドアウト（2026-05〜06）に**時間で**分割します。
# さらに、候補の比較には**ローリングオリジン・バックテスト**（拡張窓）を使います。「過去すべてで学習し、直後の 2 か月を評価する」を、起点をずらして 3 回繰り返します。
#
# **ポイント**
# - ランダム分割だと、未来の情報で過去を予測してしまい（リーク）、成績が実力より良く見えます。
# - 1 回の分割だけだと、たまたまその期間に強い構成を選んでしまうことがあります。複数の期間で平均します。
# - ホールドアウトは、構成を選んだ後の**最終確認用**です（選択には使いません）。
# - `backtest()` は fold ごとの指標も `FOLD_LOG` に残します（後の図で使います）。

# %% 時間による分割
# ホールドアウト = 2026-05〜06（学習に使わない最新の期間。V1 のベースラインにもなる）
train_mask = dates < BASELINE_TRAIN_END
hold_mask = ~train_mask
print(f"train={train_mask.sum():,} rows ({dates[train_mask].min():%Y-%m-%d}〜{dates[train_mask].max():%Y-%m-%d}), "
      f"holdout={hold_mask.sum():,} rows ({dates[hold_mask].min():%Y-%m-%d}〜{dates[hold_mask].max():%Y-%m-%d})")

# ローリングオリジン・バックテスト: 拡張窓（過去すべてで学習し、直後の 2 か月を評価）を 3 回
FOLDS = [("2025-11-01", "2026-01-01"), ("2026-01-01", "2026-03-01"), ("2026-03-01", "2026-05-01")]
FOLD_LOG = {}   # 構成名 → fold ごとの指標（図 3-2 用）


def backtest(params: dict, label: str | None = None) -> dict:
    res = []
    for start, end in FOLDS:
        tr = (dates < start)
        va = (dates >= start) & (dates < end)
        m = XGBRegressor(**params, subsample=0.8, random_state=42).fit(X[tr], y[tr], verbose=False)
        res.append(forecast_metrics(y[va], m.predict(X[va])))
    if label:
        FOLD_LOG[label] = res
    return {f"cv_{k}": round(float(np.mean([r[k] for r in res])), 4) for k in res[0]}


# %% [markdown]
# #### 図 3-1: 時間分割の図解
# **見ること**: 横軸は予測起点の日付です。バックテストの 3 つの fold は、**学習（青）は毎回少しずつ伸び、評価（オレンジ）はその直後の 2 か月**です。
# 最後の行がホールドアウト（緑）で、最終確認にだけ使います。どの行でも、評価期間が学習期間より未来にあることを確認してください。
#
# **使っているもの**: Plotly Express `px.timeline`（ガントチャート） — https://plotly.com/python/gantt/

# %%
t_min, t_max = dates.min(), dates.max() + pd.Timedelta(days=7)
rows = []
for i, (s, e) in enumerate(FOLDS, 1):
    rows += [(f"バックテスト fold {i}", t_min, pd.Timestamp(s), "学習"), (f"バックテスト fold {i}", pd.Timestamp(s), pd.Timestamp(e), "評価")]
rows += [("最終モデル（V1）", t_min, pd.Timestamp(BASELINE_TRAIN_END), "学習"),
         ("最終モデル（V1）", pd.Timestamp(BASELINE_TRAIN_END), t_max, "ホールドアウト（最終確認）")]
split_df = pd.DataFrame(rows, columns=["区分", "開始", "終了", "用途"])
fig = px.timeline(split_df, x_start="開始", x_end="終了", y="区分", color="用途",
                  color_discrete_map={"学習": "#1f77b4", "評価": "#ff7f0e", "ホールドアウト（最終確認）": "#2ca02c"})
fig.update_yaxes(autorange="reversed", title=None)
fig.update_layout(title="ローリングオリジン・バックテストとホールドアウト", height=330, template="plotly_white", xaxis_title="予測起点の日付")
show(fig)

# %% [markdown]
# ### 3.5 Experiments: ナイーブ予測と候補 2 構成を run として記録
# **やること**: 次の 3 つを Experiments の **run** として記録し、後から Snowsight で並べて比較できるようにします。
# 1. **ナイーブ予測**: 「来週の需要 = 先週の需要（`UNITS_7D`）」。モデルはこれより良くなければ価値がありません。
# 2. `xgb_shallow`（`max_depth=4`）と 3. `xgb_deep`（`max_depth=7`）: それぞれバックテストとホールドアウトの指標を記録します。
#
# **ポイント**
# - `SnowflakeXgboostCallback` は、XGBoost の反復ごとの評価指標（RMSE）とパラメータを自動で記録します。
# - run 名には時刻の接尾辞を付けます。同じ名前の run は作れないため、再実行しても衝突しません。
# - 構成の選択は**バックテストの MAPE**で行い、ホールドアウトは最終確認にだけ使います。
#
# **使っている機能**: `ExperimentTracking`（`set_experiment`、`start_run`、`log_params`、`log_metrics`） — https://docs.snowflake.com/en/developer-guide/snowflake-ml/experiments ／ XGBoost 学習 API — https://xgboost.readthedocs.io/en/stable/python/python_api.html

# %% Experiments: 候補 2 構成 + ナイーブ予測を run として記録
exp = ExperimentTracking(session=session)
exp.set_experiment(EXPERIMENT_NAME)

candidates = {
    "xgb_shallow": {"max_depth": 4, "n_estimators": 300, "learning_rate": 0.08},
    "xgb_deep":    {"max_depth": 7, "n_estimators": 400, "learning_rate": 0.05},
}
results = {}
suffix = datetime.now().strftime("%m%d_%H%M")   # run 名は実験内で一意にする（再実行しても衝突しない）

# ナイーブ予測: 来週の需要 = 先週の需要（UNITS_7D）。モデルはこれより良くなければ価値がない
with exp.start_run(f"naive_last_week_{suffix}"):
    naive = forecast_metrics(y[hold_mask], X.loc[hold_mask, "UNITS_7D"])
    exp.log_params({"method": "naive: next week = last week"})
    exp.log_metrics({f"holdout_{k}": v for k, v in naive.items()})
print("naive_last_week", naive)

for name, params in candidates.items():
    run_name = f"{name}_{suffix}"
    callback = SnowflakeXgboostCallback(exp, log_model=False)   # 反復ごとの評価指標とパラメータを自動記録
    with exp.start_run(run_name):
        cv = backtest(params, label=name)
        model = XGBRegressor(**params, subsample=0.8, eval_metric="rmse", random_state=42, callbacks=[callback])
        model.fit(X[train_mask], y[train_mask], eval_set=[(X[hold_mask], y[hold_mask])], verbose=False)
        hold = {f"holdout_{k}": v for k, v in forecast_metrics(y[hold_mask], model.predict(X[hold_mask])).items()}
        exp.log_metrics({**cv, **hold})
    results[name] = (params, cv, hold)
    print(run_name, cv, hold)

# 選択はバックテストの MAPE で行う（ホールドアウトは最終確認用）
best_name = min(results, key=lambda k: results[k][1]["cv_mape"])
best_params, best_cv, best_hold = results[best_name]
print("best:", best_name, "| holdout MAPE", best_hold["holdout_mape"], "vs naive", naive["mape"])

# %% [markdown]
# ### 3 つの run の比較表
# 記録した指標を表にまとめます。Snowsight の Experiments 画面でも、同じ run を並べて比較できます（AI & ML » Experiments）。
# `cv_*` はバックテスト 3 fold の平均、`holdout_*` はホールドアウトの値です。ナイーブ予測にはバックテストの列がありません（モデルを学習しないため）。

# %%
summary = pd.DataFrame(
    [{"構成": "naive（先週と同じ）", **{f"holdout_{k}": v for k, v in naive.items()}}] +
    [{"構成": n, **cv, **hold, "選択": "★" if n == best_name else ""} for n, (_, cv, hold) in results.items()]
).set_index("構成")
table(summary)

# %% [markdown]
# #### 図 3-2: 候補の比較 — fold ごとのバックテストとホールドアウト
# **見ること**
# - (左) バックテストの fold ごとの MAPE。**3 つの fold すべてで、2 つのモデルがナイーブ予測より誤差が小さい**ことを確認します（1 つの期間だけでなく、安定して良いか）。
# - (右) ホールドアウトの MAPE と WAPE。ナイーブ予測との差が、このモデルの価値です。
#
# **使っているもの**: Plotly `go.Bar`、`make_subplots` — https://plotly.com/python/subplots/

# %%
naive_folds = []
for s, e in FOLDS:
    va = (dates >= s) & (dates < e)
    naive_folds.append(forecast_metrics(y[va], X.loc[va, "UNITS_7D"]))
labels = [f"{s[:7]}〜{e[:7]}" for s, e in FOLDS]
fig = make_subplots(rows=1, cols=2, column_widths=[0.55, 0.45], subplot_titles=("バックテストの fold ごとの MAPE", "ホールドアウト（2026-05〜06）"))
fig.add_trace(go.Bar(x=labels, y=[m["mape"] for m in naive_folds], name="naive（先週と同じ）", marker_color="#bdbdbd"), row=1, col=1)
for n, color in zip(candidates, ["#6baed6", "#08519c"]):
    fig.add_trace(go.Bar(x=labels, y=[m["mape"] for m in FOLD_LOG[n]], name=n, marker_color=color), row=1, col=1)
hold_tbl = {"naive": naive, **{n: {k.replace("holdout_", ""): v for k, v in h.items()} for n, (_, _, h) in results.items()}}
for metric, color in [("mape", "#1f77b4"), ("wape", "#ff7f0e")]:
    fig.add_trace(go.Bar(x=list(hold_tbl), y=[hold_tbl[k][metric] for k in hold_tbl], name=metric.upper(), marker_color=color), row=1, col=2)
fig.update_yaxes(title_text="MAPE（小さいほど良い）", tickformat=".0%", row=1, col=1)
fig.update_yaxes(tickformat=".0%", row=1, col=2)
fig.update_layout(height=420, template="plotly_white", barmode="group", margin=dict(t=60))
show(fig)

# %% [markdown]
# ### 3.6 最良構成を Model Registry に登録（Step 4）
# **やること**: バックテストの MAPE が最良だった構成で、学習期間（〜2026-04）全体を使って**最終モデルを学習**し、`DEMAND_MODEL` の `V1` として登録します。
#
# **ポイント**
# - `exp.log_model(...)` は `Registry.log_model` をラップしたもので、**run とモデルバージョンが紐づきます**（Snowsight で run からモデルへ辿れます）。
# - `task=TABULAR_REGRESSION`: 回帰として登録します。Model Monitor の回帰指標（MAPE など）を使うための前提です。
# - `options={"enable_explainability": True}`: Shapley 値を返す `explain` メソッドを自動で作ります（Step 6）。
# - `target_platforms`: ウェアハウス（バッチ推論）と SPCS（Model Serving）の両方で使えるようにします。
# - `sample_input_data`: Dataset 由来の Snowpark DataFrame（1,000 行）。**これを渡すと ML Lineage が記録され**（Dataset → Model）、入出力のシグネチャも推論されます。
# - モデルバージョンは**不変**です。V1 が登録済みなら登録をスキップします（再実行しても、登録済みの V1 を使います）。
#
# **使っている機能**: Model Registry（`Registry`、`log_model`） — https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/overview ／ ML Lineage — https://docs.snowflake.com/en/developer-guide/snowflake-ml/ml-lineage

# %% Step 4: 最良構成を学習期間（〜2026-04）で学習し、Model Registry に登録
reg = Registry(session=session)
already = MODEL_NAME in [m.name for m in reg.models()] and "V1" in [v.version_name for v in reg.get_model(MODEL_NAME).versions()]

final_model = XGBRegressor(**best_params, subsample=0.8, eval_metric="rmse", random_state=42)
final_model.fit(X[train_mask], y[train_mask], verbose=False)

# Lineage と Explainability のため、Dataset 由来の Snowpark DataFrame（1,000 行）を sample_input_data に渡す
sample_sdf = ds.read.to_snowpark_dataframe().select(FEATURE_COLS).limit(1000)

if already:  # モデルバージョンは不変。V1 が登録済みなら登録はスキップ（再実行しても、登録済みの V1 を使う）
    print(f"{MODEL_NAME}/V1 は登録済みのため登録をスキップします")
    mv = reg.get_model(MODEL_NAME).version("V1")
else:
    with exp.start_run("v1_champion"):
        exp.log_params({**best_params, "selected_from": best_name, "dataset": f"{DATASET_NAME}/V1"})
        exp.log_metrics({**best_cv, **best_hold})
        mv = exp.log_model(                      # Registry.log_model をラップ（run とモデルバージョンが紐づく）
            final_model,
            model_name=MODEL_NAME,
            version_name="V1",
            sample_input_data=sample_sdf,
            task=task.Task.TABULAR_REGRESSION,
            target_platforms=["WAREHOUSE", "SNOWPARK_CONTAINER_SERVICES"],
            conda_dependencies=["xgboost==3.2.0"],
            options={"enable_explainability": True},
            metrics={**best_cv, **best_hold, "naive_holdout_mape": naive["mape"], "train_period": "2024-04..2026-04"},
            comment=f"需要予測 XGBoost 回帰（{best_name}）。Dataset {DATASET_NAME}/V1 の 2026-04 までで学習",
        )

# %% [markdown]
# ### 登録結果の確認
# **やること**: Registry のバージョン一覧と、V1 が持つ**推論メソッド**を表示します。
# 回帰で `enable_explainability=True` にしたので、`predict`（予測）と `explain`（Shapley 値）の 2 つが並びます。`explain` はテーブル関数です。
# `V1` を**既定バージョン**にするのは初回登録時だけです（既定バージョンは SQL の `MODEL(<名前>)!PREDICT(...)` で使われます）。
#
# **使っている機能**: `Model.default`、`show_versions`、`show_functions` — https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/overview

# %% 登録結果の確認（V1 を既定バージョンにするのは初回登録時のみ）
model = reg.get_model(MODEL_NAME)
if not (model.show_versions()["is_default_version"].astype(str).str.lower() == "true").any():   # 既定バージョンが無ければ V1 にする（初回登録、または登録の途中で止まった後の再実行）
    model.default = "V1"
table(model.show_versions()[["name", "is_default_version", "functions"]])
for f in mv.show_functions():
    print(f["name"], f["target_method"])

# %% [markdown]
# #### 図 3-3: ホールドアウトの予測と実績
# **見ること**
# - (左) ホールドアウトの週ごとの**全系列合計**。実績・モデルの予測・ナイーブ予測を並べます。モデルの予測は実績によく沿います。ナイーブ予測（先週と同じ）は 1 週遅れで追いかけるため、最初の週（ゴールデンウィークで需要が高い週）の直後に大きく外れています。
# - (右) 系列 × 週ごとの散布図（3,000 点を抽出）。点が対角線（予測 = 実績）に沿っているほど良い予測です。
#
# **使っているもの**: Plotly `go.Scatter` / `go.Scattergl` — https://plotly.com/python/line-and-scatter/

# %%
hold_df = pd.DataFrame({"起点": dates[hold_mask].values, "実績": y[hold_mask].values,
                        "モデル": final_model.predict(X[hold_mask]), "ナイーブ": X.loc[hold_mask, "UNITS_7D"].values})
wk = hold_df.groupby("起点")[["実績", "モデル", "ナイーブ"]].sum().reset_index()
smp = hold_df.sample(3000, random_state=0)
fig = make_subplots(rows=1, cols=2, column_widths=[0.55, 0.45], subplot_titles=("週ごとの全系列合計", "系列 × 週の散布図（3,000 点）"))
for col, color, dash in [("実績", "#000000", "solid"), ("モデル", "#1f77b4", "solid"), ("ナイーブ", "#bdbdbd", "dash")]:
    fig.add_trace(go.Scatter(x=wk["起点"], y=wk[col], name=col, mode="lines+markers", line=dict(color=color, dash=dash)), row=1, col=1)
fig.add_trace(go.Scattergl(x=smp["実績"], y=smp["モデル"], mode="markers", name="モデル（点）", marker=dict(size=4, opacity=0.35, color="#1f77b4"),
                           showlegend=False), row=1, col=2)
mx = float(max(smp["実績"].max(), smp["モデル"].max()))
fig.add_trace(go.Scatter(x=[0, mx], y=[0, mx], mode="lines", line=dict(color="red", dash="dot"), name="予測 = 実績", showlegend=False), row=1, col=2)
fig.update_xaxes(title_text="実績（個 / 7 日）", row=1, col=2)
fig.update_yaxes(title_text="予測（個 / 7 日）", row=1, col=2)
fig.update_yaxes(title_text="個 / 週（全系列合計）", row=1, col=1)
fig.update_layout(height=430, template="plotly_white", margin=dict(t=60))
show(fig)

# %% [markdown]
# #### 図 3-4: 特徴量の重要度（XGBoost の gain）
# **見ること**: 最終モデルで、どの特徴量が予測の精度向上に最も寄与したか（gain の平均）を棒グラフにします。
# この環境の実行では、直近 28 日の販売数（`UNITS_28D`）が最も大きく、次いで販促の計画（`PLANNED_PROMO`）が大きく寄与しています。実績だけでなく、**予測時点で既知の計画値**が効いていることが分かります（値は再学習で多少変わります）。
# **ある 1 件の予測**について「どの特徴量が何個押し上げたか」を見るには Shapley 値を使います（Step 6）。
#
# **使っているもの**: XGBoost `Booster.get_score(importance_type="gain")` — https://xgboost.readthedocs.io/en/stable/python/python_api.html ／ Plotly `go.Bar` — https://plotly.com/python/bar-charts/

# %%
gain = final_model.get_booster().get_score(importance_type="gain")
imp = pd.Series({FEATURE_COLS[int(k[1:])] if k.startswith("f") and k[1:].isdigit() else k: v for k, v in gain.items()}).sort_values()
fig = go.Figure(go.Bar(x=imp.values, y=imp.index, orientation="h", marker_color="#1f77b4"))
fig.update_layout(title="特徴量の重要度（平均 gain）", height=480, template="plotly_white", xaxis_title="gain", margin=dict(l=140))
show(fig)

# ==== STEP 05: バッチ推論と予測ログ ====

# %% [markdown]
# ## Step 5-1: 推論 — 毎週のバッチ予測（Python / SQL）と、予測ログ・ベースライン
# 需要予測の本流は、毎週まとめて予測する**バッチ推論**です。
# - Registry の既定バージョン（V1）で、運用期間（2026-07〜10）の毎週月曜 × 2,000 系列を、**Feature Store の特徴量**で一括予測します（`mv.run()`、ウェアハウス上で実行）
# - 予測を**予測ログ**に残し、実績が確定した週だけを結合した**モニター用テーブル**と**ベースライン**を作ります（Step 7 の材料）
# - 同じ推論を **SQL**（`MODEL(...)!PREDICT`）からも呼びます
# - 続く Step 5-2・5-3 では、価格・販促を変えた what-if を、常駐する**推論サービス**（リアルタイム推論）で試します
#
# | 実行の扱い | Snowsight で確認する画面 |
# |---|---|
# | 予測と図を実行します。予測ログは初回だけ書き込み、既にあれば再利用します（上書きしません） | Models » DEMAND_MODEL » Versions（既定バージョンが V1） |
#
# **参考**: 推論の選び方 — https://docs.snowflake.com/en/developer-guide/snowflake-ml/inference/inference-overview

# %% [markdown]
# ### 5-1.1 準備: モデルと Feature View の取得
# **やること**: Registry から `DEMAND_MODEL` の既定バージョン（V1）を取り出し、Step 2 で登録した 3 つの Feature View を取得します。
#
# **ポイント**
# - `Registry.get_model(...).default` は**既定バージョン**です。後で再学習して既定バージョンが切り替わっても、推論コードは変えずに新しいモデルを使えます。
# - Feature View は学習時と**同じもの**を使います。学習と推論で特徴量の定義が違う **Training-Serving Skew** を避けられます。
#
# **使っている機能**: Model Registry — https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/overview ／ Feature Store — https://docs.snowflake.com/en/developer-guide/snowflake-ml/feature-store/overview

# %%
from snowflake.ml.feature_store import FeatureStore
from snowflake.ml.registry import Registry

fs = FeatureStore(session=session, database=DATABASE, name=SCHEMA, default_warehouse=WAREHOUSE)
reg = Registry(session=session)
mv = reg.get_model(MODEL_NAME).default   # 既定バージョン（V1）
print("model version:", mv.version_name)

profile_fv = fs.get_feature_view("SKU_STORE_PROFILE_FV", "V1")
sales_fv = fs.get_feature_view("SALES_TILES_FV", "V1")
plan_fv = fs.get_feature_view("PRICE_PROMO_PLAN_FV", "V1")
FEATURES = [profile_fv.slice(["CATEGORY_CODE", "REGION_CODE", "STORE_SIZE", "CATEGORY", "REGION"]), sales_fv, plan_fv]

# %% [markdown]
# ### 5-1.2 `forecast()`: 特徴量を取得して一括予測する関数
# **やること**: 予測起点（月曜）の範囲を受け取り、その範囲の**全系列**の特徴量を Feature Store から取得して、モデルで予測する関数を定義します。
#
# **ポイント**
# - スパイン（予測する系列と起点）は、翌週の計画 `PRICE_PROMO_PLAN` から作ります。**正解は持ちません**（まだ分からないため）。
# - `retrieve_feature_values(..., spine_timestamp_col=..., join_method="cte")` は、学習データの生成と同じ **point-in-time 結合**で、各起点以前の特徴量を返します。
# - `mv.run(df, function_name="predict")` は、**ウェアハウス上で**モデルを実行します。データを Snowflake の外に出しません。
# - 出力の `output_feature_0` が予測値です。需要は 1 個以上なので `GREATEST(…, 1.0)` で下限を切り、`PRED_UNITS` とします。
#
# **使っている機能**: `FeatureStore.retrieve_feature_values` — https://docs.snowflake.com/en/developer-guide/snowflake-ml/feature-store/overview ／ `ModelVersion.run` — https://docs.snowflake.com/en/developer-guide/snowflake-ml/inference/native-batch-inference-sql


# %%
def forecast(origin_from: str, origin_to: str):
    """予測起点（月曜）が [origin_from, origin_to] の全系列の特徴量を取得し、需要を予測する。スパインに正解は持たない。"""
    spine = (session.table("PRICE_PROMO_PLAN")
             .filter(f"WEEK_START >= '{origin_from}' AND WEEK_START <= '{origin_to}'")
             .select("SKU_ID", "STORE_ID", F.col("WEEK_START").alias("ORIGIN_DATE")))
    feats = fs.retrieve_feature_values(spine_df=spine, features=FEATURES, spine_timestamp_col="ORIGIN_DATE", join_method="cte")
    pred = mv.run(feats, function_name="predict")
    return pred.select(
        "SKU_ID", "STORE_ID",
        F.col("ORIGIN_DATE").cast("TIMESTAMP_NTZ").alias("TARGET_WEEK"),     # 予測対象の週の開始（= 起点）
        "CATEGORY", "REGION", *FEATURE_COLS,
        F.greatest(F.col('"output_feature_0"').cast("FLOAT"), F.lit(1.0)).alias("PRED_UNITS"),
        F.lit(mv.version_name).alias("MODEL_VERSION"),
    )


# %% [markdown]
# ### 5-1.3 運用期間（2026-07〜10）の毎週月曜を一括予測
# **やること**: V1 の運用期間である 2026-07-06〜10-26 の 17 週 × 2,000 系列 = 34,000 件を、Feature Store の特徴量で一括予測します。表示は先頭 5 行です。
#
# **ポイント**: ここでの 17 週は、**過去の起点を再現して**予測しています（デモ用）。運用では、毎週月曜にその週の予測を実行し、結果をそのまま追記します。
# 各起点の特徴量は point-in-time で正しい（その時点で得られたものだけ）ので、「当時出したはずの予測」を再現できます。

# %% 推論対象（V1 の運用期間 2026-07〜10 の毎週月曜）を Feature Store の特徴量で一括予測
log_df = forecast("2026-07-06", "2026-10-26")
log_df.select("SKU_ID", "STORE_ID", "TARGET_WEEK", "UNITS_7D", "PLANNED_PROMO", "PRED_UNITS").show(5)

# %% [markdown]
# ### 5-1.4 予測ログとモニター用テーブルの作成
# **やること**: 予測を**予測ログ** `DEMAND_FORECAST_LOG` に保存します。さらに、実績が確定した週だけを結合した**モニター用テーブル** `DEMAND_MONITOR_SRC_V1` と、ドリフトの基準になる `DEMAND_BASELINE`（ホールドアウト期間 2026-05〜06 の予測と実績）を作ります。
#
# **ポイント**
# - **ラベルの遅延**: 実績は対象週が終わってから確定します。確定した週だけをテーブルに入れるので、直近の週は現れません。
# - Model Monitor のソースは**テーブル**にしています（公式はビューも可としていますが、理由は Step 7.1）。運用では、確定した週の実績をこのテーブルへ毎週追記（MERGE）します。
# - `WRITE_LOGS` で、初回（または実行設定の `REBUILD_LOGS = True`）だけ書き込みます。このセルを再実行しても、ログは上書きされません。
#
# **使っている機能**: Snowpark `DataFrame.write.save_as_table` — https://docs.snowflake.com/en/developer-guide/snowpark/python/working-with-dataframes ／ ML Observability（モニターのソースとベースライン） — https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/model-observability

# %% 予測ログとして保存（Model Monitor の材料）。初回（or REBUILD_LOGS）だけ書き込み、再実行では上書きしない
LOG_TABLES = ("DEMAND_FORECAST_LOG", "DEMAND_BASELINE_FORECAST", "DEMAND_MONITOR_SRC_V1", "DEMAND_BASELINE")
WRITE_LOGS = REBUILD_LOGS or not all(table_exists(session, name) for name in LOG_TABLES)   # 4 つそろっていなければ（途中で止まった後の再実行も）書き込む
if WRITE_LOGS:
    session.sql(f"DROP MODEL MONITOR IF EXISTS {MONITOR_NAME}").collect()   # ソースを作り直すので、V1 のモニターも作り直す（Step 7.1）
    log_df.write.save_as_table("DEMAND_FORECAST_LOG", mode="overwrite")
    # ベースライン（ドリフト計算の基準）= ホールドアウト期間（2026-05〜06。学習に使っていない期間）に対する V1 の予測
    forecast("2026-05-04", "2026-06-29").write.save_as_table("DEMAND_BASELINE_FORECAST", mode="overwrite")

    # 実績が確定した週だけを結合したモニター用テーブル。対象週の終了後に実績が確定する（予測 → 実績の遅延）。
    # 実績は DEMAND_LABELS（日次実績の 7 日合計）。デモでは 2026-11-01 までの実績が確定している。
    # 運用では、確定した週の実績をこのテーブルへ毎週追記（MERGE）する。デモ環境ではソースにビューを使えなかったのでテーブルにする
    for name, src in [("DEMAND_MONITOR_SRC_V1", "DEMAND_FORECAST_LOG"), ("DEMAND_BASELINE", "DEMAND_BASELINE_FORECAST")]:
        session.sql(f"""
            CREATE OR REPLACE TABLE {name} AS
            SELECT f.*, a.TARGET_UNITS::NUMBER(10, 0) AS ACTUAL_UNITS
            FROM {src} f JOIN DEMAND_LABELS a
              ON f.SKU_ID = a.SKU_ID AND f.STORE_ID = a.STORE_ID AND f.TARGET_WEEK = a.ORIGIN_DATE
        """).collect()

monthly = session.sql("""
    SELECT TO_VARCHAR(TARGET_WEEK, 'YYYY-MM') AS MONTH, COUNT(*) AS N,
           ROUND(AVG(PRED_UNITS), 2) AS AVG_PRED, ROUND(AVG(ACTUAL_UNITS), 2) AS AVG_ACTUAL,
           ROUND(AVG(ABS(PRED_UNITS - ACTUAL_UNITS) / ACTUAL_UNITS), 4) AS MAPE
    FROM DEMAND_MONITOR_SRC_V1 GROUP BY 1 ORDER BY 1
""").to_pandas()
table(monthly)

# %% [markdown]
# #### 図 5-1: 予測と実績の推移 — 8 月から過小予測になる
# **見ること**
# - (上) 週ごとの全系列合計の**予測と実績**。7 月までは重なっていますが、**2026-08-03（点線）の週から実績が予測を上回り**、予測が実績に追いつきません。
# - (下) 週ごとの**バイアス**（予測 − 実績）÷ 実績。7 月は 0 付近、この環境の実行では、ドリフトの週は約 −26%、その後も約 −4〜−21% の**過小予測**が続きます（時間とともに縮むのは、直近の実績が特徴量に入って追いかけるためです）。
#
# V1 は 2026-04 までのデータで学習したので、8 月に始まった販促強化・価格改定を知りません。これが **ドリフト**です。Step 7 の Model Monitor が、同じ現象を MAPE やバイアス、PSI として検知します。
#
# **使っているもの**: Snowflake で集計 → pandas → Plotly `make_subplots` — https://plotly.com/python/subplots/

# %%
wk = session.sql("""
    SELECT TARGET_WEEK::DATE AS WEEK, SUM(PRED_UNITS) AS PRED, SUM(ACTUAL_UNITS) AS ACTUAL
    FROM DEMAND_MONITOR_SRC_V1 GROUP BY 1 ORDER BY 1
""").to_pandas()
wk["BIAS"] = (wk["PRED"] - wk["ACTUAL"]) / wk["ACTUAL"]
fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.1, row_heights=[0.62, 0.38],
                    subplot_titles=("週ごとの全系列合計（個 / 週）", "バイアス = （予測 − 実績）÷ 実績"))
fig.add_trace(go.Scatter(x=wk["WEEK"], y=wk["ACTUAL"], name="実績", mode="lines+markers", line=dict(color="#000000")), row=1, col=1)
fig.add_trace(go.Scatter(x=wk["WEEK"], y=wk["PRED"], name="V1 の予測", mode="lines+markers", line=dict(color="#1f77b4")), row=1, col=1)
fig.add_trace(go.Bar(x=wk["WEEK"], y=wk["BIAS"], name="バイアス", marker_color=np.where(wk["BIAS"] < -0.03, "#d62728", "#7f7f7f"),
                     showlegend=False), row=2, col=1)
for yref in ("y domain", "y2 domain"):
    fig.add_shape(type="line", x0="2026-08-03", x1="2026-08-03", y0=0, y1=1, xref="x", yref=yref, line=dict(color="red", dash="dot"))
fig.add_annotation(x="2026-08-03", y=1, yref="y domain", text="2026-08-03 販促強化・価格改定", showarrow=False,
                   xanchor="right", yanchor="bottom", font=dict(color="red"))
fig.update_yaxes(tickformat=".0%", row=2, col=1)
fig.update_layout(height=520, template="plotly_white", margin=dict(t=60))
show(fig)

# %% [markdown]
# #### 図 5-2: カテゴリ × 月の MAPE — 影響は販促強化の対象に集中する
# **見ること**: 月とカテゴリごとの MAPE（系列ごとの誤差率の平均）をヒートマップにします。
# 8 月以降、**BEVERAGE と SNACK だけ**が大きく悪化し（赤が濃い）、他のカテゴリはほとんど変わりません。
# 全体の MAPE だけを見ていると、原因のカテゴリが分かりません。だから Model Monitor では**セグメント**（`CATEGORY`、`REGION`）別に見ます（Step 7）。
#
# **使っているもの**: Plotly `px.imshow`（ヒートマップ） — https://plotly.com/python/heatmaps/

# %%
cat_month = session.sql("""
    SELECT TO_VARCHAR(TARGET_WEEK, 'YYYY-MM') AS MONTH, CATEGORY,
           AVG(ABS(PRED_UNITS - ACTUAL_UNITS) / ACTUAL_UNITS) AS MAPE
    FROM DEMAND_MONITOR_SRC_V1 GROUP BY 1, 2 ORDER BY 1, 2
""").to_pandas().pivot(index="CATEGORY", columns="MONTH", values="MAPE")
fig = px.imshow(cat_month, text_auto=".1%", color_continuous_scale="Reds", aspect="auto", zmin=0, zmax=0.3,
                labels=dict(x="予測対象の月", y="カテゴリ", color="MAPE"))
fig.update_xaxes(type="category")
fig.update_layout(height=340, template="plotly_white", margin=dict(t=30))
show(fig)

# %% [markdown]
# ### 5-1.5 同じ推論を SQL から
# **やること**: Registry の既定バージョンを、SQL の関数のように呼びます: `MODEL(<モデル名>)!PREDICT(<特徴量>)`。
#
# **ポイント**
# - Python の `mv.run()` と**同じモデル・同じ結果**です。ダッシュボードや dbt、Dynamic Table など、SQL で組んだパイプラインにそのまま組み込めます。
# - 返り値は OBJECT（`output_feature_0`）なので、`:output_feature_0::FLOAT` で値を取り出します。
# - ここでは、2026-10-26 の週で予測が大きい上位 5 系列を表示します。
#
# **使っている機能**: `MODEL(...)!PREDICT`（SQL 推論） — https://docs.snowflake.com/en/developer-guide/snowflake-ml/inference/native-batch-inference-sql

# %% 同じ推論を SQL から（既定バージョンを SQL 関数のように呼べる）
table(session.sql(f"""
    SELECT SKU_ID, STORE_ID, TARGET_WEEK,
           MODEL({MODEL_NAME})!PREDICT({", ".join(FEATURE_COLS)}):output_feature_0::FLOAT AS FORECAST_UNITS
    FROM DEMAND_FORECAST_LOG
    WHERE TARGET_WEEK = '2026-10-26'
    ORDER BY FORECAST_UNITS DESC
    LIMIT 5
""").to_pandas())

# ==== STEP 05b: 推論サービスの作成 ====

# %% [markdown]
# ## Step 5-2: Model Serving — 常駐するリアルタイム推論サービス
# 需要予測の本流は毎週まとめて予測する**バッチ推論**（Step 5）です。リアルタイム推論は、営業・MD が画面から「価格を下げたら、販促を付けたら、需要はどうなるか」を**都度**試す what-if のような用途に向きます（Step 5-3）。
#
# ```
# Model Registry の V1 ──create_service──▶ コンテナイメージをビルド（イメージリポジトリへ保存）
#                                         └▶ Snowpark Container Services のコンピュートプール上でサービスを起動
#                                              ├ Python / SQL: サービス関数 <service>!PREDICT(...)
#                                              └ REST: HTTPS エンドポイント（/predict）
# ```
#
# | 実行の扱い | Snowsight で確認する画面 |
# |---|---|
# | サービスが無ければ作成します。作成済みなら、状態とエンドポイントを確認するだけです | Models » DEMAND_MODEL » V1 » Inference Services |
#
# **使っている機能・ドキュメント**
# | 機能 | 役割 | ドキュメント |
# |---|---|---|
# | Model Serving（`ModelVersion.create_service`） | 登録済みモデルを推論サービスとして SPCS にデプロイ | https://docs.snowflake.com/en/developer-guide/snowflake-ml/inference/real-time-inference-rest-api |
# | Snowpark Container Services | コンテナを動かす基盤（コンピュートプール、イメージリポジトリ） | https://docs.snowflake.com/en/developer-guide/snowpark-container-services/overview |
# | コンピュートプール | サービスを動かすノードの集まり。使わないときはサスペンドする | https://docs.snowflake.com/en/sql-reference/sql/create-compute-pool |

# %% [markdown]
# ### 5-2.1 サービスの作成（作成済みならスキップ）
# ⚠ **副作用**: サービスが無いときは、コンテナイメージのビルドとサービスの作成が走り、数分このセルが終わりません（作成済みなら何もしません）。
#
# **やること**: Registry の `DEMAND_MODEL` / `V1` を取り出し、`create_service` で推論サービス `ML_HANDSON_DEMAND_SVC` を作ります。
#
# **ポイント**
# - `service_compute_pool`: 動かす先の CPU コンピュートプール。**GPU は使いません**（このモデルは CPU で十分です）。
# - `image_repo`: モデルを載せたコンテナイメージの保存先。初回はビルドが走るため時間がかかります（数分）。
# - `ingress_enabled=True`: 外部から HTTPS で呼べる**公開エンドポイント**を作ります（認証は PAT などのトークン）。
# - `min_instances=1`: ハンズオン中にサスペンドしないよう 1 台を常駐させます。コストの面では、使わないときは `ALTER SERVICE ... SUSPEND` で止めます。
# - サービス名は一意です。作成済みなら再利用します（再実行してもエラーにしません）。
# - V1 は `enable_explainability=True` で登録したため、サービス作成時に「サービスはテーブル関数（EXPLAIN）に対応しない」という警告が出ます。デプロイは成功します。Shapley 値はウェアハウス推論（Step 6）で取得します。

# %%
from snowflake.ml.registry import Registry

reg = Registry(session=session)
mv = reg.get_model(MODEL_NAME).version("V1")

existing = session.sql(f"SHOW SERVICES LIKE '{SERVICE_NAME}' IN SCHEMA {DATABASE}.{SCHEMA}").collect()
if existing:  # サービス名は一意。作成済みなら再利用する（再実行してもエラーにしない）
    print(f"{SERVICE_NAME} は作成済み（status={existing[0]['status']}）。作成をスキップします")
else:
    mv.create_service(
        service_name=SERVICE_NAME,
        service_compute_pool=COMPUTE_POOL,     # CPU プール（GPU は使わない）
        image_repo=f"{DATABASE}.{SCHEMA}.ML_HANDSON_IMAGE_REPO",
        ingress_enabled=True,                  # 外部から HTTPS で呼べる公開エンドポイントを作る
        min_instances=1,                       # デモ中にサスペンドしないよう 1 台常駐
        max_instances=1,
    )

# %% [markdown]
# ### 5-2.2 サービスとエンドポイントの確認
# **やること**: モデルバージョンに紐づくサービスの一覧と、サービスの**エンドポイント**（公開 URL）を確認します。
#
# **ポイント**
# - `mv.list_services()` は、このバージョンから作られたサービスの名前と状態（`RUNNING` など）を返します。
# - `SHOW ENDPOINTS IN SERVICE` の `ingress_url` が**公開エンドポイント**です。外部のアプリから呼ぶときの宛先になります（認証が必要です）。
# - Snowflake の内側（Notebook や ML Job）からは、内部エンドポイント（Step 5-3 で使います）を呼べます。
#
# **使っている機能**: `ModelVersion.list_services`、`SHOW ENDPOINTS IN SERVICE` — https://docs.snowflake.com/en/developer-guide/snowflake-ml/inference/real-time-inference-rest-api ／ https://docs.snowflake.com/en/sql-reference/sql/show-services

# %%
table(mv.list_services())
table(session.sql(f"SHOW ENDPOINTS IN SERVICE {SERVICE_NAME}").select('"name"', '"port"', '"ingress_url"').to_pandas())

# ==== STEP 05c: 推論サービスの呼び出し（what-if） ====

# %% [markdown]
# ## Step 5-3: what-if — 価格と販促を変えた需要を、推論サービスに問い合わせる
# 「来週、価格を 10% 下げて販促を付けたら、需要はどれだけ増えるか」を、都度の問い合わせで試します。サービスは常駐しているので、ウェアハウスの起動を待たずに答えが返ります。
# - **Python**（`mv.run(..., service_name=...)`）、**SQL**（サービス関数 `!PREDICT`）、**REST**（HTTPS の `/predict`）の 3 通りで、同じ予測が得られます
#
# | 実行の扱い | Snowsight で確認する画面 |
# |---|---|
# | Step 5-2 で作成したサービスに問い合わせます | Models » DEMAND_MODEL » V1 » Inference Services、Notebook の図 |
#
# **参考**: Model Serving — https://docs.snowflake.com/en/developer-guide/snowflake-ml/inference/real-time-inference-rest-api

# %% [markdown]
# ### 5-3.1 サービスの確認と what-if の入力づくり
# **やること**: `ML_HANDSON_DEMAND_SVC` の状態とエンドポイントを確認し、what-if の入力を作ります。
# BEVERAGE（販促強化の対象カテゴリ）の 1 系列について、予測起点 2026-10-26 の特徴量を取り出し、
# **翌週の販促の有無（2 通り）× 計画価格（基準の 90% / 100% / 110%）の 6 通り**に書き換えます。
#
# **ポイント**
# - 他の特徴量（直近の販売実績など）は変えません。**計画値（価格・販促）だけを変えたら需要の予測がどう変わるか**を見ます。これが「予測時点で既知の将来変数」を特徴量にする利点です。
# - 価格を変えたら、`PRICE_INDEX`（計画価格 ÷ 基準価格）も一緒に変えます。
#
# **使っている機能**: `ModelVersion.list_services` — https://docs.snowflake.com/en/developer-guide/snowflake-ml/inference/real-time-inference-rest-api

# %%
from snowflake.ml.registry import Registry

mv = Registry(session=session).get_model(MODEL_NAME).version("V1")
svc = mv.list_services()
table(svc[["name", "status", "inference_endpoint", "internal_endpoint"]])

# 対象の系列: 販促強化の対象カテゴリ（BEVERAGE）の 1 系列、予測起点 2026-10-26 の特徴量
base = (session.table("DEMAND_FORECAST_LOG").filter("TARGET_WEEK = '2026-10-26' AND CATEGORY = 'BEVERAGE'")
        .select(*KEY_COLS, *FEATURE_COLS).limit(1).to_pandas())
table(base[KEY_COLS + ["UNITS_7D", "UNITS_28D", "PLANNED_PRICE", "PLANNED_PROMO"]])

# what-if: 翌週の販促の有無 × 計画価格（基準の 90% / 100% / 110%）の 6 通りを一度に問い合わせる
scenarios = []
for promo in (0, 1):
    for factor in (0.9, 1.0, 1.1):
        r = base.copy()
        r["PLANNED_PROMO"] = promo
        r["PLANNED_PRICE"] = (base["PLANNED_PRICE"] * factor).round()
        r["PRICE_INDEX"] = base["PRICE_INDEX"] * (r["PLANNED_PRICE"] / base["PLANNED_PRICE"])
        scenarios.append(r)
whatif = pd.concat(scenarios, ignore_index=True)
sample = whatif[FEATURE_COLS]

# %% [markdown]
# ### 5-3.2 Python: サービス上で推論し、what-if を図にする
# **やること**: `mv.run(df, function_name="predict", service_name=...)` で、**サービス上で**（ウェアハウスではなく）6 通りを推論します。
#
# **ポイント**
# - `service_name` を指定すると、Step 5 のウェアハウス推論ではなく、**常駐するコンテナのサービス**で実行します。都度の小さな問い合わせでも、ウェアハウスの起動を待ちません。
# - 6 通りを 1 回のリクエストにまとめて送っています（バッチで送れます）。
#
# **図の見方**: 横軸が計画価格、色が販促の有無、縦軸が翌 7 日間の需要の予測です。
# 値下げすると需要が増え、**販促ありのほうが全体に高い**ことが分かります。V1 は 2026-04 までのデータで学習した古い関係を覚えているので、8 月以降の「販促の効きが強まった」状況は反映されていません（再学習の動機です。Step 8）。
#
# **使っているもの**: `ModelVersion.run`（サービス指定） — https://docs.snowflake.com/en/developer-guide/snowflake-ml/inference/real-time-inference-rest-api ／ Plotly Express `px.bar` — https://plotly.com/python/bar-charts/

# %% 1. Python（サービス上で実行）。販促ありで価格を下げると需要が増える様子を確認する
out = mv.run(sample, function_name="predict", service_name=SERVICE_NAME)
result = pd.concat([whatif[["PLANNED_PROMO", "PLANNED_PRICE"]],
                    out.rename(columns={"output_feature_0": "FORECAST_UNITS"})["FORECAST_UNITS"].round(1)], axis=1)
table(result)

plot_df = result.assign(販促=result["PLANNED_PROMO"].map({0: "販促なし", 1: "販促あり"}),
                        価格=result["PLANNED_PRICE"].astype(int).astype(str) + " 円")
fig = px.bar(plot_df, x="価格", y="FORECAST_UNITS", color="販促", barmode="group", text="FORECAST_UNITS",
             color_discrete_map={"販促なし": "#bdbdbd", "販促あり": "#d62728"},
             category_orders={"価格": plot_df["価格"].drop_duplicates().tolist()},
             labels={"FORECAST_UNITS": "翌 7 日間の需要の予測（個）"})
fig.update_traces(texttemplate="%{y:.0f}", textposition="outside")
fig.update_layout(title="what-if: 計画価格と販促を変えたときの需要予測（1 系列）", height=400, template="plotly_white")
show(fig)

# %% [markdown]
# ### 5-3.3 SQL: サービス関数
# **やること**: サービスは SQL の関数としても呼べます: `<サービス名>!PREDICT(<特徴量>)`。
# ここでは予測ログの 3 行を、サービス関数で推論します。
#
# **ポイント**: ウェアハウス推論の `MODEL(...)!PREDICT`（Step 5）と書き方が似ていますが、こちらは**サービス上**で動きます。
# アプリや BI から SQL で、低遅延の推論を呼ぶ用途に向きます。
#
# **使っている機能**: サービス関数（SQL） — https://docs.snowflake.com/en/developer-guide/snowflake-ml/inference/real-time-inference-rest-api

# %% 2. SQL のサービス関数
table(session.sql(f"""
    SELECT SKU_ID, STORE_ID,
           {SERVICE_NAME}!PREDICT({", ".join(FEATURE_COLS)}):output_feature_0::FLOAT AS FORECAST_UNITS
    FROM DEMAND_FORECAST_LOG WHERE TARGET_WEEK = '2026-10-26' LIMIT 3
""").to_pandas())

# %% [markdown]
# ### 5-3.4 REST: リクエストの作り方
# **やること**: REST エンドポイントに送る JSON（`dataframe_split` 形式）を、pandas の `to_json(orient="split")` で作ります。
#
# **ポイント**
# - 形式は `{"dataframe_split": {"columns": [...], "data": [[...], ...]}}` です。サービスは `{"data": [[行番号, {"output_feature_0": 予測値}], ...]}` を返します。
# - メソッド名は URL のパスになります（`predict` → `/predict`）。メソッド名の `_` は `-` に置き換わります。
# - 外部アプリからは**公開エンドポイント**（`inference_endpoint`）を、PAT（Programmatic Access Token）で認証して呼びます: `Authorization: Snowflake Token="<PAT>"`。
# - Snowflake の内側（Notebook・ML Job）からは**内部エンドポイント**（`internal_endpoint`）を、認証ヘッダーなしで呼べます。
# - ここで定義する 2 つの関数は、どちらも `requests`（HTTP クライアント）で POST します。
#
# **使っているライブラリ**: requests — https://requests.readthedocs.io/ ／ REST API — https://docs.snowflake.com/en/developer-guide/snowflake-ml/inference/real-time-inference-rest-api

# %% 3. REST（dataframe_split 形式のリクエスト）
payload = {"dataframe_split": json.loads(sample.to_json(orient="split"))}
print(json.dumps(payload)[:300], "...")


def call_rest_internal(payload: dict) -> dict:
    """Snowflake 内（Notebook / ML Job）から内部エンドポイントを呼ぶ。メソッド名の _ は - に置き換わる（predict → /predict）。"""
    import requests
    url = f"{svc['internal_endpoint'].iloc[0]}/predict"
    return requests.post(url, json=payload, timeout=30).json()


def call_rest_public(payload: dict, pat: str) -> dict:
    """外部アプリから公開エンドポイントを呼ぶ（PAT 認証）。"""
    import requests
    url = f"https://{svc['inference_endpoint'].iloc[0]}/predict"
    headers = {"Authorization": f'Snowflake Token="{pat}"', "Content-Type": "application/json"}
    return requests.post(url, json=payload, headers=headers, timeout=30).json()


# %% [markdown]
# ### 5-3.5 REST を呼ぶ（Snowflake 内の Notebook から）
# **やること**: Notebook（Snowflake の中）で動いているので、内部エンドポイントをそのまま呼びます。HTTP 200 で、6 通りの予測が返ります。
#
# **ポイント**: 返り値の `output_feature_0` が Python 版・SQL 版と同じ予測値です。外部のアプリからは、公開エンドポイントを PAT 認証で呼びます（`call_rest_public`）。

# %% [nb] Snowflake 内（Notebook）なら、そのまま内部エンドポイントを呼ぶ
print(call_rest_internal(payload))

# %% [cli] ローカル（CLI）から検証する場合は、Snowflake 内で動く ML Job（CPU プール）から内部エンドポイントを呼ぶ
from snowflake.ml.jobs import remote

url = f"{svc['internal_endpoint'].iloc[0]}/predict"


@remote(COMPUTE_POOL, stage_name=JOB_STAGE, session=session)
def rest_from_account(url: str, payload: dict) -> dict:
    import requests
    r = requests.post(url, json=payload, timeout=60)
    return {"status": r.status_code, "body": r.json()}


job = rest_from_account(url, payload)
job.wait()
print(job.status, job.result())
assert job.result()["status"] == 200, "REST の呼び出しが失敗しました"

# ==== STEP 06: Explainability ====

# %% [markdown]
# ## Step 6: ML Explainability — 予測が大きい理由を Shapley 値で説明する
# 需給計画の担当者に「なぜこの系列の予測が大きいのか」を、直近の販売量・販促・価格の寄与として説明します。
# - Registry に `enable_explainability=True` で登録した V1 の `explain` メソッドで、Shapley 値を取得します（ウェアハウス推論。推論サービスでは `EXPLAIN`（テーブル関数）は使えません）
# - 表（Python / SQL）→ shap の図（全体の重要度・分布・価格と販促の関係・1 件の内訳）の順に見ます
#
# | 実行の扱い | Snowsight で確認する画面 |
# |---|---|
# | – | – |
#
# **参考**: ML Explainability — https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/model-explainability

# %% [markdown]
# ### 6.0 Shapley 値とは
# **Shapley 値（SHAP）**は、「この予測は、基準値（全体の平均的な予測）から、各特徴量によってどれだけ上下したか」を特徴量ごとに分解した値です。
# **基準値 + 全特徴量の Shapley 値の合計 = その予測値** という加法性があります（下のセルで確かめます）。
# Registry に `enable_explainability=True` で登録したので、`explain` メソッドで Shapley 値を取得できます（内部の実装は SHAP ライブラリです）。
# 「基準値」は**背景データ**（登録時に `sample_input_data` として渡した 1,000 行）の平均的な予測に基づきます。
#
# **注意**: XGBoost 3.1 以降のモデルで explain を有効にするには、モデル環境に shap 0.50.0 以上が必要です（snowflake-ml-python 2.11.0 以降）。
#
# **使っている機能**: ML Explainability — https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/model-explainability

# %%
from snowflake.ml.registry import Registry

mv = Registry(session=session).get_model(MODEL_NAME).default   # 既定バージョン（V1）
print("model version:", mv.version_name)

# %% [markdown]
# ### 6.1 予測が大きい系列の Shapley 値（表）
# **やること**: 2026-10-26 の週で、販促ありかつ予測が大きい上位 3 系列について `explain` を呼び、特徴量ごとの Shapley 値を表にします。
# 正の値はその特徴量が予測を**押し上げた**、負の値は**押し下げた**ことを表します。

# %% 予測が大きい系列について、どの特徴量が予測を押し上げたか
top3 = (session.table("DEMAND_FORECAST_LOG").filter("TARGET_WEEK = '2026-10-26' AND PLANNED_PROMO = 1")
        .sort(F.col("PRED_UNITS").desc()).limit(3))
expl = mv.run(top3.select(*KEY_COLS, *FEATURE_COLS), function_name="explain").to_pandas()
shap_cols = [c for c in expl.columns if c.endswith("_explanation")]
table(expl[KEY_COLS + shap_cols].set_index(KEY_COLS).T)

# %% [markdown]
# ### 6.2 SQL から Shapley 値を取得する
# `explain` は**テーブル関数**です。SQL では `TABLE(MV!EXPLAIN(...))` で呼びます（`WITH MV AS MODEL <名前> VERSION <バージョン>` で対象を指定）。
# 結果は上の Python と同じです。
#
# **使っている機能**: `MODEL ... VERSION` と `!EXPLAIN`（SQL） — https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/model-explainability

# %% SQL ではテーブル関数として呼ぶ
table(session.sql(f"""
    WITH MV AS MODEL {MODEL_NAME} VERSION V1
    SELECT p.SKU_ID, p.STORE_ID, e.*
    FROM (SELECT * FROM DEMAND_FORECAST_LOG WHERE TARGET_WEEK = '2026-10-26' AND PLANNED_PROMO = 1
          ORDER BY PRED_UNITS DESC LIMIT 1) p,
         TABLE(MV!EXPLAIN({", ".join("p." + c for c in FEATURE_COLS)})) e
""").to_pandas().T)

# %% [markdown]
# ### 6.3 多数の予測の Shapley 値を取得し、shap の形式にそろえる
# **やること**: 2026-10-26 の週から 1,000 系列を（`HASH` で決まった順に）取り出し、`explain`（Shapley 値）と `predict`（予測値）を実行して、**`shap.Explanation`** にまとめます。
# `shap.Explanation` は shap ライブラリの標準の入れ物で、`values`（Shapley 値）、`base_values`（基準値）、`data`（特徴量の値）、`feature_names` を持ち、shap の各種グラフにそのまま渡せます。
#
# **ポイント**
# - `explain` は Shapley 値だけを返し、基準値は返しません。そこで **基準値 = 予測値 − Shapley 値の合計** として求めます（全行でほぼ同じ値になり、これが背景データに基づく基準値です）。
# - 加法性の確認: 「基準値 + Shapley 値の合計 = 予測値」が全行で成り立つことを、最大誤差で示します（定義から 0 になるので、基準値が全行で一定かどうかを見ます）。
# - 重い計算（Shapley 値）は Snowflake のウェアハウスで行い、手元（Notebook）には 1,000 行 × 15 特徴量の小さな結果だけを持ってきます。
#
# **使っているライブラリ**: shap（`shap.Explanation`） — https://shap.readthedocs.io/en/latest/generated/shap.Explanation.html

# %%
import shap

shap_sample = (session.table("DEMAND_FORECAST_LOG").filter("TARGET_WEEK = '2026-10-26'")
          .sort(F.hash(F.col("SKU_ID"), F.col("STORE_ID"))).limit(1000)
          .select(*KEY_COLS, "CATEGORY", *FEATURE_COLS))
inputs = shap_sample.select(*KEY_COLS, *FEATURE_COLS)
ex = mv.run(inputs, function_name="explain").to_pandas()
pr = mv.run(inputs, function_name="predict").to_pandas()[KEY_COLS + ["output_feature_0"]]
df = ex.merge(pr, on=KEY_COLS)

values = df[[f"{c}_explanation" for c in FEATURE_COLS]].to_numpy(dtype=float)
pred = df["output_feature_0"].to_numpy(dtype=float)
base = pred - values.sum(axis=1)          # 基準値 = 予測 − Shapley 値の合計
print(f"基準値（平均的な予測）: {base.mean():.2f} 個（行間のばらつき: {base.std():.4f}）")

shap_exp = shap.Explanation(values=values, base_values=base, data=df[FEATURE_COLS].to_numpy(dtype=float),
                       feature_names=FEATURE_COLS)
print(shap_exp.shape)

# %% [markdown]
# ### 6.4 1 件の予測の内訳（Plotly のウォーターフォール図）
# **見ること**: 1,000 件のうち**予測が最大の 1 件**について、基準値から出発し、特徴量ごとに予測がどれだけ上下して最終の予測値になるかを、ウォーターフォール図にします。
# 赤が押し上げ、青が押し下げです。左端は基準値（全体の平均的な予測）、右端がこの系列の予測値です。
#
# **使っているもの**: Plotly `go.Waterfall` — https://plotly.com/python/waterfall-charts/

# %%
i = int(np.argmax(pred))
contrib = pd.Series(values[i], index=FEATURE_COLS)
contrib = contrib.reindex(contrib.abs().sort_values(ascending=False).index)
top, rest = contrib.iloc[:8], contrib.iloc[8:].sum()
steps = list(top.items()) + [("その他", rest)]
labels = ["基準値"] + [f"{k} = {df[k].iloc[i]:g}" if k in df else k for k, _ in steps] + ["予測値"]
fig = go.Figure(go.Waterfall(
    orientation="v", measure=["absolute"] + ["relative"] * len(steps) + ["total"],
    x=labels, y=[float(base[i])] + [v for _, v in steps] + [0], text=[f"{float(base[i]):.0f}"] + [f"{v:+.1f}" for _, v in steps] + [f"{pred[i]:.0f}"],
    increasing=dict(marker=dict(color="#d62728")), decreasing=dict(marker=dict(color="#1f77b4")),
    totals=dict(marker=dict(color="#7f7f7f")), connector=dict(line=dict(color="#bdbdbd")),
))
fig.update_layout(title=f"{df['SKU_ID'].iloc[i]} × {df['STORE_ID'].iloc[i]} の予測 {pred[i]:.0f} 個の内訳（特徴量の値つき）",
                  height=460, template="plotly_white", yaxis_title="個 / 7 日", margin=dict(b=120))
show(fig)

# %% [markdown]
# ### 6.5 shap による Shapley 値の図解
# shap ライブラリのグラフで、Shapley 値を**全体**と**個別**の両方から見ます。
# 以降の図は shap が描く画像（Matplotlib）で、特徴量名は英語のままです。
#
# | 図 | shap の関数 | 何が分かるか |
# |---|---|---|
# | 6.6 | `shap.plots.bar` | 全体で、どの特徴量が予測に効いているか（Shapley 値の絶対値の平均） |
# | 6.7 | `shap.plots.beeswarm` | 特徴量ごとの Shapley 値の分布。色は特徴量の値（赤 = 大きい）。**値が大きいと予測が上がるか下がるか**が分かる |
# | 6.8 | `shap.plots.scatter` | 1 つの特徴量の値と Shapley 値の関係（依存関係）。色で別の特徴量との交互作用も見る |
# | 6.9 | `shap.plots.waterfall` | 1 件の予測の内訳（6.4 の Plotly 版と同じ内容を shap 標準の形で） |

# %% [markdown]
# ### 6.6 全体の重要度（`shap.plots.bar`）
# **見ること**: 1,000 件の Shapley 値の絶対値の平均が大きい順です。直近 28 日の販売数（`UNITS_28D`）が圧倒的に大きく、次いで 91 日の販売数、さらに**販促の計画（`PLANNED_PROMO`）や価格（`PRICE_INDEX`）**のような「予測時点で既知の計画値」が続きます。
# Step 3 の図 3-4（XGBoost の gain）とは順位が少し違います。gain は「木の分割でどれだけ精度が上がったか」、Shapley 値は「実際の予測を平均でどれだけ動かしたか」という別の指標だからです。
#
# **使っているライブラリ**: `shap.plots.bar` — https://shap.readthedocs.io/en/latest/generated/shap.plots.bar.html

# %%
shap.plots.bar(shap_exp, max_display=12, show=False)
show_plt()

# %% [markdown]
# ### 6.7 Shapley 値の分布（`shap.plots.beeswarm`）
# **見ること**: 1 点が 1 件の予測です。横軸が Shapley 値（右 = 予測を押し上げた）、色が特徴量の値（赤 = 大きい、青 = 小さい）です。
# 例えば `PLANNED_PROMO` は、販促あり（赤）の点が右（需要を押し上げる側）に、なし（青）の点が左に集まります。`UNITS_28D` は、販売実績が大きい（赤）ほど右に広がります。
#
# **使っているライブラリ**: `shap.plots.beeswarm` — https://shap.readthedocs.io/en/latest/generated/shap.plots.beeswarm.html

# %%
shap.plots.beeswarm(shap_exp, max_display=12, show=False)
show_plt()

# %% [markdown]
# ### 6.8 価格と販促の関係（`shap.plots.scatter`）
# **見ること**: 横軸が `PRICE_INDEX`（計画価格 ÷ 基準価格。1 より小さい = 値下げ）、縦軸がその Shapley 値、色が販促の有無です。
# **値下げ（左）ほど Shapley 値が大きい**傾向があり、その効きは販促あり（赤）のほうが強い、という交互作用が読み取れます。what-if 分析（Step 5-3）で確かめることと同じ関係です。
#
# **使っているライブラリ**: `shap.plots.scatter` — https://shap.readthedocs.io/en/latest/generated/shap.plots.scatter.html

# %%
shap.plots.scatter(shap_exp[:, "PRICE_INDEX"], color=shap_exp[:, "PLANNED_PROMO"], show=False)
show_plt()

# %% [markdown]
# ### 6.9 1 件の予測の内訳（`shap.plots.waterfall`）
# **見ること**: 6.4 と同じ 1 件（予測が最大の系列）を、shap 標準のウォーターフォール図で描きます。`E[f(X)]` が基準値、`f(x)` が予測値です。赤い矢印が押し上げ、青が押し下げです。
#
# **使っているライブラリ**: `shap.plots.waterfall` — https://shap.readthedocs.io/en/latest/generated/shap.plots.waterfall.html

# %%
shap.plots.waterfall(shap_exp[i], max_display=10, show=False)
show_plt()

# ==== STEP 07: Model Monitor ====

# %% [markdown]
# ## Step 7: ML Observability — Model Monitor で性能の劣化とドリフトを検知する
# V1 は 2026-04 までのデータで学習しました。8 月に販促強化と価格改定が始まると、**MAPE が悪化**し、**入力の分布（価格・販促）が変わります**。これを Model Monitor で追います。
# - 予測ログと確定した実績を結合したテーブル（Step 5 で作成）を**ソース**に、ホールドアウト期間の予測を**ベースライン**にして、モデルバージョンごとにモニターを作ります
# - 性能（MAPE・RMSE）、ドリフト（PSI・Jensen-Shannon）、セグメント別（カテゴリ）を、SQL 関数で取得して図にします
# - 実績は対象週の終了後に確定するので、**確定した週だけ**がソースに入ります（実績の遅延）
#
# | 実行の扱い | Snowsight で確認する画面 |
# |---|---|
# | モニターが無ければ作成します（作成済みならスキップ）。メトリクスの取得と図を実行します | Models » DEMAND_MODEL » Monitors（性能・ドリフト・セグメント）。ロールは `ML_HANDSON_ROLE` |
#
# **参考**: ML Observability — https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/model-observability ／ CREATE MODEL MONITOR — https://docs.snowflake.com/en/sql-reference/sql/create-model-monitor

# %% [markdown]
# ### 7.1 モニターの作成
# **やること**: モデルバージョン V1 のモニターを作ります（作成済みならスキップします）。
#
# **ポイント**
# - `SOURCE`: 予測ログのテーブル（タイムスタンプ、ID、特徴量、予測値、実績）。公式は**テーブルまたはビュー**としていますが、このデモ環境ではビューで作成に失敗したためテーブルを使いました（原因は未特定）。
# - `BASELINE`: ドリフトの基準です（学習に使っていないホールドアウト期間 2026-05〜06 の予測）。作成時に指定するほか、`ALTER MODEL MONITOR ... SET BASELINE` で後から設定・置換できます（後者は本ハンズオンでは未検証）。
# - `AGGREGATION_WINDOW` は日単位のみです。週次の予測は `'1 day'` の窓で集計し、取得時に `'1 WEEK'` / `'1 MONTH'` で束ねます（`'7 days'` の窓は 1970-01-01 起点の木曜始まりに揃うため、月曜始まりの週とずれます）。
# - `SEGMENT_COLUMNS`: カテゴリ別・地域別のように、サブセットごとにも見られます（最大 5 列）。
# - モニターは**モデルバージョンごとに 1 つ**です。実績列に NULL があるとモニターがサスペンドするため、実績が確定した週だけをソースに入れます。
# - 同じ文は `sql/07_model_monitor.sql` にもあり、Snowsight のワークシートで実行することもできます。
#
# **使っている機能**: `CREATE MODEL MONITOR` — https://docs.snowflake.com/en/sql-reference/sql/create-model-monitor

# %% モニターの作成（作成済みならスキップ）
exists = session.sql(f"SHOW MODEL MONITORS LIKE '{MONITOR_NAME}' IN SCHEMA {DATABASE}.{SCHEMA}").collect()
if exists:
    print(f"{MONITOR_NAME} は作成済み。作成をスキップします")
else:
    session.sql("""
CREATE OR REPLACE MODEL MONITOR DEMAND_MODEL_V1_MONITOR WITH
    MODEL = DEMAND_MODEL
    VERSION = 'V1'
    FUNCTION = 'predict'
    SOURCE = DEMAND_MONITOR_SRC_V1
    BASELINE = DEMAND_BASELINE
    TIMESTAMP_COLUMN = TARGET_WEEK
    ID_COLUMNS = (SKU_ID, STORE_ID)
    PREDICTION_SCORE_COLUMNS = (PRED_UNITS)
    ACTUAL_SCORE_COLUMNS = (ACTUAL_UNITS)
    SEGMENT_COLUMNS = (CATEGORY, REGION)
    WAREHOUSE = ML_HANDSON_WH
    REFRESH_INTERVAL = '1 hour'
    AGGREGATION_WINDOW = '1 day';
    """).collect()
    print(f"{MONITOR_NAME} を作成しました")
table(pd.DataFrame([r.as_dict() for r in session.sql(f"DESC MODEL MONITOR {MONITOR_NAME}").collect()]))   # DESC は collect で取る（DataFrame 化できない）

# %% [markdown]
# ### 7.2 性能: MAPE の推移
# **やること**: `MODEL_MONITOR_PERFORMANCE_METRIC` で、月次と週次の MAPE を取得して図にします。
#
# **見ること**: 2026-07 までは 0.09 前後でしたが、**2026-08（点線の週）から悪化**します。週次で見ると、悪化の始まりがはっきり分かります。
#
# **ポイント**
# - 指標は SQL のテーブル関数で取得するので、BI ツールや独自のダッシュボードにもそのまま使えます。
# - 回帰では RMSE / MAE / MAPE / MSE が標準です。**バイアス（過小予測）と WAPE は標準にない**ので、ソースのテーブルから SQL で計算します（7.5）。
#
# **使っている機能**: `MODEL_MONITOR_PERFORMANCE_METRIC` — https://docs.snowflake.com/en/sql-reference/functions/model-monitor-performance-metric ／ Plotly `make_subplots` — https://plotly.com/python/subplots/

# %% 月次・週次の MAPE
RANGE = "'2026-07-01'::TIMESTAMP_NTZ, '2026-11-01'::TIMESTAMP_NTZ"


def perf(metric: str, granularity: str, fmt: str, segment: str = ""):
    """性能指標（MODEL_MONITOR_PERFORMANCE_METRIC）。segment は '{"SEGMENTS": [...]}' の JSON 文字列。"""
    return session.sql(f"""
        SELECT TO_VARCHAR(EVENT_TIMESTAMP, '{fmt}') AS PERIOD, ROUND(METRIC_VALUE, 4) AS VALUE
        FROM TABLE(MODEL_MONITOR_PERFORMANCE_METRIC('{MONITOR_NAME}', '{metric}', '{granularity}', {RANGE}{segment}))
        ORDER BY 1""").to_pandas()


for _ in range(30):   # 作成直後は集計に数分かかることがある。2026-07〜10 の 4 か月分がそろうまで待つ
    mape_month = perf("MAPE", "1 MONTH", "YYYY-MM")
    if len(mape_month) >= 4:
        break
    print("モニターの集計を待っています…")
    time.sleep(20)
else:
    raise RuntimeError("モニターのメトリクスが取得できません。DESC MODEL MONITOR で状態を確認してください")
mape_week = perf("MAPE", "1 WEEK", "YYYY-MM-DD")
table(mape_month.rename(columns={"PERIOD": "MONTH", "VALUE": "MAPE"}))

fig = make_subplots(rows=1, cols=2, column_widths=[0.4, 0.6], subplot_titles=("月次の MAPE", "週次の MAPE"))
fig.add_trace(go.Bar(x=mape_month["PERIOD"], y=mape_month["VALUE"], marker_color="#d62728", text=mape_month["VALUE"], textposition="outside",
                     showlegend=False), row=1, col=1)
fig.add_trace(go.Scatter(x=mape_week["PERIOD"], y=mape_week["VALUE"], mode="lines+markers", line=dict(color="#1f77b4"), showlegend=False), row=1, col=2)
fig.add_shape(type="line", x0=DRIFT_START, x1=DRIFT_START, y0=0, y1=1, xref="x2", yref="y2 domain", line=dict(color="red", dash="dot"))
fig.add_annotation(x=DRIFT_START, y=1, xref="x2", yref="y2 domain", text="2026-08-03 販促強化・価格改定", showarrow=False,
                   xanchor="right", yanchor="bottom", font=dict(color="red"))
fig.update_layout(height=380, template="plotly_white", margin=dict(t=60))
show(fig)

# %% [markdown]
# ### 7.3 ドリフト: 入力と予測の分布の変化
# **やること**: `MODEL_MONITOR_DRIFT_METRIC` で、ベースライン（2026-05〜06）と比べた分布の変化を取得します。
# 販促フラグ（`PLANNED_PROMO`）と計画価格指数（`PRICE_INDEX`）は **PSI**（Population Stability Index）、予測値（`PRED_UNITS`）は **Jensen-Shannon 距離**です。
#
# **見ること**: 8 月以降、**価格指数の PSI が 5〜6 と極端に大きく**なります（PSI は 0.2 を超えると、一般に「大きな変化」とされます）。販促フラグの PSI は約 0.1（「やや変化」の水準）で、予測値の Jensen-Shannon 距離も 7 月の約 0.03 から約 0.07〜0.10 に上がります。**性能の悪化（実績が確定してから分かる）より先に、入力の変化は実績を待たずに見えます**。価格指数が極端に大きいのは、8 月以降の計画価格が、ベースライン期間の範囲外に出るためです（【未確認】要因の切り分けはしていません）。
#
# **ポイント**: ドリフト指標は実績に依存しません（実績列は性能指標にだけ必要）。これを早期の警告に使えます。
#
# **使っている機能**: `MODEL_MONITOR_DRIFT_METRIC` — https://docs.snowflake.com/en/sql-reference/functions/model-monitor-drift-metric

# %% ドリフト指標（PSI と Jensen-Shannon）
def drift(metric: str, column: str, fmt: str = "YYYY-MM"):
    return session.sql(f"""
        SELECT TO_VARCHAR(EVENT_TIMESTAMP, '{fmt}') AS PERIOD, ROUND(METRIC_VALUE, 4) AS VALUE
        FROM TABLE(MODEL_MONITOR_DRIFT_METRIC('{MONITOR_NAME}', '{metric}', '{column}', '1 MONTH', {RANGE}))
        ORDER BY 1""").to_pandas()


psi_promo = drift("POPULATION_STABILITY_INDEX", "PLANNED_PROMO")
psi_price = drift("POPULATION_STABILITY_INDEX", "PRICE_INDEX")
js_pred = drift("JENSEN_SHANNON", "PRED_UNITS")
table(psi_promo.merge(psi_price, on="PERIOD", suffixes=("_PLANNED_PROMO", "_PRICE_INDEX")).merge(
    js_pred.rename(columns={"VALUE": "VALUE_PRED_UNITS(JS)"}), on="PERIOD"))

fig = go.Figure()
fig.add_trace(go.Bar(x=psi_promo["PERIOD"], y=psi_promo["VALUE"], name="PSI: 販促フラグ", marker_color="#d62728"))
fig.add_trace(go.Bar(x=psi_price["PERIOD"], y=psi_price["VALUE"], name="PSI: 価格指数", marker_color="#ff7f0e"))
fig.add_trace(go.Bar(x=js_pred["PERIOD"], y=js_pred["VALUE"], name="Jensen-Shannon: 予測値", marker_color="#1f77b4"))
fig.add_hline(y=0.2, line=dict(color="gray", dash="dot"), annotation_text="PSI 0.2（一般的な目安）")
fig.update_layout(barmode="group", height=380, template="plotly_white", margin=dict(t=40), yaxis_title="ドリフト指標")
fig.update_xaxes(type="category")
show(fig)

# %% [markdown]
# ### 7.4 セグメント別: 悪化しているのはどこか
# **やること**: セグメント列 `CATEGORY` を指定して、カテゴリ別の MAPE を取得します（`{"SEGMENTS": [{"column": "CATEGORY", "value": "BEVERAGE"}]}`）。
#
# **見ること**: 販促強化の対象である **BEVERAGE は大きく悪化**し、対象外の **FROZEN はほとんど変わりません**。全体の MAPE だけでは、原因のカテゴリが分かりません。セグメントで切ると、再学習の判断（どこを直すか）がしやすくなります。
#
# **ポイント**: セグメント列は文字列（STRING）のみで、1 列あたりの値の種類は少ないほど扱いやすくなります。

# %% カテゴリ別の MAPE
def seg(value: str):
    return perf("MAPE", "1 MONTH", "YYYY-MM", f""", '{{"SEGMENTS": [{{"column": "CATEGORY", "value": "{value}"}}]}}'""")


mape_bev, mape_fro = seg("BEVERAGE"), seg("FROZEN")
fig = go.Figure()
fig.add_trace(go.Scatter(x=mape_bev["PERIOD"], y=mape_bev["VALUE"], mode="lines+markers", name="BEVERAGE（対象）", line=dict(color="#d62728")))
fig.add_trace(go.Scatter(x=mape_fro["PERIOD"], y=mape_fro["VALUE"], mode="lines+markers", name="FROZEN（対象外）", line=dict(color="#7f7f7f")))
fig.add_trace(go.Scatter(x=mape_month["PERIOD"], y=mape_month["VALUE"], mode="lines+markers", name="全体", line=dict(color="#1f77b4", dash="dot")))
fig.update_layout(height=360, template="plotly_white", margin=dict(t=30), yaxis_title="MAPE")
fig.update_xaxes(type="category")
show(fig)

# %% [markdown]
# ### 7.5 バイアスと WAPE: ソースのテーブルから SQL で計算
# モニターの標準指標にないものは、ソースのテーブルから計算します。
# - **バイアス** = （予測合計 − 実績合計）÷ 実績合計。**マイナスは過小予測**で、欠品リスクが高まる方向です
# - **WAPE** = 誤差の絶対値の合計 ÷ 実績の合計（販売数の多い系列を重く見る指標）
#
# 8 月以降のバイアスは大きなマイナスになり、V1 が需要を**低く見積もり続けている**ことが分かります。次の Step 8 で、これを再学習で直します。

# %% バイアスと WAPE（月次）
table(session.sql("""
    SELECT TO_VARCHAR(TARGET_WEEK, 'YYYY-MM') AS MONTH,
           ROUND((SUM(PRED_UNITS) - SUM(ACTUAL_UNITS)) / SUM(ACTUAL_UNITS), 4) AS BIAS,
           ROUND(SUM(ABS(PRED_UNITS - ACTUAL_UNITS)) / SUM(ACTUAL_UNITS), 4)   AS WAPE
    FROM DEMAND_MONITOR_SRC_V1
    GROUP BY 1 ORDER BY 1
""").to_pandas())

# ==== STEP 08: 再学習 DAG ====

# %% [markdown]
# ## Step 8: ML Jobs と Task Graph — 再学習 → 品質ゲート → 本番切替を自動化する
# Step 7 で V1 の劣化を検知しました。ここでは、**再学習から本番切替まで**を Task Graph（DAG）にして実行します。
#
# | # | タスク | 内容 | 主な機能 |
# |---|---|---|---|
# | 1 | RETRAIN_MODEL | ドリフト後の週を重く見て再学習し、新バージョンとして Registry に登録（ML Job） | ML Jobs（`@remote`）、Feature Store、Registry |
# | 2 | CHECK_QUALITY | 品質ゲート（分岐）: 現行より MAPE が 10% 以上改善し、かつナイーブ予測より良いか | `DAGTaskBranch`、`MODEL_MONITOR_PERFORMANCE_METRIC` |
# | 3 | PROMOTE_MODEL | 合格なら、既定バージョンを切り替え、新バージョン用のモニターを作成 | `ALTER MODEL`、`CREATE MODEL MONITOR` |
# | 4 | SKIP_PROMOTION | 不合格なら見送り（現行を継続） | – |
#
# | 実行の扱い | Snowsight で確認する画面 |
# |---|---|
# | 実行設定の `RUN_RETRAIN = True` で、再学習 DAG を実行します。実行中の待ち時間に、Snowsight の Task Graph を開いて進み具合を確認できます | Catalog » Explorer » ML_HANDSON_DB » DEMAND » Tasks » DEMAND_RETRAIN_DAG の Graph・Run History。実行後は Models » DEMAND_MODEL（V2 が既定） |
#
# **参考**: ML Jobs — https://docs.snowflake.com/en/developer-guide/snowflake-ml/ml-jobs/overview ／ Task Graph（Python API）— https://docs.snowflake.com/en/developer-guide/snowflake-python-api/snowflake-python-managing-tasks ／ ML パイプラインのクックブック — https://docs.snowflake.com/en/developer-guide/cortex-ai-cookbook/ml-pipeline-orchestration

# %% [markdown]
# ### 8.1 ライブラリの読み込み
# **使っている機能・ライブラリ**
# | 機能 / ライブラリ | 役割 | ドキュメント |
# |---|---|---|
# | `snowflake.ml.jobs.remote`（ML Jobs） | Python 関数を、コンピュートプール上のコンテナ（Container Runtime）で実行するジョブにする | https://docs.snowflake.com/en/developer-guide/snowflake-ml/ml-jobs/overview |
# | `snowflake.core.task.dagv1`（`DAG`、`DAGTask`、`DAGTaskBranch`、`DAGOperation`） | タスクの依存関係（DAG）を Python で定義してデプロイ・実行 | https://docs.snowflake.com/en/developer-guide/snowflake-python-api/snowflake-python-managing-tasks ／ https://docs.snowflake.com/en/developer-guide/snowflake-python-api/snowflake-python-managing-tasks |
# | `TaskContext` | タスク間で値（return value）や設定（config）を受け渡す | https://docs.snowflake.com/en/developer-guide/snowflake-python-api/snowflake-python-managing-tasks |
# | `Cron` | スケジュール（cron 式とタイムゾーン） | https://docs.snowflake.com/en/developer-guide/snowflake-python-api/snowflake-python-managing-tasks |

# %%
from snowflake.core import CreateMode, Root
from snowflake.core.task import Cron
from snowflake.core.task.dagv1 import DAG, DAGOperation, DAGTask, DAGTaskBranch
from snowflake.ml.jobs import remote
from snowflake.snowpark import Session

DAG_NAME = "DEMAND_RETRAIN_DAG"

# %% [markdown]
# ### 8.2 RETRAIN_MODEL — 再学習の ML Job
# （8.2〜8.4 のセルは**関数の定義だけ**で、実行しても何も起きません。実際に動くのは 8.7 の実行時です。時間が足りないときは読み飛ばします。）
#
# **やること**: 直近のデータで新しいモデルを学習し、Registry に**新しいバージョン**として登録する関数です。
# `@remote` を付けると、この関数が **ML Job**（CPU コンピュートプール上のコンテナ）として実行されます。そのまま Task Graph のタスクにもなります。
#
# **流れ**
# 1. 設定（Feature の列名、モデル名など）を **`TaskContext` の config** から読む。
# 2. 新しいバージョン名を採番する（V1 の次 = V2、再実行しても衝突しない）。
# 3. Feature Store から、**Step 2 と同じ Feature View** で Dataset を作る。評価用に最新月（2026-10）を残し、2026-09 までを学習に使う。
# 4. ドリフト後（`drift_start` 以降）の週に **サンプル重み 3** を付けて XGBoost を学習する。
# 5. 学習に使っていない 2026-10 を評価し、**ナイーブ予測**（前週と同じ）も同じ期間で計算する。
# 6. `reg.log_model` で `V2` として登録する（回帰・Explainability つき）。
# 7. 評価結果を JSON にして `ctx.set_return_value` に返す。次のタスク（品質ゲート）がこれを読む。
#
# **ポイント**
# - 関数の中で `import` しているのは、ML Job にコードを送って**リモートで実行**するためです（関数の外の import に依存しない）。
# - 学習データの作り方（Feature View、`join_method="cte"`）は Step 2 と同じなので、**学習と推論で特徴量の定義がずれません**。
# - 評価期間を学習から外しているので、新モデルの精度は**未来に対する**実力に近い値です。
#
# **使っている機能**: ML Jobs `@remote` — https://docs.snowflake.com/en/developer-guide/snowflake-ml/ml-jobs/overview ／ Feature Store `generate_dataset` / `retrieve_feature_values` — https://docs.snowflake.com/en/developer-guide/snowflake-ml/feature-store/overview ／ Model Registry `log_model` — https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/overview ／ XGBoost `sample_weight` — https://xgboost.readthedocs.io/en/stable/python/python_api.html

# %% ML Job: Dataset V2 生成 → 学習 → Registry へ V2 登録（Container Runtime / CPU プール上で実行される）
@remote(COMPUTE_POOL, stage_name=JOB_STAGE, database=DATABASE, schema=SCHEMA)
def retrain_model() -> None:
    import json

    import numpy as np
    import pandas as pd
    from snowflake.core.task.context import TaskContext
    from snowflake.ml.feature_store import FeatureStore
    from snowflake.ml.model import task
    from snowflake.ml.registry import Registry
    from snowflake.snowpark import Session
    from xgboost import XGBRegressor

    session = Session.builder.getOrCreate()
    session.sql("ALTER SESSION SET TIMEZONE = 'UTC'").collect()
    ctx = TaskContext(session)
    cfg = ctx.get_task_graph_config()
    feature_cols = json.loads(cfg["feature_cols"])
    label, ts_col = cfg["label_col"], cfg["ts_col"]

    def metrics(a, p):
        a, p = np.asarray(a, dtype=float), np.asarray(p, dtype=float)
        return {"wape": round(float(np.abs(a - p).sum() / a.sum()), 4),
                "mape": round(float(np.mean(np.abs(a - p) / a)), 4),
                "bias": round(float((p - a).sum() / a.sum()), 4)}

    # 新しいバージョン名を採番（V1, V2, ... の次）。再実行しても衝突しない
    reg = Registry(session=session)
    existing = [int(v.version_name[1:]) for v in reg.get_model(cfg["model_name"]).versions()
                if v.version_name[1:].isdigit()]
    version = f"V{max(existing) + 1}"

    # 評価用に最新月（起点 2026-10 の 4 週）を残して学習データを作る。特徴量は学習時と同じ Feature View（Tile 集計）
    fs = FeatureStore(session=session, database=cfg["database"], name=cfg["schema"], default_warehouse=cfg["warehouse"])
    features = [fs.get_feature_view("SKU_STORE_PROFILE_FV", "V1").slice(["CATEGORY_CODE", "REGION_CODE", "STORE_SIZE"]),
                fs.get_feature_view("SALES_TILES_FV", "V1"),
                fs.get_feature_view("PRICE_PROMO_PLAN_FV", "V1")]
    spine = session.table("DEMAND_LABELS").filter("ORIGIN_DATE < '2026-10-01'")
    ds = fs.generate_dataset(
        name=cfg["dataset_name"], version=version, spine_df=spine, features=features,
        spine_timestamp_col=ts_col, spine_label_cols=[label], join_method="cte",
        desc="需要予測 再学習データ（予測起点 2024-04〜2026-09）",
    )
    pdf = ds.read.to_pandas()
    pdf[ts_col] = pd.to_datetime(pdf[ts_col]).dt.tz_localize(None)
    # ドリフト後の傾向（販促の効き・水準）を強く反映するため、ドリフト後の週のデータに重みを付ける
    weight = pdf[ts_col].ge(cfg["drift_start"]).map({True: 3.0, False: 1.0})

    model = XGBRegressor(max_depth=7, n_estimators=400, learning_rate=0.05, subsample=0.8,
                         eval_metric="rmse", random_state=42)
    model.fit(pdf[feature_cols].astype("float64"), pdf[label].astype("float64"), sample_weight=weight, verbose=False)

    # 品質ゲート用の評価データ: 学習に使っていない最新月（2026-10）。ナイーブ予測（前週と同じ = UNITS_7D）も同じ期間で計算
    eval_spine = session.table("DEMAND_LABELS").filter("ORIGIN_DATE >= '2026-10-01'")
    eval_pdf = fs.retrieve_feature_values(spine_df=eval_spine, features=features,
                                          spine_timestamp_col=ts_col, join_method="cte").to_pandas()
    new = metrics(eval_pdf[label], model.predict(eval_pdf[feature_cols].astype("float64")))
    naive = metrics(eval_pdf[label], eval_pdf["UNITS_7D"])

    mv = reg.log_model(
        model,
        model_name=cfg["model_name"],
        version_name=version,
        sample_input_data=ds.read.to_snowpark_dataframe().select(feature_cols).limit(1000),
        task=task.Task.TABULAR_REGRESSION,
        target_platforms=["WAREHOUSE", "SNOWPARK_CONTAINER_SERVICES"],
        conda_dependencies=["xgboost==3.2.0"],
        options={"enable_explainability": True},
        metrics={**{f"eval_{k}_2026_10": v for k, v in new.items()}, "naive_mape_2026_10": naive["mape"],
                 "train_period": "2024-04..2026-09"},
        comment=f"再学習モデル（Task Graph / ML Job）。Dataset {cfg['dataset_name']}/{version} で学習",
    )
    ctx.set_return_value(json.dumps({"version": mv.version_name, "eval_mape": new["mape"], "eval_wape": new["wape"],
                                     "eval_bias": new["bias"], "naive_mape": naive["mape"]}))


# %% [markdown]
# ### 8.3 CHECK_QUALITY — 品質ゲート（分岐）
# **やること**: 再学習した新バージョンを、本番に出してよいかを判定し、次に実行するタスク名（`PROMOTE_MODEL` か `SKIP_PROMOTION`）を返します。
#
# **判定は 2 つ（両方を満たしたときだけ昇格）**
# 1. **現行の既定バージョンより MAPE が 10% 以上改善している**（相対改善）。現行の MAPE は、同じ評価期間（2026-10）について **Model Monitor の `MODEL_MONITOR_PERFORMANCE_METRIC`** から取ります。
# 2. **ナイーブ予測より良い**（`eval_mape < naive_mape`）。ナイーブ予測に勝てないモデルは価値がありません。
#
# **ポイント**
# - `DAGTaskBranch` は、関数が返したタスク名の**ほうだけ**を実行します（もう一方はスキップ）。
# - 前のタスクの結果は `ctx.get_predecessor_return_value("RETRAIN_MODEL")` で受け取ります。判定の詳細は `set_return_value` で残します。
# - 閾値（10%）は DAG の config（`min_rel_improvement`）で渡しています。人の承認を挟む運用も可能です。
#
# **使っている機能**: `DAGTaskBranch`、`TaskContext` — https://docs.snowflake.com/en/developer-guide/snowflake-python-api/snowflake-python-managing-tasks ／ `MODEL_MONITOR_PERFORMANCE_METRIC` — https://docs.snowflake.com/en/sql-reference/functions/model-monitor-performance-metric

# %% 品質ゲート（分岐）: ①現行の既定バージョンと同じ評価期間で比べて MAPE が一定割合以上改善、②ナイーブ予測より良い
def check_quality(session: Session) -> str:
    import json
    from snowflake.core.task.context import TaskContext

    ctx = TaskContext(session)
    cfg = ctx.get_task_graph_config()
    result = json.loads(ctx.get_predecessor_return_value("RETRAIN_MODEL"))
    # 現行の既定バージョンを調べ、その Model Monitor から同期間（2026-10）の MAPE を取得
    fqn = f"{cfg['database']}.{cfg['schema']}.{cfg['model_name']}"
    current = [r["name"] for r in session.sql(f"SHOW VERSIONS IN MODEL {fqn}").collect()
               if str(r["is_default_version"]).lower() == "true"][0]
    cur = session.sql(f"""
        SELECT METRIC_VALUE FROM TABLE({cfg['database']}.{cfg['schema']}.MODEL_MONITOR_PERFORMANCE_METRIC(
            '{cfg['database']}.{cfg['schema']}.DEMAND_MODEL_{current}_MONITOR', 'MAPE', '1 MONTH',
            '2026-10-01'::TIMESTAMP_NTZ, '2026-11-01'::TIMESTAMP_NTZ))
    """).collect()[0][0]
    cur = float(cur)
    beats_current = result["eval_mape"] <= cur * (1 - float(cfg["min_rel_improvement"]))   # 相対改善が基準以上
    beats_naive = result["eval_mape"] < result["naive_mape"]                               # ナイーブ予測より良い
    promote = beats_current and beats_naive
    ctx.set_return_value(json.dumps({"current_version": current, "current_mape": round(cur, 4), **result,
                                     "beats_current": beats_current, "beats_naive": beats_naive, "promote": promote}))
    return "PROMOTE_MODEL" if promote else "SKIP_PROMOTION"


# %% [markdown]
# ### 8.4 PROMOTE_MODEL / SKIP_PROMOTION — 昇格または見送り
# **PROMOTE_MODEL（昇格）でやること**
# 1. `ALTER MODEL ... SET DEFAULT_VERSION` で**既定バージョン**を新バージョンに切り替える。これで `MODEL(<名前>)!PREDICT` など、既定バージョンを使う推論が自動で新モデルになる。
# 2. `PRODUCTION` エイリアスを新バージョンへ移す（エイリアスは 1 つのバージョンにしか付けられない）。
# 3. Model Monitor は**モデルバージョンごとに 1 つ**なので、新バージョン用のモニターを作る。ソースは新モデルの予測ログ、ベースラインは V1 と同じ。
#
# **SKIP_PROMOTION（見送り）**: 何も変更せず、現行の既定バージョンを使い続けます。
#
# **使っている機能**: `ALTER MODEL`（既定バージョン・エイリアス） — https://docs.snowflake.com/en/sql-reference/sql/alter-model ／ `CREATE MODEL MONITOR` — https://docs.snowflake.com/en/sql-reference/sql/create-model-monitor

# %% 昇格: 既定バージョンを切り替え、production エイリアスを移し、新バージョン用のモニターを作成
def promote_model(session: Session) -> str:
    import json
    from snowflake.core.task.context import TaskContext

    ctx = TaskContext(session)
    cfg = ctx.get_task_graph_config()
    v = json.loads(ctx.get_predecessor_return_value("RETRAIN_MODEL"))["version"]
    fqn = f"{cfg['database']}.{cfg['schema']}.{cfg['model_name']}"
    schema = f"{cfg['database']}.{cfg['schema']}"
    session.sql(f"ALTER MODEL {fqn} SET DEFAULT_VERSION = '{v}'").collect()
    for row in session.sql(f"SHOW VERSIONS IN MODEL {fqn}").collect():   # エイリアスは 1 つのバージョンにのみ付けられる
        if "PRODUCTION" in str(row["aliases"]).upper():
            session.sql(f"ALTER MODEL {fqn} VERSION {row['name']} UNSET ALIAS").collect()
    session.sql(f"ALTER MODEL {fqn} VERSION {v} SET ALIAS = PRODUCTION").collect()
    # モニターはモデルバージョンごとに 1 つ → 新バージョン用のモニターを作成
    # （ソースは新モデルの予測ログ。デモでは 2026-10 の同じ特徴量に対する新モデルの予測を書き込んでから作成する）
    cols = ", ".join("p." + c for c in json.loads(cfg["feature_cols"]))
    session.sql(f"""
        CREATE OR REPLACE TABLE {schema}.DEMAND_MONITOR_SRC_{v} AS
        SELECT p.SKU_ID, p.STORE_ID, p.TARGET_WEEK, p.CATEGORY, p.REGION, {cols},
               GREATEST(MODEL({fqn}, {v})!PREDICT({cols}):output_feature_0::FLOAT, 1.0) AS PRED_UNITS,
               '{v}' AS MODEL_VERSION, p.ACTUAL_UNITS
        FROM {schema}.DEMAND_MONITOR_SRC_V1 p
        WHERE p.TARGET_WEEK >= '2026-10-01'
    """).collect()
    session.sql(f"""
        CREATE OR REPLACE MODEL MONITOR {schema}.DEMAND_MODEL_{v}_MONITOR WITH
            MODEL = {fqn} VERSION = '{v}' FUNCTION = 'predict'
            SOURCE = {schema}.DEMAND_MONITOR_SRC_{v}
            BASELINE = {schema}.DEMAND_BASELINE
            TIMESTAMP_COLUMN = TARGET_WEEK ID_COLUMNS = (SKU_ID, STORE_ID)
            PREDICTION_SCORE_COLUMNS = (PRED_UNITS) ACTUAL_SCORE_COLUMNS = (ACTUAL_UNITS)
            SEGMENT_COLUMNS = (CATEGORY, REGION)
            WAREHOUSE = {cfg['warehouse']} REFRESH_INTERVAL = '1 hour' AGGREGATION_WINDOW = '1 day'
    """).collect()
    return f"promoted {v}"


def skip_promotion(session: Session) -> str:
    return "quality gate not passed; keep current default version"


# %% [markdown]
# #### 図 8-1: 再学習パイプラインの構成
# **見ること**: 3 段の流れです。左の **RETRAIN_MODEL**（ML Job）が新バージョンを学習・登録し、**CHECK_QUALITY**（分岐）が品質ゲートを判定し、
# 通れば **PROMOTE_MODEL**、通らなければ **SKIP_PROMOTION** が実行されます。Snowsight の **Task Graph 画面**でも、同じ構成と実行状況を見られます。
#
# **使っているもの**: Plotly の注釈（`add_annotation`）で作った図 — https://plotly.com/python/text-and-annotations/

# %%

boxes = {
    "RETRAIN_MODEL": (0.0, 0.5, "<b>RETRAIN_MODEL</b><br>ML Job（CPU プール）<br>Dataset 生成 → 学習 → V2 登録", "#deebf7"),
    "CHECK_QUALITY": (1.0, 0.5, "<b>CHECK_QUALITY</b><br>品質ゲート（分岐）<br>MAPE が現行より 10% 以上改善<br>かつ ナイーブより良い", "#fff7bc"),
    "PROMOTE_MODEL": (2.0, 0.8, "<b>PROMOTE_MODEL</b><br>既定バージョンを切替<br>新バージョン用のモニターを作成", "#c7e9c0"),
    "SKIP_PROMOTION": (2.0, 0.2, "<b>SKIP_PROMOTION</b><br>昇格を見送り<br>現行バージョンを継続", "#e0e0e0"),
}
fig = go.Figure()
for name, (x, y, text, color) in boxes.items():
    fig.add_annotation(x=x, y=y, text=text, showarrow=False, bgcolor=color, bordercolor="#555555", borderwidth=1, borderpad=8,
                       font=dict(size=12))
for a, b, label in [("RETRAIN_MODEL", "CHECK_QUALITY", ""), ("CHECK_QUALITY", "PROMOTE_MODEL", "通った"), ("CHECK_QUALITY", "SKIP_PROMOTION", "通らない")]:
    (x0, y0, *_), (x1, y1, *_) = boxes[a], boxes[b]
    fig.add_annotation(x=x1 - 0.3, y=y1, ax=x0 + 0.3, ay=y0, xref="x", yref="y", axref="x", ayref="y", showarrow=True,
                       arrowhead=3, arrowwidth=2, arrowcolor="#555555", text="")
    if label:
        fig.add_annotation(x=(x0 + x1) / 2 + 0.05, y=(y0 + y1) / 2, text=label, showarrow=False, font=dict(color="#555555"))
fig.add_annotation(x=0.0, y=1.0, text="毎週月曜 9:00（JST）にスケジュール実行", showarrow=False, xanchor="left", font=dict(color="#555555"))
fig.update_xaxes(visible=False, range=[-0.5, 2.5])
fig.update_yaxes(visible=False, range=[0, 1.1])
fig.update_layout(height=340, template="plotly_white", margin=dict(t=10, b=10))
show(fig)

# %% [markdown]
# ### 8.5 Task Graph の定義
# **やること**: 上の 4 つの関数を `DAGTask` / `DAGTaskBranch` として束ね、`retrain >> check >> [promote, skip]` で依存関係を作ります。
#
# **ポイント**
# - `schedule=Cron("0 9 * * 1", "Asia/Tokyo")`: 毎週月曜 9:00（JST）に実行します。
# - `config` に渡した値（モデル名、列名、閾値、ドリフト開始週など）は、各タスクで `TaskContext.get_task_graph_config()` で読めます。コードを書き換えずに設定を変えられます。
# - `use_func_return_value=True`: 関数の `return` をタスクの戻り値として次のタスクへ渡します。
# - `stage_location`: タスクのコードを置くステージ。`packages`: タスクの実行に必要なパッケージ。
# - `DAGTaskBranch`（CHECK_QUALITY）が返す文字列で、`PROMOTE_MODEL` と `SKIP_PROMOTION` のどちらを実行するかが決まります。
# - タスクの実体は Snowflake の Task です。ウェアハウス（`WAREHOUSE`）で実行され、ML Job だけがコンピュートプールで動きます。

# %% Task Graph の定義
with DAG(
    DAG_NAME,
    schedule=Cron("0 9 * * 1", "Asia/Tokyo"),   # 毎週月曜 9:00 JST
    warehouse=WAREHOUSE,
    stage_location=DAG_STAGE,
    packages=["snowflake-snowpark-python", "snowflake-ml-python", "snowflake.core", "xgboost==3.2.0"],
    use_func_return_value=True,
    config={
        "database": DATABASE, "schema": SCHEMA, "warehouse": WAREHOUSE,
        "model_name": MODEL_NAME, "dataset_name": DATASET_NAME,
        "feature_cols": json.dumps(FEATURE_COLS), "label_col": LABEL_COL, "ts_col": TS_COL,
        "drift_start": DRIFT_START, "min_rel_improvement": "0.10",
    },
    comment="需要予測モデルの再学習パイプライン（ML Jobs + Model Registry + Model Monitor）",
) as dag:
    retrain = DAGTask("RETRAIN_MODEL", definition=retrain_model)                 # ML Job（CPU プール）
    check = DAGTaskBranch("CHECK_QUALITY", definition=check_quality, warehouse=WAREHOUSE)
    promote = DAGTask("PROMOTE_MODEL", definition=promote_model, warehouse=WAREHOUSE)
    skip = DAGTask("SKIP_PROMOTION", definition=skip_promotion, warehouse=WAREHOUSE)
    retrain >> check >> [promote, skip]

# %% [markdown]
# ### 8.6 デプロイ（スケジュール付き）
# ⚠ **副作用**: `DEPLOY_DAG = True` のとき、同名の Task Graph を置き換えます（`or_replace`）。
#
# **やること**: `DAGOperation.deploy` で Task Graph を Snowflake にデプロイします（`CreateMode.or_replace`: あれば置き換える）。
#
# **ポイント**
# - デプロイしただけでは、その場でパイプラインは**実行されません**（Snowflake にタスクが作られます）。公式のクックブックは、deploy でグラフが resume され、スケジュールが有効になると説明しています。
# - デモでは、週次スケジュールで勝手に走らないよう、デプロイの直後に**ルートタスクを `SUSPEND`** します（実行する場合は、実行が終わった後にも `SUSPEND` します）。
# - 実行設定: `DEPLOY_DAG`（デプロイする）、`RUN_RETRAIN`（このあと実行する）。この Notebook は、デプロイ → 実行 → 完了待ち → 結果の確認までを続けて行います。
#
# **使っている機能**: `DAGOperation.deploy` — https://docs.snowflake.com/en/developer-guide/snowflake-python-api/snowflake-python-managing-tasks

# %% デプロイ（スケジュール付き）
root = Root(session)
dag_op = DAGOperation(root.databases[DATABASE].schemas[SCHEMA])
if DEPLOY_DAG:
    dag_op.deploy(dag, mode=CreateMode.or_replace)
print("deployed:", list(dag_op.iter_dags(like=DAG_NAME + "%")))
if not RUN_RETRAIN:   # 実行しない（環境構築時）: 週次スケジュールで勝手に走らないようルートタスクを停止しておく
    session.sql(f"ALTER TASK {DATABASE}.{SCHEMA}.{DAG_NAME} SUSPEND").collect()
    print("deployed (schedule suspended):", DAG_NAME)

# %% [markdown]
# ### 8.7 DAG を実行する
# ⚠ **副作用**: 実行するたびに、新しいモデルバージョン（V2、V3…）が登録され、品質ゲートに合格すると既定バージョンが切り替わります。実行した後、やり直すときは `sql/90_reset_to_v1.sql` で V1 に戻します（戻さずに 2 回実行すると、V2 が既定のため、V3 は「現行より 10% 改善」を満たさず見送りになります）。
#
# **やること**: `dag_op.run(dag)` で、スケジュールを待たずに **1 回だけ**実行します（数分かかります）。
#
# **ポイント**
# - `run` は、ルートタスクを `RESUME` してから `EXECUTE TASK` を実行します。
# - 実行中は、Snowsight の Task Graph 画面で進行を見られます（Catalog » Explorer » ML_HANDSON_DB » DEMAND » Tasks » DEMAND_RETRAIN_DAG の **Graph** タブ・**Run History** タブ）。
# - すでに実行中のときは、新しく投入せずにその実行を待ちます（同時に 2 回再学習しないため）。
# - 実行するたびに新しいバージョン（V2、V3、…）が登録されます。やり直すときは `sql/90_reset_to_v1.sql` で V1 の状態に戻します。
# - RETRAIN_MODEL の ML Job は、コンピュートプール ML_HANDSON_POOL のノードを 1 つ使います（推論サービスとこの Notebook で 2 ノード、最大 3 ノード）。他の Notebook のセッションが動いていると空きがなく、ML Job が `PENDING` のまま待ちます。
#
# **使っている機能**: `DAGOperation.run` / `get_current_dag_runs` — https://docs.snowflake.com/en/developer-guide/snowflake-python-api/snowflake-python-managing-tasks ／ `EXECUTE TASK` — https://docs.snowflake.com/en/sql-reference/sql/execute-task

# %% DAG の実行（スケジュールを待たずに 1 回）
if RUN_RETRAIN:
    # 実行前の既定バージョンと、品質ゲートが比べる MAPE（同じ評価期間 2026-10 の Model Monitor の値）を控えておく
    before = [r["name"] for r in session.sql(f"SHOW VERSIONS IN MODEL {DATABASE}.{SCHEMA}.{MODEL_NAME}").collect()
              if str(r["is_default_version"]).lower() == "true"][0]
    before_mape = float(session.sql(f"""
        SELECT METRIC_VALUE FROM TABLE(MODEL_MONITOR_PERFORMANCE_METRIC(
            '{DATABASE}.{SCHEMA}.DEMAND_MODEL_{before}_MONITOR', 'MAPE', '1 MONTH',
            '2026-10-01'::TIMESTAMP_NTZ, '2026-11-01'::TIMESTAMP_NTZ))""").collect()[0][0])
    print(f"現行の既定バージョン: {before}（2026-10 の MAPE {before_mape:.3f}）")
    running = [r for r in dag_op.get_current_dag_runs(dag) if r.state == "EXECUTING"]
    if running:   # 実行中なら、その実行を待つ
        started = running[0].scheduled_time or running[0].query_start_time
        since_ms = int(started.timestamp() * 1000) if started else server_now_ms(session)
        print("already running:", DAG_NAME, "| started:", started)
    else:
        since_ms = server_now_ms(session)
        dag_op.run(dag)
        print("triggered:", DAG_NAME)

# %% [markdown]
# ### 8.8 完了を待って結果を確認する
# **やること**: 実行の完了を待ち、タスクごとの状態・所要時間・戻り値を表にします。続けて、品質ゲート（CHECK_QUALITY）の判定を、新バージョンの MAPE・実行前の既定バージョンの MAPE・ナイーブ予測の MAPE とともに表示します。
#
# **見ること**
# - **RETRAIN_MODEL**（ML Job）が新バージョンを登録し、評価期間 2026-10 の MAPE を返す。
# - **CHECK_QUALITY** が、現行の既定バージョンとナイーブ予測と比べて、昇格するかを判定する。
# - 合格なら **PROMOTE_MODEL**、不合格なら **SKIP_PROMOTION** が実行される。
#
# **ポイント**
# - 状態が変わるたびに、経過時間と各タスクの状態を表示します（例: `RETRAIN_MODEL=EXECUTING`）。完了までこのセルは終わりません。
# - 実行が終わったら、ルートタスクを `SUSPEND` して、デモ環境で週次スケジュールが動かないようにします（本番では止めずに、スケジュールで回し続けます）。
# - タスクが失敗したときはエラーで止まります。Snowsight の Run History タブでエラーを確認します（ML Job のログは `snowflake.ml.jobs.get_job(<id>).get_logs()`）。
#
# **使っている機能**: `INFORMATION_SCHEMA.TASK_HISTORY` — https://docs.snowflake.com/en/sql-reference/functions/task_history ／ `ALTER TASK ... SUSPEND` — https://docs.snowflake.com/en/sql-reference/sql/alter-task

# %% 完了を待つ（数分）→ タスクごとの結果と品質ゲートの判定
if RUN_RETRAIN:
    try:
        run = wait_task_graph(session, DAG_NAME, since_ms, end_tasks=("PROMOTE_MODEL", "SKIP_PROMOTION"), timeout=1800)
    finally:   # 週次スケジュールで勝手に走らないよう、ルートタスクを停止に戻す（実行中の回は最後まで動く）
        session.sql(f"ALTER TASK {DATABASE}.{SCHEMA}.{DAG_NAME} SUSPEND").collect()
    table(pd.DataFrame([{"タスク": r["NAME"].split("$")[-1], "状態": r["STATE"], "秒": r["SECS"],
                         "戻り値 / エラー": (r["RETURN_VALUE"] or r["ERROR_MESSAGE"] or "")[:160]}
                        for r in sorted(run, key=lambda r: str(r["QUERY_START_TIME"] or "~"))]))
    failed = [r for r in run if r["STATE"] in ("FAILED", "CANCELLED")]
    if failed:
        raise RuntimeError(f"{failed[0]['NAME']} が {failed[0]['STATE']}: {failed[0]['ERROR_MESSAGE']}")
    # RETRAIN_MODEL の戻り値（JSON）と、実行された分岐から判定をまとめる
    # （CHECK_QUALITY の戻り値は use_func_return_value=True により分岐先のタスク名になる）
    new = json.loads(next(r["RETURN_VALUE"] for r in run if r["NAME"].endswith("$RETRAIN_MODEL")))
    promoted = any(r["NAME"].endswith("$PROMOTE_MODEL") and r["STATE"] == "SUCCEEDED" for r in run)
    print(f"品質ゲート: 新 {new['version']} の MAPE {new['eval_mape']:.3f}"
          f" ／ 現行 {before} {before_mape:.3f}（合格ライン {before_mape * 0.9:.3f}） ／ ナイーブ {new['naive_mape']:.3f}")
    print(f"→ 昇格（既定バージョンを {new['version']} に切替）" if promoted else "→ 見送り（現行バージョンを継続）",
          f"| 現行より 10% 以上改善: {new['eval_mape'] <= before_mape * 0.9}、ナイーブより良い: {new['eval_mape'] < new['naive_mape']}")

# %% [markdown]
# #### 図 8-2: 品質ゲートの結果 — 再学習したモデルは基準を満たしたか
# **見ること**: 評価期間 2026-10 の MAPE を、**ナイーブ予測**、**現行の V1**、**再学習したバージョン**で比べます（小さいほど良い）。
# 赤い点線が「現行より 10% 改善」の合格ライン（V1 の MAPE × 0.9）です。再学習したバージョンがこの線より下にあり、かつナイーブ予測より小さければ昇格します。
#
# **使い方**: 前のセルで DAG の実行が終わってから描きます。DAG を実行していない状態（`RUN_RETRAIN = False`）では、**ナイーブと V1 だけ**が表示されます。
# 再学習したバージョンの MAPE は、Registry のバージョンのメトリクス `eval_mape_2026_10`（RETRAIN_MODEL が登録時に記録）から読みます。
#
# **使っているもの**: Registry の `ModelVersion.show_metrics`、Plotly `go.Bar` — https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/overview ／ https://plotly.com/python/bar-charts/

# %%
from snowflake.ml.registry import Registry

oct_row = session.sql("""
    SELECT AVG(ABS(UNITS_7D - ACTUAL_UNITS) / ACTUAL_UNITS) AS NAIVE, AVG(ABS(PRED_UNITS - ACTUAL_UNITS) / ACTUAL_UNITS) AS V1
    FROM DEMAND_MONITOR_SRC_V1 WHERE TARGET_WEEK >= '2026-10-01'
""").collect()[0]
bars = [("ナイーブ（先週と同じ）", float(oct_row["NAIVE"]), "#bdbdbd"), ("V1", float(oct_row["V1"]), "#1f77b4")]
for v in Registry(session=session).get_model(MODEL_NAME).versions():
    if v.version_name != "V1":
        m = v.show_metrics().get("eval_mape_2026_10")
        if m is not None:
            bars.append((f"{v.version_name}（再学習）", float(m), "#2ca02c"))
if len(bars) == 2:
    print("再学習のバージョンはまだありません（DAG を実行すると V2 などが加わります）")
fig = go.Figure(go.Bar(x=[b[0] for b in bars], y=[b[1] for b in bars], marker_color=[b[2] for b in bars],
                       text=[f"{b[1]:.1%}" for b in bars], textposition="outside"))
fig.add_hline(y=float(oct_row["V1"]) * 0.9, line=dict(color="red", dash="dot"),
              annotation_text="合格ライン: V1 より 10% 改善", annotation_position="top left")
fig.update_layout(title="評価期間 2026-10 の MAPE（小さいほど良い）", height=400, template="plotly_white", yaxis=dict(tickformat=".0%"))
show(fig)

# ==== STEP 09: ML Lineage ====

# %% [markdown]
# ## Step 9: ML Lineage — ソース → 特徴量 → Dataset → モデル → サービス / モニターの系譜
# 「このモデルは何から作られ、何に使われているか」を、Python・SQL・図でたどります。Step 2〜8 で作ったものが、**自動で**つながっています（Dataset を `sample_input_data` に渡す、サービスやモニターをモデルバージョンから作る、など）。
#
# | 実行の扱い | Snowsight で確認する画面 |
# |---|---|
# | Step 8 の実行後（または Step 8 を実行しない場合）に実行します | Models » DEMAND_MODEL » Lineage タブ |
#
# **参考**: ML Lineage — https://docs.snowflake.com/en/developer-guide/snowflake-ml/ml-lineage

# %% [markdown]
# ### 9.1 セッションとモデル
# **やること**: Registry から `DEMAND_MODEL` の `V1` を取り出します。ここが系譜をたどる起点です。
#
# **使っている機能**: Model Registry — https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/overview

# %%
from snowflake.ml.registry import Registry

mv = Registry(session=session).get_model(MODEL_NAME).version("V1")

# %% [markdown]
# ### 9.2 上流: このモデルは何から作られたか
# **やること**: `mv.lineage(direction="upstream")` で、モデル V1 の上流（Dataset や Experiment の run）を取得して表示します。
#
# **ポイント**: Step 4 で Dataset 由来の DataFrame を `sample_input_data` に渡したので、「Dataset → モデル」の系譜が自動で記録されています。
# `exp.log_model` を使ったので、学習時の **Experiment の run**（`v1_champion`）とも結びついています。

# %% 上流: このモデルの直接の入力（Dataset / Experiment の run）。Feature View とソーステーブルまでは 9.4 の SQL でたどる
for node in mv.lineage(direction="upstream"):
    print("upstream  :", type(node).__name__, getattr(node, "name", node))

# %% [markdown]
# ### 9.3 下流: このモデルを使っているもの
# **やること**: `mv.lineage(direction="downstream")` で、モデルを使っているもの（推論サービス、Model Monitor）を取得します。

# %% 下流: このモデルを使っているもの（サービス・モニター）
for node in mv.lineage(direction="downstream"):
    print("downstream:", type(node).__name__, getattr(node, "name", node))

# %% [markdown]
# ### 9.4 SQL: モデルから上流 3 ステップまで
# **やること**: `GET_LINEAGE` でモデル V1 の上流を、距離 3 まで表にします。
# `DISTANCE` が 1 なら直接の入力（Dataset、Experiment）、2 なら Feature View、3 ならソーステーブルです。
#
# **ポイント**: 引数は（オブジェクト名、種類、方向 `UPSTREAM` / `DOWNSTREAM`、最大距離、バージョン）です。

# %% SQL: モデルから上流 3 ステップまで
upstream = session.sql(f"""
    SELECT DISTANCE,
           SOURCE_OBJECT_DOMAIN, SOURCE_OBJECT_NAME, SOURCE_OBJECT_VERSION,
           TARGET_OBJECT_DOMAIN, TARGET_OBJECT_NAME, TARGET_OBJECT_VERSION
    FROM TABLE(SNOWFLAKE.CORE.GET_LINEAGE('{DATABASE}.{SCHEMA}.{MODEL_NAME}', 'MODEL', 'UPSTREAM', 3, 'V1'))
    ORDER BY DISTANCE
""").to_pandas()
table(upstream)

# %% [markdown]
# ### 9.5 SQL: ソーステーブルから下流（影響分析）
# **やること**: ソーステーブル `DAILY_SALES` から下流を距離 4 までたどり、影響を受ける Feature View・Dataset・モデル・サービス・モニターを一覧にします。
#
# **ポイント**: 「このテーブルの定義を変えたら、どのモデルに影響するか」を、コードを読まずに調べられます。変更前の影響分析に使います。
# （Model Monitor が内部で作る Dynamic Table は、一覧から除外しています。）

# %% SQL: ソーステーブル DAILY_SALES から下流（どの特徴量・データセット・モデルに影響するか = 影響分析）
downstream = session.sql(f"""
    SELECT DISTANCE, SOURCE_OBJECT_NAME, TARGET_OBJECT_DOMAIN, TARGET_OBJECT_NAME, TARGET_OBJECT_VERSION
    FROM TABLE(SNOWFLAKE.CORE.GET_LINEAGE('{DATABASE}.{SCHEMA}.DAILY_SALES', 'TABLE', 'DOWNSTREAM', 4))
    WHERE TARGET_OBJECT_DOMAIN IN ('FEATURE_VIEW', 'DATASET', 'MODEL', 'Service', 'MODEL MONITOR')
    ORDER BY DISTANCE, TARGET_OBJECT_NAME, TARGET_OBJECT_VERSION
""").to_pandas()
table(downstream)

# %% [markdown]
# ### 9.6 系譜を Sankey 図で見る
# **見ること**: 左から右へ、**ソーステーブル → Feature View → Dataset → モデル → サービス / モニター**の流れです。
# 太さはすべて同じ（つながりを表します）。色はオブジェクトの種類です。上流・下流の両方の `GET_LINEAGE` の結果を 1 つの図に重ねています。
# Snowsight のモデル画面の **Lineage タブ**でも、同じ系譜をグラフで見られます。
#
# **使っているもの**: Plotly `go.Sankey` — https://plotly.com/python/sankey-diagram/

# %%
def edge_frame(sql: str):
    return session.sql(sql).to_pandas()


lineage_edges = edge_frame(f"""
    SELECT SOURCE_OBJECT_DOMAIN AS SD, SOURCE_OBJECT_NAME AS SN, SOURCE_OBJECT_VERSION AS SV,
           TARGET_OBJECT_DOMAIN AS TD, TARGET_OBJECT_NAME AS TN, TARGET_OBJECT_VERSION AS TV
    FROM TABLE(SNOWFLAKE.CORE.GET_LINEAGE('{DATABASE}.{SCHEMA}.{MODEL_NAME}', 'MODEL', 'UPSTREAM', 3, 'V1'))
    UNION
    SELECT SOURCE_OBJECT_DOMAIN, SOURCE_OBJECT_NAME, SOURCE_OBJECT_VERSION,
           TARGET_OBJECT_DOMAIN, TARGET_OBJECT_NAME, TARGET_OBJECT_VERSION
    FROM TABLE(SNOWFLAKE.CORE.GET_LINEAGE('{DATABASE}.{SCHEMA}.{MODEL_NAME}', 'MODEL', 'DOWNSTREAM', 2, 'V1'))
    UNION
    SELECT SOURCE_OBJECT_DOMAIN, SOURCE_OBJECT_NAME, SOURCE_OBJECT_VERSION,
           TARGET_OBJECT_DOMAIN, TARGET_OBJECT_NAME, TARGET_OBJECT_VERSION
    FROM TABLE(SNOWFLAKE.CORE.GET_LINEAGE('{DATABASE}.{SCHEMA}.DAILY_SALES', 'TABLE', 'DOWNSTREAM', 3))
""")
lineage_edges = lineage_edges[(lineage_edges["TD"] != "DYNAMIC_TABLE") & (lineage_edges["SD"] != "EXPERIMENT")]


def node_id(d, n, v):
    return f"{d}|{n}|{v or ''}"


def node_label(d, n, v):
    return f"{n}{'/' + v if v else ''}"


nodes, labels, colors = {}, [], []
PALETTE = {"TABLE": "#7f7f7f", "FEATURE_VIEW": "#1f77b4", "DATASET": "#2ca02c", "MODEL": "#ff7f0e", "Service": "#d62728",
           "MODEL MONITOR": "#9467bd"}


def add_node(d, n, v):
    key = node_id(d, n, v)
    if key not in nodes:
        nodes[key] = len(nodes)
        labels.append(node_label(d, n, v))
        colors.append(PALETTE.get(d, "#bdbdbd"))
    return nodes[key]


src, dst = [], []
for r in lineage_edges.itertuples():
    src.append(add_node(r.SD, r.SN, r.SV))
    dst.append(add_node(r.TD, r.TN, r.TV))
fig = go.Figure(go.Sankey(
    arrangement="snap",
    node=dict(label=labels, color=colors, pad=18, thickness=16),
    link=dict(source=src, target=dst, value=[1] * len(src), color="rgba(150,150,150,0.35)"),
))
for d, c in PALETTE.items():   # 凡例の代わりに色の説明を入れる
    fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", marker=dict(size=10, color=c), name=d))
fig.update_xaxes(visible=False)   # 凡例用のダミー点が作る軸を隠す
fig.update_yaxes(visible=False)
fig.update_layout(title="ML Lineage: ソーステーブル → Feature View → Dataset → モデル → サービス / モニター", height=560,
                  template="plotly_white", legend_title_text="種類")
show(fig)

# %% [markdown]
# ## 付録: 開発者向けメモ
# - この Notebook は `src/demand_forecast.py` から `build_notebooks.py` で生成します。**直接編集せず、`.py` を編集して再生成**してください。
# - 環境構築（`setup.sh`）は、同じセルを `run_demo.py --step <ID>` で CLI から実行します。そのとき実行設定は `--run`（`RUN_RETRAIN`）、`--run-only`（`DEPLOY_DAG = False`）、`--rebuild`（`REBUILD_LOGS`）で上書きされ、CLI では環境構築用に既定が `RUN_RETRAIN = False` になります。
# - `[nb]` のセルは Notebook だけ、`[cli]` のセルは CLI だけで実行します（例: Step 5-3 の REST 呼び出し）。
