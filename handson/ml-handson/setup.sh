#!/usr/bin/env bash
# =============================================================================
# setup.sh : ハンズオン環境（Snowflake リソース一式）をゼロから構築する
#
# 使い方（handson/ml-handson で、または任意の場所からパスを指定して実行）:
#   export SNOWFLAKE_CONNECTION_NAME=<接続名>      # ~/.snowflake/connections.toml の接続名
#   bash setup.sh                  # 全部を構築する（約 15 分）。Notebook では結果の確認と再学習（Step 8）を行う
#   bash setup.sh --base           # 基盤（ロール・WH・プール・DB・合成データ）と Workspace だけ作る（約 1 分）。
#                                  # Step 2〜9 は Notebook を上から実行して自分で作る
#   bash setup.sh --suspend        # 構築後に一時停止する（課金を止める。再開は sql/97_resume.sql）
#   bash setup.sh --from 05c       # 途中で失敗したステップから再開する
#     ステップ ID: 00 01 02 03 05 05b 05c 06 07 08 09 ws suspend（suspend は --suspend を含む）
#
# 前提:
#   - 接続ユーザーが ACCOUNTADMIN を使えること（ロール・ウェアハウス・コンピュートプール・アカウント権限の作成）
#   - Python 仮想環境（Python 3.11 と requirements.txt。README の「セットアップ」を参照）。
#     handson/ml-handson/.venv があればそれを、なければ PATH 上の python を使う（PYTHON=<パス> で指定も可）
#   - Enterprise Edition 以上（ML Lineage）、Snowpark Container Services が使えるリージョン
#
# 作成するもの（すべて ML_HANDSON_ プレフィックス。削除は teardown.sh）:
#   ロール ML_HANDSON_ROLE / ウェアハウス ML_HANDSON_WH / コンピュートプール ML_HANDSON_POOL（CPU_X64_M）/
#   データベース ML_HANDSON_DB.DEMAND（合成データ、Feature Store、Dataset、Experiment、モデル V1、
#   推論サービス、推論ログ、Model Monitor、再学習 Task Graph〔スケジュールは停止状態〕、ステージ、
#   Workspace ML_HANDSON_DEMO〔Notebook・SQL・README をアップロード〕等）
#
# 何度実行しても安全（既存のオブジェクトは再利用する）。所要時間は約 15 分（推論サービスの作成が約 5 分）。
# 再学習（Step 8）は Notebook から実行するため、ここでは実行しない（デプロイして SUSPEND するだけ）。
# Step 2〜9 のコードは src/demand_forecast.py（Notebook と同じソース）で、run_demo.py --step <ID> がそのセルを実行する。
# 各ステップのログと所要時間は setup.log に記録する。
# 外部ブラウザ認証（OAuth）の待ち時間切れで失敗したステップは、1 回だけ自動で再実行する。
# =============================================================================
set -euo pipefail
SELF="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"
HERE="$(dirname "$SELF")"
cd "$HERE/src"
if [ -n "${PYTHON:-}" ]; then PY="$PYTHON"
elif [ -x "$HERE/.venv/bin/python" ]; then PY="$HERE/.venv/bin/python"
else PY=python; fi
LOG=../setup.log
SUSPEND=0
BASE=0
FROM=00
STEPS=" 00 01 02 03 05 05b 05c 06 07 08 09 ws suspend "
while [ $# -gt 0 ]; do
  case "$1" in
    --suspend) SUSPEND=1 ;;
    --base) BASE=1 ;;
    --from) FROM="${2:?--from にはステップ ID を指定}"; shift ;;
    -h|--help) sed -n '2,31p' "$SELF"; exit 0 ;;
    *) echo "unknown option: $1"; exit 2 ;;
  esac
  shift
