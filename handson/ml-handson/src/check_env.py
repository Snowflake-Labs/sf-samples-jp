"""ハンズオンで作成した Snowflake リソースの一覧と状態を表示する（setup / teardown の前後確認用）。

対象（すべて ML_HANDSON_ プレフィックス）
  アカウントレベル: ロール ML_HANDSON_ROLE、ウェアハウス ML_HANDSON_WH、コンピュートプール ML_HANDSON_POOL、
                    データベース ML_HANDSON_DB、ロールへのアカウント権限
  データベース内  : ML_HANDSON_DB.DEMAND のテーブル・Feature Store・モデル・サービス・モニター・タスク・ステージ・Workspace 等
  その他          : ML_HANDSON_POOL 上で実行された、ほかの DB にあるサービス（Notebook のジョブ記録など）

使い方:
  python src/check_env.py                  # 一覧を表示
  python src/check_env.py --expect present # 主要リソースがすべてあることを検証（なければ終了コード 1）
  python src/check_env.py --expect absent  # すべて削除済みであることを検証（残っていれば終了コード 1）
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from snowpark_session import create_snowpark_session  # noqa: E402

ROLE, WH, POOL, DB, SCHEMA = "ML_HANDSON_ROLE", "ML_HANDSON_WH", "ML_HANDSON_POOL", "ML_HANDSON_DB", "DEMAND"


def show(session, sql, cols):
    try:
        rows = session.sql(sql).collect()
    except Exception as e:  # noqa: BLE001  存在しない DB などは「なし」として扱う
        if "does not exist" in str(e) or "not authorized" in str(e):
            return []
        raise
    return [{c: r[c] for c in cols if c in r.as_dict()} for r in rows]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--expect", choices=["present", "absent"])
    args = ap.parse_args()

    s = create_snowpark_session()
    s.use_role("ACCOUNTADMIN")
    found = {}

    found["role"] = show(s, f"SHOW ROLES LIKE '{ROLE}'", ["name"])
    found["warehouse"] = show(s, f"SHOW WAREHOUSES LIKE '{WH}'", ["name", "state", "size"])
    found["compute_pool"] = show(s, f"SHOW COMPUTE POOLS LIKE '{POOL}'", ["name", "state", "instance_family", "num_services"])
    found["database"] = show(s, f"SHOW DATABASES LIKE '{DB}'", ["name", "owner"])
    found["account_grants"] = [g for g in show(s, f"SHOW GRANTS TO ROLE {ROLE}", ["privilege", "granted_on", "name"])
                               if g.get("granted_on") == "ACCOUNT"] if found["role"] else []

    objects = {}
    if found["database"]:
        for kind, sql, col in [
            ("tables / views", f"SHOW OBJECTS IN SCHEMA {DB}.{SCHEMA}", "name"),
            ("dynamic tables", f"SHOW DYNAMIC TABLES IN SCHEMA {DB}.{SCHEMA}", "name"),
            ("models", f"SHOW MODELS IN SCHEMA {DB}.{SCHEMA}", "name"),
            ("datasets", f"SHOW DATASETS IN SCHEMA {DB}.{SCHEMA}", "name"),
            ("experiments", f"SHOW EXPERIMENTS IN SCHEMA {DB}.{SCHEMA}", "name"),
            ("model monitors", f"SHOW MODEL MONITORS IN SCHEMA {DB}.{SCHEMA}", "name"),
            ("tasks", f"SHOW TASKS IN SCHEMA {DB}.{SCHEMA}", "name"),
            ("stages", f"SHOW STAGES IN SCHEMA {DB}.{SCHEMA}", "name"),
            ("image repositories", f"SHOW IMAGE REPOSITORIES IN SCHEMA {DB}.{SCHEMA}", "name"),
            ("code bundles", f"SHOW CODE BUNDLES IN SCHEMA {DB}.{SCHEMA}", "name"),
            ("workspaces", f"SHOW WORKSPACES IN SCHEMA {DB}.{SCHEMA}", "name"),
        ]:
            objects[kind] = [r[col] for r in show(s, sql, [col])]
    found["objects_in_schema"] = objects

    services = show(s, "SHOW SERVICES IN ACCOUNT",
                    ["database_name", "schema_name", "name", "status", "compute_pool", "is_job", "owner"])
    found["services_demo"] = [x for x in services if x["database_name"] == DB]
    # ML_HANDSON_POOL 上で動いたが ML_HANDSON_DB の外にあるもの（Notebook の非対話実行のジョブ記録など）
    found["services_elsewhere_on_pool"] = [x for x in services if x["compute_pool"] == POOL and x["database_name"] != DB]

    # ---------- 表示 ----------
    def line(label, items):
        print(f"  {label:<28} {items if items else '-'}")

    print("== アカウントレベル")
    line("role", [r["name"] for r in found["role"]])
    line("warehouse", [f'{r["name"]} ({r["state"]})' for r in found["warehouse"]])
    line("compute pool", [f'{r["name"]} ({r["state"]}, services={r["num_services"]})' for r in found["compute_pool"]])
    line("database", [r["name"] for r in found["database"]])
    line("account grants to role", [g["privilege"] for g in found["account_grants"]])
    print(f"== {DB}.{SCHEMA}")
    for k, v in objects.items():
        line(k, f"{len(v)}: {', '.join(v[:6])}{' ...' if len(v) > 6 else ''}" if v else None)
    print("== サービス")
    line(f"in {DB}", [f'{x["name"]} ({x["status"]})' for x in found["services_demo"]])
    line(f"on {POOL} (other DBs)", [f'{x["database_name"]}.{x["schema_name"]}.{x["name"]} ({x["status"]}, owner={x["owner"]})'
                                    for x in found["services_elsewhere_on_pool"]])

    # ---------- 検証 ----------
    if args.expect == "present":
        missing = [k for k in ("role", "warehouse", "compute_pool", "database") if not found[k]]
        missing += [k for k in ("models", "datasets", "model monitors", "tasks", "workspaces") if not objects.get(k)]
        if not any(x["name"] == "ML_HANDSON_DEMAND_SVC" for x in found["services_demo"]):
            missing.append("service ML_HANDSON_DEMAND_SVC")
        print("RESULT:", "OK（すべて作成済み）" if not missing else f"NG 不足: {missing}")
        sys.exit(1 if missing else 0)
    if args.expect == "absent":
        remaining = [k for k in ("role", "warehouse", "compute_pool", "database", "services_demo") if found[k]]
        # 他の DB に残るジョブ記録は、実行中（RUNNING / PENDING 等）でなければ課金されないため許容する
        active = [x for x in found["services_elsewhere_on_pool"] if x["status"] not in ("DONE", "FAILED", "CANCELLED")]
        if active:
            remaining.append("active services on pool")
        if found["services_elsewhere_on_pool"] and not active:
            print("NOTE: 個人用 DB に Notebook ジョブの実行記録（完了済み、所有者 SYSTEM$MANAGED）が残っている。"
                  "課金は発生せず、ユーザーが削除するものではない")
        print("RESULT:", "OK（すべて削除済み）" if not remaining else f"NG 残存: {remaining}")
        sys.exit(1 if remaining else 0)


if __name__ == "__main__":
    main()
