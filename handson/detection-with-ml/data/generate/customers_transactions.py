"""Synthetic data generator for RAW.CUSTOMERS / RAW.TRANSACTIONS (modules 02, 03, 05, 06; module 00 only displays it). Seed 42."""

import numpy as np
import pandas as pd

SEED = 42
N_CUST = 5000
CATS = [
    "grocery",
    "restaurant",
    "travel",
    "electronics",
    "ec_digital",
    "fuel",
    "luxury",
    "other",
]
CAT_P = [0.25, 0.2, 0.05, 0.08, 0.12, 0.1, 0.02, 0.18]
START, END = pd.Timestamp("2025-11-01"), pd.Timestamp("2026-11-01")
COUNTRIES_ABROAD = ["US", "FR", "SG", "TH", "BR", "NG", "RU"]
MISSING_CB_RATE = 0.04  # Label gaps (share of fraud for which no chargeback ever arrives)
OBSERVED_RATE_PROD = (
    0.70  # Share of fraud in the PROD periods whose chargeback has arrived (delayed labels; excludes NIGHT_EC)
)
OBSERVED_RATE_NIGHT = 0.05  # Same for NIGHT_EC (new tactic, chargebacks have almost not arrived; about 48% of PROD_1 true fraud in total: 236 of 492 with seed 42)


def generate_customers(rng) -> pd.DataFrame:
    home = rng.choice(["JP", "US", "SG", "TH"], N_CUST, p=[0.9, 0.04, 0.03, 0.03])
    signup = pd.Timestamp("2018-01-01") + pd.to_timedelta(
        rng.integers(0, 2800, N_CUST), unit="D"
    )
    return pd.DataFrame(
        {
            "CUSTOMER_ID": [f"C{i:05d}" for i in range(N_CUST)],
            "HOME_COUNTRY": home,
            "SIGNUP_DATE": signup.date,
            "AGE_BAND": rng.choice(["20s", "30s", "40s", "50s", "60s+"], N_CUST),
            "SEGMENT": rng.choice(
                ["standard", "gold", "platinum"], N_CUST, p=[0.75, 0.2, 0.05]
            ),
            "AVG_AMOUNT": rng.lognormal(np.log(4000), 0.5, N_CUST).round(0),
        }
    )


def period_of(ts: pd.Series) -> pd.Series:
    out = np.select(
        [
            ts < pd.Timestamp("2026-07-01"),
            ts < pd.Timestamp("2026-08-01"),
            ts < pd.Timestamp("2026-09-01"),
        ],
        ["TRAIN", "TEST", "PROD_1"],
        "PROD_2_DRIFT",
    )
    return pd.Series(out, index=ts.index)


