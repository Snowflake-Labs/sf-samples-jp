"""Anomaly scoring of warehouse usage with LOF (Local Outlier Factor), for ML Jobs.

For each warehouse, fit LOF on [credits, query_count, weekend flag] over the training period (before --train-end);
the first two are divided by their training-period means. Then score the detection period (from --train-end on)
with novelty=True and write the result to the output table.
Example: python lof.py --input RAW.WH_DAILY_CREDITS --output RESULTS.WH_LOF_SCORES
"""

import argparse
import re
import time

import numpy as np
import pandas as pd
from sklearn.neighbors import LocalOutlierFactor

SEED = 42
DB = "DETECTION_ML_STUDY"


def get_session():
    from snowflake.snowpark import Session

    try:  # Inside an ML Job / Workspace, use the active session
        from snowflake.snowpark.context import get_active_session

        return get_active_session()
    except Exception:  # noqa: BLE001, S110  No active session (local run): fall through to the next option
        pass
    try:  # Local run from the repository: key-pair authentication (the keychain is not used)
        import os
        import sys

        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))  # repo root (jobs/ -> ..)
        from common.session import local_connection_config
    except ImportError:  # submitted without the repository (flat file / directory): use the container's login options
        from snowflake.ml.utils.connection_params import SnowflakeLoginOptions

        return Session.builder.configs(SnowflakeLoginOptions()).create()
    return Session.builder.configs(local_connection_config()).create()


def split_table_name(name: str) -> tuple[str, str, str]:
    """(database, schema, table) from SCHEMA.TABLE or DB.SCHEMA.TABLE. The parts go into SQL, so only identifiers are accepted."""
    parts = name.split(".")
    if len(parts) not in (2, 3) or not all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$]*", p) for p in parts):
        raise ValueError(f"table name must be SCHEMA.TABLE or DB.SCHEMA.TABLE (identifiers only): {name!r}")
    return (DB, *parts) if len(parts) == 2 else tuple(parts)


def features(df: pd.DataFrame, ref: pd.DataFrame) -> np.ndarray:
    dow = pd.to_datetime(df["USAGE_DATE"]).dt.dayofweek.to_numpy()
    return np.c_[
        df["CREDITS"] / ref["CREDITS"].mean(),
        df["QUERY_COUNT"] / ref["QUERY_COUNT"].mean(),
        (dow >= 5).astype(float),  # weekend flag
    ]


def score(df: pd.DataFrame, train_end: str, n_neighbors: int, contamination: float) -> pd.DataFrame:
    df = df.copy()
    df["USAGE_DATE"] = pd.to_datetime(df["USAGE_DATE"])
    out = []
    for wh, g in df.groupby("WAREHOUSE_NAME"):
        tr = g[g.USAGE_DATE < train_end]
        te = g[g.USAGE_DATE >= train_end].copy()
        lof = LocalOutlierFactor(
            n_neighbors=n_neighbors, contamination=contamination, novelty=True
        ).fit(features(tr, tr))
        x = features(te, tr)
        te["LOF_SCORE"] = -lof.score_samples(x)  # larger means more anomalous
        te["IS_LOF_ANOMALY"] = lof.predict(x) == -1
        out.append(te[["WAREHOUSE_NAME", "USAGE_DATE", "LOF_SCORE", "IS_LOF_ANOMALY"]])
    res = pd.concat(out, ignore_index=True)
    res["USAGE_DATE"] = res["USAGE_DATE"].dt.date
    return res


def main(argv=None, session=None):
    """Passing argv / session lets the notebook process run the same logic in-process (RUN_MODE=LIGHT)."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="RAW.WH_DAILY_CREDITS")
    ap.add_argument("--output", default="RESULTS.WH_LOF_SCORES")
    ap.add_argument("--train-end", default="2026-05-01")
    ap.add_argument("--n-neighbors", type=int, default=20)
    ap.add_argument("--contamination", type=float, default=0.05)
    a = ap.parse_args(argv)
    split_table_name(a.input)
    out_db, out_schema, out_table = split_table_name(a.output)
    t0 = time.time()
    session = session or get_session()
    session.use_database(DB)
    src = session.table(a.input).to_pandas()
    print(f"loaded {len(src)} rows from {a.input}", flush=True)
    res = score(src, a.train_end, a.n_neighbors, a.contamination)
    session.write_pandas(
        res,
        out_table,
        schema=out_schema,
        database=out_db,
        auto_create_table=True,
        overwrite=True,
        use_logical_type=True,
    )
    print(
        f"wrote {len(res)} rows to {a.output}; flagged={int(res.IS_LOF_ANOMALY.sum())}; "
        f"elapsed={time.time() - t0:.1f}s",
        flush=True,
    )


if __name__ == "__main__":
    main()
