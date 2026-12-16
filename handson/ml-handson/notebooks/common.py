# %% [markdown]
# # 共通設定
# デモ全体で使う定数とセッション取得。Notebook（Notebooks in Workspaces）でも CLI でも同じコードで動く。

# %%
import os
import sys

# CLI（setup.sh）では図を画面に出さない。Notebook（Jupyter カーネル）のときだけ Matplotlib の既定バックエンドを使う
if "ipykernel" not in sys.modules:
    os.environ.setdefault("MPLBACKEND", "Agg")

DATABASE = "ML_HANDSON_DB"
SCHEMA = "DEMAND"
WAREHOUSE = "ML_HANDSON_WH"
ROLE = "ML_HANDSON_ROLE"
COMPUTE_POOL = "ML_HANDSON_POOL"
JOB_STAGE = f"@{DATABASE}.{SCHEMA}.ML_HANDSON_JOB_STAGE"
DAG_STAGE = f"@{DATABASE}.{SCHEMA}.ML_HANDSON_DAG_STAGE"

MODEL_NAME = "DEMAND_MODEL"
SERVICE_NAME = "ML_HANDSON_DEMAND_SVC"
MONITOR_NAME = "DEMAND_MODEL_V1_MONITOR"
DATASET_NAME = "DEMAND_TRAINING_DS"
EXPERIMENT_NAME = "DEMAND_EXPERIMENT"

# 予測の単位: SKU × 店舗 の 1 系列。予測起点（毎週月曜）から先 7 日間の需要合計（個）を予測する
KEY_COLS = ["SKU_ID", "STORE_ID"]
TS_COL = "ORIGIN_DATE"          # 予測起点。特徴量は「起点より前」の実績だけから作る
LABEL_COL = "TARGET_UNITS"      # 起点からの 7 日間の需要合計
# モデルの入力特徴量（Feature Store から取得する列）
FEATURE_COLS = [
    "CATEGORY_CODE", "REGION_CODE", "STORE_SIZE",                          # 商品・店舗プロファイル FV
    "UNITS_7D", "UNITS_PREV_7D", "UNITS_28D", "UNITS_91D",                 # 販売実績 FV（Tile 集計。起点より前の実績）
    "AVG_PRICE_28D", "PROMO_RATE_28D",
    "PLANNED_PRICE", "PRICE_INDEX", "PLANNED_PROMO",                       # 計画 FV（予測時点で既知の将来変数）
    "HOLIDAY_DAYS", "WEEK_OF_YEAR", "MONTH",
]
BASELINE_TRAIN_END = "2026-05-01"   # V1 の学習期間の終わり（以降 2026-06 までがホールドアウト = ベースライン期間）
DRIFT_START = "2026-08-03"          # 販促強化・価格改定が始まる週（合成データに仕込んだ変化）


IN_ACCOUNT = False  # Snowflake 内（Notebook / ML Job）で実行中かどうか。get_session() で設定される


def get_session():
    """Snowflake Notebook / ML Job 内ではアクティブセッションを、ローカルでは接続設定から作成する。"""
    global IN_ACCOUNT
    try:
        from snowflake.snowpark.context import get_active_session
        session = get_active_session()
        IN_ACCOUNT = True
    except Exception:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from snowpark_session import create_snowpark_session
        session = create_snowpark_session()
    session.use_role(ROLE)
    session.use_warehouse(WAREHOUSE)
    session.use_schema(f"{DATABASE}.{SCHEMA}")
    session.sql("ALTER SESSION SET TIMEZONE = 'UTC'").collect()  # Feature Store のオフライン読み取りを安定させる
    return session


def read_dataset_pandas(ds):
    """Dataset のバージョンを pandas DataFrame として読む。

    `ds.read.to_pandas()` は Container Runtime で Ray ワーカーが別接続で Snowflake の stage を読む。
    その接続には Notebook セッションの USE ROLE / USE WAREHOUSE が引き継がれないため、サービスの既定の
    ウェアハウスが未設定だと "No active warehouse selected" で失敗し、FileNotFoundError を無限に再試行する。
    `to_snowpark_dataframe().to_pandas()` はこのセッション（ウェアハウス設定済み）で読むので、設定に依存しない。
    """
    return ds.read.to_snowpark_dataframe().to_pandas()


