#!/usr/bin/env bash
# =============================================================================
# teardown.sh : ハンズオンで作成した Snowflake リソースをすべて削除する
#
# 使い方:
#   export SNOWFLAKE_CONNECTION_NAME=<接続名>
#   bash teardown.sh          # 削除対象を表示し、確認してから削除
#   bash teardown.sh --yes    # 確認なしで削除（自動化用）
#
# 流れ: 1) 削除対象の一覧表示 → 2) 確認（DELETE と入力）→ 3) sql/99_teardown.sql を実行 → 4) 残存がないことを検証
# 削除対象: ロール ML_HANDSON_ROLE、ウェアハウス ML_HANDSON_WH、コンピュートプール ML_HANDSON_POOL、
#           データベース ML_HANDSON_DB（中のオブジェクトすべて。Workspace ML_HANDSON_DEMO を含む）。ML_HANDSON_ 以外のリソースには触れない。
# 削除は元に戻せない（ML_HANDSON_DB のモデル・Dataset・Experiment も消える）。再構築は setup.sh。
# 何度実行しても安全（IF EXISTS）。前提: 接続ユーザーが ACCOUNTADMIN を使えること。
# =============================================================================
set -euo pipefail
SELF="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"
HERE="$(dirname "$SELF")"
cd "$HERE/src"
if [ -n "${PYTHON:-}" ]; then PY="$PYTHON"
elif [ -x "$HERE/.venv/bin/python" ]; then PY="$HERE/.venv/bin/python"
else PY=python; fi
YES=0
for a in "$@"; do
  case "$a" in
    --yes|-y) YES=1 ;;
    -h|--help) sed -n '2,14p' "$SELF"; exit 0 ;;
    *) echo "unknown option: $a"; exit 2 ;;
  esac
done
: "${SNOWFLAKE_CONNECTION_NAME:?SNOWFLAKE_CONNECTION_NAME を指定してください（例: export SNOWFLAKE_CONNECTION_NAME=my_connection）}"

echo "connection: $SNOWFLAKE_CONNECTION_NAME"
echo "=== 削除対象"
"$PY" check_env.py 2>&1 | grep -v "^Initiating"

if [ "$YES" != 1 ]; then
  echo
  read -r -p "上記の ML_HANDSON_ リソースをすべて削除します。元に戻せません。続行するには DELETE と入力: " ans
  [ "$ans" = "DELETE" ] || { echo "中止しました"; exit 1; }
fi

echo "=== 削除（sql/99_teardown.sql）"
"$PY" run_sql.py ../sql/99_teardown.sql 2>&1 | grep -v "^Initiating" | grep -E "^(=== |-- OK|-- FAILED|   )" | cut -c1-140

echo "=== 削除後の確認"
"$PY" check_env.py --expect absent 2>&1 | grep -v "^Initiating"