done
[ "$FROM" = suspend ] && SUSPEND=1
case "$STEPS" in *" $FROM "*) ;; *) echo "unknown step: ${FROM}（${STEPS}）"; exit 2 ;; esac
: "${SNOWFLAKE_CONNECTION_NAME:?SNOWFLAKE_CONNECTION_NAME を指定してください（例: export SNOWFLAKE_CONNECTION_NAME=my_connection）}"
[ "$FROM" = 00 ] && : > "$LOG"
STARTED=0

# run <ステップ ID> <表示名> <コマンド...>
run() {
  local id="$1" label="$2"; shift 2
  [ "$id" = "$FROM" ] && STARTED=1
  if [ "$BASE" = 1 ]; then
    case "$id" in 00|01|ws) ;; *) return 0 ;; esac
  fi
  [ "$STARTED" = 1 ] || { echo "=== $id ${label}（スキップ）"; return 0; }
  local t0 try mark; t0=$(date +%s)
  echo "=== $id $label" | tee -a "$LOG"
  for try in 1 2; do
    mark=$(wc -l < "$LOG")
    if "$@" >> "$LOG" 2>&1; then
      echo "    OK  $(( $(date +%s) - t0 ))s" | tee -a "$LOG"
      return 0
    fi
    # 認証の待ち時間切れ（ブラウザでのログイン未完了）なら 1 回だけ再実行する（各ステップは再実行しても安全）
    if [ "$try" = 1 ] && tail -n +"$((mark + 1))" "$LOG" | grep -q "Unable to receive the OAuth message"; then
      echo "    OAuth の待ち時間切れ。ブラウザでログインしてください。再実行します" | tee -a "$LOG"
      continue
    fi
    break
  done
  tail -n +"$((mark + 1))" "$LOG" | tail -5   # このステップの最後の出力（エラー内容）
  echo "    FAILED after $(( $(date +%s) - t0 ))s — setup.log を確認し、bash setup.sh --from $id で再開" | tee -a "$LOG"
  exit 1
}

# ---------- 事前チェック ----------
"$PY" -c "import snowflake.ml, snowflake.core, xgboost, plotly, shap, nbformat" 2>/dev/null \
  || { echo "必要なパッケージがありません（snowflake-ml-python / xgboost / plotly / shap など）。README の「セットアップ」で requirements.txt をインストールしてください"; exit 1; }
echo "connection: $SNOWFLAKE_CONNECTION_NAME"

# ---------- 構築 ----------
run 00  "アカウントレベルのリソース（ロール・WH・DB・プール・権限・ステージ）" $PY run_sql.py ../sql/00_setup.sql
run 01  "合成データ"                                   $PY run_sql.py ../sql/01_data.sql
run 02  "Feature Store（Entity・Feature View・Dataset）" $PY run_demo.py --step 02
run 03  "学習・Experiments・モデル V1 登録"              $PY run_demo.py --step 03
run 05  "バッチ推論・推論ログ・ベースライン"            $PY run_demo.py --step 05
run 05b "推論サービス（Model Serving）の作成"          $PY run_demo.py --step 05b
run 05c "推論サービスの呼び出し確認（what-if）"          $PY run_demo.py --step 05c
run 06  "Explainability（Shapley 値）"                   $PY run_demo.py --step 06
run 07  "Model Monitor"                                $PY run_demo.py --step 07
run 08  "再学習 Task Graph のデプロイ（実行しない）"      $PY run_demo.py --step 08
run 09  "ML Lineage の確認"                             $PY run_demo.py --step 09
run ws  "Workspace ML_HANDSON_DEMO へアップロード"        $PY upload_workspace.py

if [ "$SUSPEND" = 1 ]; then
  run suspend "一時停止（98_suspend.sql）"              $PY run_sql.py ../sql/98_suspend.sql
fi

# ---------- 検証 ----------
echo "=== 作成されたリソース"
if [ "$BASE" = 1 ]; then
  "$PY" check_env.py 2>&1 | grep -v "^Initiating"
else
  "$PY" check_env.py --expect present 2>&1 | grep -v "^Initiating"
fi
