"""デモ（demand_forecast.py）を CLI で実行する。Notebook と同じセルを、選んだ Step だけ実行する。

使い方（src で）:
  python run_demo.py --list                     # Step の一覧
  python run_demo.py --step 02                  # Step 2 のセルを実行
  python run_demo.py --step 02,03,05            # 複数（ファイル内の順に実行）
  python run_demo.py --step 08 --run            # Step 8 で再学習 DAG も実行する（既定はデプロイのみ）
  python run_demo.py --step 08 --run-only       # 再デプロイせずに実行だけする
  python run_demo.py --step 05 --rebuild        # 予測ログ・ベースラインを作り直す

共通のセル・[setup]・[config] は、選んだ Step に関係なく毎回実行する。[nb] は実行しない。
[config] の値は、Notebook では書かれたとおり、CLI ではこのランナーが次のとおり上書きする。
  RUN_RETRAIN = --run または --run-only のとき True / DEPLOY_DAG = --run-only のとき False / REBUILD_LOGS = --rebuild のとき True
"""
import argparse
import os
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)

import notebook_cells  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--step", help="実行する Step の ID（カンマ区切り）")
    ap.add_argument("--list", action="store_true", help="Step の一覧を表示")
    ap.add_argument("--run", action="store_true", help="Step 8: 再学習 DAG を実行する")
    ap.add_argument("--run-only", action="store_true", help="Step 8: 再デプロイせずに実行する")
    ap.add_argument("--rebuild", action="store_true", help="Step 5: 予測ログ・ベースラインを作り直す")
    args = ap.parse_args()

    cells, titles = notebook_cells.parse()
    ids = notebook_cells.step_ids(cells)
    if args.list or not args.step:
        for i in ids:
            print(f"{i:>4}  {titles[i]}")
        return 0
    selected = [s.strip() for s in args.step.split(",") if s.strip()]
    bad = [s for s in selected if s not in ids]
    if bad:
        print(f"unknown step: {bad}（{ids}）")
        return 2

    overrides = {
        "RUN_RETRAIN": bool(args.run or args.run_only),
        "DEPLOY_DAG": not args.run_only,
        "REBUILD_LOGS": bool(args.rebuild),
    }
    g = {"__name__": "__main__", "__file__": os.path.join(HERE, "demand_forecast.py")}
    todo = notebook_cells.cli_cells(cells, selected)
    t0 = time.time()
    for c in todo:
        label = f"STEP {c.step or '共通'} cell {c.index} (line {c.line}){' ' + c.heading if c.heading else ''}"
        try:
            exec(compile("\n" * (c.line - 1) + c.text, f"demand_forecast.py[{c.step or 'common'}]", "exec"), g)
        except SystemExit:
            raise
        except Exception:
            print(f"\n!! FAILED: {label}", file=sys.stderr)
            traceback.print_exc()
            return 1
        if "config" in c.tags:
            g.update(overrides)
    print(f"\n-- done: steps {selected} ({len(todo)} cells, {time.time() - t0:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
