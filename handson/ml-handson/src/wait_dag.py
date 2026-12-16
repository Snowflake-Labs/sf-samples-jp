"""Task Graph（DEMAND_RETRAIN_DAG）の実行完了を待ち、各タスクの結果を表示する（1 セッションでポーリング）。

直近 60 分以内に始まった、いちばん新しい実行を待つ。run_demo.py --step 08（demand_forecast.py の Step 8） は実行後に自分で完了を待つので、
このスクリプトは Snowsight から手動で実行したときなどに使う。

使い方: SNOWFLAKE_CONNECTION_NAME=<接続名> python src/wait_dag.py [タイムアウト秒]
"""
import sys

from common import get_session, server_now_ms, wait_task_graph

timeout = int(sys.argv[1]) if len(sys.argv) > 1 else 1200
s = get_session()
run = wait_task_graph(s, "DEMAND_RETRAIN_DAG", server_now_ms(s) - 60 * 60 * 1000,
                      end_tasks=("PROMOTE_MODEL", "SKIP_PROMOTION"), timeout=timeout, interval=30)
for r in sorted(run, key=lambda r: str(r["QUERY_START_TIME"] or "")):
    print(f'{r["NAME"]:<35} {r["STATE"]:<10} {r["SECS"]}s  {(r["RETURN_VALUE"] or r["ERROR_MESSAGE"] or "")[:300]}')
