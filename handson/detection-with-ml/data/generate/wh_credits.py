# ruff: noqa: B023
"""Synthetic data generator for RAW.WH_DAILY_CREDITS (module 01). Seed 42."""

import numpy as np
import pandas as pd

SEED = 42
WAREHOUSES = {
    "ETL_WH": 40.0,
    "BI_WH": 25.0,
    "DS_WH": 15.0,
    "ADHOC_WH": 10.0,
    "APP_WH": 8.0,
    "DEV_WH": 5.0,
}


def generate(seed: int = SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2024-11-01", "2026-10-31", freq="D")
    n = len(dates)
    # Last 3 business days of each month
    s = pd.Series(dates, index=dates)
    bdays = s[s.dt.weekday < 5]
    month_end = set()
    for _, g in bdays.groupby([bdays.dt.year, bdays.dt.month]):
        month_end.update(g.iloc[-3:].tolist())
    is_me = np.array([d in month_end for d in dates])
    weekend = dates.weekday >= 5
    trend = 1 + 0.2 * (np.arange(n) / 365.0)
    frames = []
    for wh, base in WAREHOUSES.items():
        wk = np.where(weekend, 0.8 if wh == "ETL_WH" else 0.3, 1.0)
        me = np.where(is_me & (wh in ("BI_WH", "ETL_WH")), 1.5, 1.0)
        noise = rng.lognormal(0, 0.1, n)
        credits = base * wk * me * trend * noise
        qc = credits * 30 * rng.lognormal(0, 0.1, n)
        injected = np.zeros(n, dtype=bool)
        atype = np.array([None] * n, dtype=object)
        start = n - 183  # Second half: last 6 months
        # 9 events (5 SPIKE, 2 RUNAWAY of 3-5 days each, 2 DROP) = 15-17 injected days per series with seed 42 (13-17 in principle)
        used = set()

        def pick(length=1):
            for _ in range(200):
                i = int(rng.integers(start, n - length))
                rng_idx = set(range(i - 1, i + length + 1))
                if not (rng_idx & used):
                    used.update(range(i, i + length))
                    return i
            raise RuntimeError("no slot")

        for _ in range(5):
            i = pick()
            f = rng.uniform(3, 6)
            credits[i] *= f
            qc[i] *= rng.uniform(1.0, 2.0)
            injected[i], atype[i] = True, "SPIKE"
        for _ in range(2):
            ln = int(rng.integers(3, 6))
            i = pick(ln)
            credits[i : i + ln] *= 2.5
            qc[i : i + ln] *= 1.3
            injected[i : i + ln], atype[i : i + ln] = True, "RUNAWAY"
        for _ in range(2):
            i = pick()
            credits[i] *= 0.05
            qc[i] *= 0.05
            injected[i], atype[i] = True, "DROP"
        if wh == "DEV_WH":
            m = dates >= pd.Timestamp("2026-08-01")
            credits[m] *= 1.8
            qc[m] *= 1.8
            injected[m & ~injected] = True
            atype[m & (atype == None)] = "LEVEL_SHIFT"  # noqa: E711  element-wise comparison (None in an object array)
        frames.append(
            pd.DataFrame(
                {
                    "USAGE_DATE": dates.date,
                    "WAREHOUSE_NAME": wh,
                    "CREDITS": credits.round(4),
                    "QUERY_COUNT": np.maximum(qc, 0).round().astype(int),
                    "IS_INJECTED": injected,
                    "ANOMALY_TYPE": atype,
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


if __name__ == "__main__":
    df = generate()
    print(df.shape, df.IS_INJECTED.mean())