def in_notebook() -> bool:
    """Jupyter カーネル（Notebooks in Workspaces / Code Bundle）で動いているか。CLI では False。"""
    try:
        from IPython import get_ipython
        return get_ipython() is not None
    except ImportError:
        return False


def show(fig) -> None:
    """Plotly の図を表示する。Notebook では fig.show()、CLI（setup.sh）では何もしない。"""
    if in_notebook():
        fig.show()


def table(df) -> None:
    """表を表示する。Notebook ではリッチな表（display）、CLI では print。"""
    if in_notebook():
        from IPython.display import display
        display(df)
    else:
        print(df)


def show_plt() -> None:
    """Matplotlib（shap の図）を表示する。Notebook では plt.show()、CLI では図を閉じるだけ。"""
    import matplotlib.pyplot as plt
    if in_notebook():
        plt.show()
    else:
        plt.close("all")


def table_exists(session, name: str) -> bool:
    return len(session.sql(f"SHOW TABLES LIKE '{name}' IN SCHEMA {DATABASE}.{SCHEMA}").collect()) > 0


def server_now_ms(session) -> int:
    """Snowflake 側の現在時刻（エポックミリ秒）。ローカルの時計とのずれに左右されずに実行を特定するために使う。"""
    return int(session.sql("SELECT DATE_PART(EPOCH_MILLISECOND, CURRENT_TIMESTAMP())").collect()[0][0])


def wait_task_graph(session, root: str, since_ms: int, end_tasks, timeout: int = 1200, interval: int = 20) -> list:
    """since_ms 以降に始まった Task Graph（ルートタスク root）の実行の完了を待ち、タスクごとの結果を返す。

    完了 = end_tasks のどれかが SUCCEEDED、または FAILED / CANCELLED のタスクがある。待っている間は、
    タスクの状態が変わるたびに経過時間とともに表示する。結果は INFORMATION_SCHEMA.TASK_HISTORY の行（dict）のリスト。
    https://docs.snowflake.com/en/sql-reference/functions/task_history
    """
    import time
    # ROOT_TASK_ID で、このグラフのタスクだけに絞る（関数の引数による絞り込みは RESULT_LIMIT の前に効く。
    # WHERE だけだとアカウント内の他のタスクの行で上限に達し、目的の行が落ちることがある）
    root_id = session.sql(f"SHOW TASKS LIKE '{root}' IN SCHEMA {DATABASE}.{SCHEMA}").collect()[0]["id"]
    sql = f"""
        SELECT NAME, STATE, SCHEDULED_TIME, QUERY_START_TIME,
               DATEDIFF('second', QUERY_START_TIME, COMPLETED_TIME) AS SECS,
               ERROR_MESSAGE, RETURN_VALUE, GRAPH_RUN_GROUP_ID
        FROM TABLE({DATABASE}.INFORMATION_SCHEMA.TASK_HISTORY(
            SCHEDULED_TIME_RANGE_START => DATEADD('minute', -1, TO_TIMESTAMP_LTZ({since_ms}, 3)),
            ROOT_TASK_ID => '{root_id}', RESULT_LIMIT => 1000))
        WHERE SCHEDULED_TIME <= CURRENT_TIMESTAMP()           -- 次回のスケジュール（未来の SCHEDULED 行）は除く
        ORDER BY SCHEDULED_TIME
    """
    start, last = time.time(), None
    while time.time() - start < timeout:
        rows = [r.as_dict() for r in session.sql(sql).collect()]
        if rows:
            group = rows[-1]["GRAPH_RUN_GROUP_ID"]            # いちばん新しい実行
            run = [r for r in rows if r["GRAPH_RUN_GROUP_ID"] == group]
            states = {r["NAME"].split("$")[-1]: r["STATE"] for r in run}
            if states != last:
                el = int(time.time() - start)
                print(f"[{el // 60:02d}:{el % 60:02d}] " + "  ".join(f"{k}={v}" for k, v in states.items()), flush=True)
                last = states
            if any(states.get(t) == "SUCCEEDED" for t in end_tasks) or {"FAILED", "CANCELLED"} & set(states.values()):
                return run
        time.sleep(interval)
    raise TimeoutError(f"{root} の実行が {timeout} 秒以内に終わらなかった（Snowsight の Task Graph 画面で確認）")