def generate(seed: int = SEED):
    rng = np.random.default_rng(seed)
    cust = generate_customers(rng)
    days = (END - START).days
    # Normal transactions: 5 per customer per month -> Poisson
    counts = rng.poisson(5 * days / 30.4, N_CUST)
    cidx = np.repeat(np.arange(N_CUST), counts)
    n = len(cidx)
    secs = rng.integers(0, days * 86400, n)
    # Hour-of-day weights skewed toward daytime
    hour_w = np.array(
        [
            1,
            0.5,
            0.3,
            0.3,
            0.3,
            0.6,
            1.5,
            3,
            4,
            4,
            4,
            5,
            6,
            5,
            4,
            4,
            4,
            5,
            6,
            6,
            5,
            3,
            2,
            1.5,
        ]
    )
    hour_w = hour_w / hour_w.sum()
    day = secs // 86400
    hour = rng.choice(24, n, p=hour_w)
    ts = (
        START
        + pd.to_timedelta(day, unit="D")
        + pd.to_timedelta(hour * 3600 + rng.integers(0, 3600, n), unit="s")
    )
    avg = cust.AVG_AMOUNT.values[cidx]
    amount = rng.lognormal(np.log(avg), 0.6).round(0)
    cat = rng.choice(CATS, n, p=CAT_P)
    channel = np.where(
        rng.random(n) < np.where(np.isin(cat, ["ec_digital"]), 0.95, 0.25), "ec", "pos"
    )
    home = cust.HOME_COUNTRY.values[cidx]
    abroad = rng.random(n) < 0.02
    country = np.where(abroad, rng.choice(COUNTRIES_ABROAD, n), home)
    device_new = rng.random(n) < 0.03
    # Legitimate transactions that look like fraud (to create overlap; revised 2026-10-30)
    # (1) Overseas trips: about 1.2% of legitimate transactions (probability 0.012). High amount, foreign country, new device
    trip = rng.random(n) < 0.012
    country = np.where(trip, rng.choice(COUNTRIES_ABROAD, n), country)
    amount = np.where(
        trip, (avg * np.exp(rng.uniform(np.log(1.5), np.log(15), n))).round(-2), amount
    )
    cat = np.where(
        trip, rng.choice(["travel", "luxury", "electronics", "restaurant"], n), cat
    )
    device_new = device_new | (trip & (rng.random(n) < 0.2))
    # (2) Large electronics purchases (domestic): about 0.6% of legitimate transactions (probability 0.006, among non-trips)
    big = (~trip) & (rng.random(n) < 0.006)
    amount = np.where(big, (avg * rng.uniform(4, 20, n)).round(-2), amount)
    cat = np.where(big, rng.choice(["electronics", "luxury"], n), cat)
    device_new = device_new | (big & (rng.random(n) < 0.15))
    # (3) Small late-night EC purchases (e.g. in-game purchases): about 1.5% of legitimate transactions (probability 0.015, among the rest)
    night = (~trip) & (~big) & (rng.random(n) < 0.015)
    ts = (
        pd.Series(ts)
        .where(
            ~night,
            pd.Series(ts).dt.normalize()
            + pd.to_timedelta(rng.integers(0, 5 * 3600, n), unit="s"),
        )
        .values
    )
    cat = np.where(night, "ec_digital", cat)
    channel = np.where(night, "ec", channel)
    tx = pd.DataFrame(
        {
            "CUSTOMER_ID": cust.CUSTOMER_ID.values[cidx],
            "TX_TS": ts,
            "AMOUNT": np.maximum(amount, 100),
            "MERCHANT_CATEGORY": cat,
            "CHANNEL": channel,
            "TX_COUNTRY": country,
            "DEVICE_NEW": device_new,
            "IS_FRAUD": False,
            "FRAUD_PATTERN": None,
        }
    )
    # (4) Bursts of small EC purchases: add about 1.1% of legitimate transactions as 0.01 * n / 4 bundles of 3-6 rows (mean 4.5)
    n_burst = int(0.01 * n / 4)
    bc = rng.integers(0, N_CUST, n_burst)
    bt = START + pd.to_timedelta(rng.integers(0, days * 86400, n_burst), unit="s")
    rows = []
    for c, t0 in zip(bc, bt):
        for _ in range(int(rng.integers(3, 7))):
            rows.append(
                (
                    cust.CUSTOMER_ID[c],
                    t0 + pd.Timedelta(seconds=int(rng.integers(0, 3600))),
                    float(rng.integers(100, 1501)),
                    "ec_digital",
                    "ec",
                    cust.HOME_COUNTRY[c],
                    bool(rng.random() < 0.05),
                    False,
                    None,
                )
            )
    tx = pd.concat([tx, pd.DataFrame(rows, columns=tx.columns)], ignore_index=True)
    # Inject fraud
    frauds = []
    cust_home = cust.HOME_COUNTRY.values
    target_total = int(0.0100 * n)
    drift_start = pd.Timestamp("2026-08-01")
    drift_days = (END - drift_start).days
    # Allocation: CARD_TESTING (events) + TAKEOVER before the drift, NIGHT_EC added after the drift
    n_night = int(target_total * 0.25)
    n_takeover = int((target_total - n_night) * 0.45)
    n_ct_rows = target_total - n_night - n_takeover

    def rand_ts(lo, span_days):
        return lo + pd.to_timedelta(rng.integers(0, span_days * 86400), unit="s")

    # TAKEOVER: whole period
    for _ in range(n_takeover):
        c = int(rng.integers(0, N_CUST))
        t = rand_ts(START, days)
        frauds.append(
            (
                cust.CUSTOMER_ID[c],
                t,
                round(
                    cust.AVG_AMOUNT[c]
                    * float(np.exp(rng.uniform(np.log(1.5), np.log(20)))),
                    -2,
                ),
                rng.choice(
                    ["electronics", "luxury", "travel", "other"],
                    p=[0.4, 0.25, 0.15, 0.2],
                ),
                rng.choice(["ec", "pos"], p=[0.7, 0.3]),
                (
                    rng.choice([x for x in COUNTRIES_ABROAD if x != cust_home[c]])
                    if rng.random() < 0.7
                    else cust_home[c]
                ),
                bool(rng.random() < 0.7),
                "TAKEOVER",
            )
        )
    # CARD_TESTING: short bursts of 1-8 transactions
    made = 0
    while made < n_ct_rows:
        c = int(rng.integers(0, N_CUST))
        k = int(
            rng.choice([1, 2, 3, 4, 5, 6, 8], p=[0.2, 0.2, 0.2, 0.15, 0.1, 0.1, 0.05])
        )
        t0 = rand_ts(START, days)
        for j in range(k):
            frauds.append(
                (
                    cust.CUSTOMER_ID[c],
                    t0 + pd.Timedelta(seconds=int(rng.integers(0, 3600))),
                    float(rng.integers(100, 1501)),
                    rng.choice(["ec_digital", "other"]),
                    "ec",
                    cust_home[c],
                    bool(rng.random() < 0.6),
                    "CARD_TESTING",
                )
            )
        made += k
    # NIGHT_EC: from 2026-08 (so it appears in PROD_1 as well as PROD_2_DRIFT). 1-3 mid-amount EC transactions late at night (same customer, minutes apart; mostly ec_digital)
    made = 0
    while made < n_night:
        c = int(rng.integers(0, N_CUST))
        k = int(rng.choice([1, 2, 3], p=[0.4, 0.35, 0.25]))
        t0 = rand_ts(drift_start, drift_days).normalize() + pd.Timedelta(
            seconds=int(rng.integers(1 * 3600, 5 * 3600))
        )
        dev = bool(rng.random() < 0.6)
        cat_n = rng.choice(["ec_digital", "electronics", "other"], p=[0.6, 0.25, 0.15])
        for j in range(k):
            frauds.append(
                (
                    cust.CUSTOMER_ID[c],
                    t0 + pd.Timedelta(seconds=int(j * rng.integers(60, 900))),
                    round(cust.AVG_AMOUNT[c] * rng.uniform(1.5, 5.0), -2),
                    cat_n,
                    "ec",
                    cust_home[c],
                    dev,
                    "NIGHT_EC",
                )
            )
        made += k
    fr = pd.DataFrame(
        frauds,
        columns=[
            "CUSTOMER_ID",
            "TX_TS",
            "AMOUNT",
            "MERCHANT_CATEGORY",
            "CHANNEL",
            "TX_COUNTRY",
            "DEVICE_NEW",
            "FRAUD_PATTERN",
        ],
    )
    fr["IS_FRAUD"] = True
    fr = fr[tx.columns]
    fr = fr[fr.TX_TS < END]
    tx = (
        pd.concat([tx, fr], ignore_index=True)
        .sort_values(["TX_TS", "CUSTOMER_ID"])
        .reset_index(drop=True)
    )
    tx.insert(0, "TX_ID", [f"T{i:07d}" for i in range(len(tx))])
    tx["PERIOD"] = period_of(tx.TX_TS)
    # TRUE_FRAUD = true fraud (evaluation only). IS_FRAUD = observed label (confirmed by chargeback)
    tx["TRUE_FRAUD"] = tx.IS_FRAUD.astype(bool)
    u = rng.random(len(tx))
    obs = tx.TRUE_FRAUD & (u >= MISSING_CB_RATE)  # All periods: fraud whose chargeback never arrives
    delayed = tx.PERIOD.isin(["PROD_1", "PROD_2_DRIFT"]).values
    # Production periods: chargebacks not yet arrived. NIGHT_EC (small digital goods) is noticed late and arrives late
    rate = np.where(
        tx.FRAUD_PATTERN.eq("NIGHT_EC"), OBSERVED_RATE_NIGHT, OBSERVED_RATE_PROD
    )
    obs = obs & ~(delayed & (rng.random(len(tx)) >= rate))
    tx["IS_FRAUD"] = obs.astype(bool)
    return cust, tx


if __name__ == "__main__":
    c, t = generate()
    print(len(c), len(t), t.TRUE_FRAUD.mean(), t.IS_FRAUD.mean())
    print(t.groupby("PERIOD")[["TRUE_FRAUD", "IS_FRAUD"]].mean())
    print(t.FRAUD_PATTERN.value_counts())
