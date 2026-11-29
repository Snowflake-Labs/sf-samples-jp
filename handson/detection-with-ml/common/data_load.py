"""Generate, load and validate the synthetic data (module 00).

The same functions work in a Workspace Notebook (get_active_session) and locally (key-pair authentication).
The random seed is fixed to 42, so re-running in the same environment produces the same data.
"""

import pathlib

import pandas as pd

from . import i18n

ROOT = pathlib.Path(__file__).resolve().parents[1]
DB = "DETECTION_ML_STUDY"
HANDSON_MARK = "DETECTION_ML_HANDSON"  # Marker that the admin setup (setup/01_admin_setup.sql) puts in the database comment

# Expected row counts (synthetic data with seed 42)
EXPECTED_ROWS = {
    "RAW.WH_DAILY_CREDITS": 4380,
    "RAW.CUSTOMERS": 5000,
    "RAW.TRANSACTIONS": 306826,
    "RAW.INQUIRIES": 300,
    "RAW.INQUIRIES_EN": 300,
    "RAW.INQUIRIES_NEW": 100,  # module 07 (new arrivals)
    "RAW.INQUIRIES_NEW_EN": 100,
    "RAW.INSPECTION_IMAGES": 3500,  # module 04a (TRAIN 2,000 / VAL 500 / TEST 1,000)
}


def check_environment(session) -> None:
    """Check that the admin setup has been done. If not, stop with the cause and the remedy."""
    rows = session.sql(f"SHOW DATABASES LIKE '{DB}'").collect()
    if not rows:
        raise RuntimeError(
            i18n.t(
                f"データベース {DB} が見つかりません。管理者向けの setup/01_admin_setup.sql を先に実行してください",
                f"Database {DB} was not found. Run the admin script setup/01_admin_setup.sql first",
            )
        )
    comment = rows[0]["comment"] or ""
    if HANDSON_MARK not in comment:
        raise RuntimeError(
            i18n.t(
                f"{DB} は、このハンズオンの管理者向け設定で作られたものではありません"
                f"（コメントに {HANDSON_MARK} がありません）。同名の既存データベースを壊さないため、ここで止まります。"
                "既存のデータベースが不要な場合に限り、名前を変えるか削除してから setup/01_admin_setup.sql を実行してください",
                f"{DB} was not created by this hands-on's admin setup (its comment does not contain {HANDSON_MARK}). "
                "Stopping here so that an existing database with the same name is not damaged. "
                "Only if you no longer need that database, rename or drop it and then run setup/01_admin_setup.sql",
            )
        )
    schemas = {r["name"] for r in session.sql(f"SHOW SCHEMAS IN DATABASE {DB}").collect()}
    need = {"RAW", "FEATURES", "MODELS", "RESULTS", "REVIEW", "MONITORING", "PIPELINES"}
    if need - schemas:
        missing = sorted(need - schemas)
        raise RuntimeError(
            i18n.t(
                f"スキーマが足りません: {missing}。setup/01_admin_setup.sql を実行してください",
                f"Missing schemas: {missing}. Run setup/01_admin_setup.sql",
            )
        )


def write_table(session, df: pd.DataFrame, name: str, schema: str = "RAW") -> int:
    df = df.copy()
    df.columns = [c.upper() for c in df.columns]
    session.write_pandas(
        df,
        name,
        database=DB,
        schema=schema,
        auto_create_table=True,
        overwrite=True,
        use_logical_type=True,
    )
    return len(df)


def run_sql_file(session, path) -> int:
    """Run a ;-separated SQL file statement by statement (comment lines are dropped; not for Scripting blocks)."""
    n = 0
    # Drop comment lines before splitting (a ';' inside a comment must not split a statement) and again after it
    # (a trailing comment such as ");  -- note" becomes the first line of the next chunk)
    def strip(text):
        return "\n".join(line for line in text.splitlines() if not line.strip().startswith("--")).strip()

    for chunk in strip(pathlib.Path(path).read_text()).split(";"):
        body = strip(chunk)
        if body:
            session.sql(body).collect()
            n += 1
    return n


def load_inquiries_new(session) -> dict[str, int]:
    """Write only the module 07 new arrivals: RAW.INQUIRIES_NEW (ja) and RAW.INQUIRIES_NEW_EN (en). Nothing else is touched."""
    from data.generate import inquiries

    session.use_database(DB)
    return {
        "RAW.INQUIRIES_NEW": write_table(session, inquiries.generate_new_arrivals(lang="ja"), "INQUIRIES_NEW"),
        "RAW.INQUIRIES_NEW_EN": write_table(session, inquiries.generate_new_arrivals(lang="en"), "INQUIRIES_NEW_EN"),
    }


INSPECTION_IMAGES_DDL = (
    "CREATE OR REPLACE TABLE RAW.INSPECTION_IMAGES ("
    "IMAGE_ID VARCHAR, SPLIT VARCHAR, PIXELS ARRAY, IS_DEFECT BOOLEAN, DEFECT_TYPE VARCHAR, "
    "BBOX_X NUMBER, BBOX_Y NUMBER, BBOX_W NUMBER, BBOX_H NUMBER)"
)


def load_images(session) -> dict[str, int]:
    """Write only RAW.INSPECTION_IMAGES (module 04a). Nothing else is touched. PIXELS is an ARRAY of 1,024 integers (0-255)."""
    import json

    from data.generate import inspection_images

    session.use_database(DB)
    df = inspection_images.generate()
    session.sql(INSPECTION_IMAGES_DDL).collect()
    stage = df.copy()
    stage["PIXELS"] = stage["PIXELS"].map(json.dumps)  # written as JSON text and parsed to ARRAY in SQL below
    write_table(session, stage, "INSPECTION_IMAGES_STAGE")
    session.sql(
        f"INSERT INTO {DB}.RAW.INSPECTION_IMAGES SELECT IMAGE_ID, SPLIT, PARSE_JSON(PIXELS), IS_DEFECT, DEFECT_TYPE, "
        f"BBOX_X, BBOX_Y, BBOX_W, BBOX_H FROM {DB}.RAW.INSPECTION_IMAGES_STAGE"
    ).collect()
    session.sql(f"DROP TABLE IF EXISTS {DB}.RAW.INSPECTION_IMAGES_STAGE").collect()
    return {"RAW.INSPECTION_IMAGES": session.table(f"{DB}.RAW.INSPECTION_IMAGES").count()}


def load_all(session, tx_only: bool = False) -> dict[str, int]:
    """Write the synthetic data to RAW, build FEATURES, and create the results / review / monitoring tables.

    The inquiries are written in both languages: RAW.INQUIRIES (Japanese) and RAW.INQUIRIES_EN (English).

    tx_only=True: rebuild only CUSTOMERS / TRANSACTIONS and FEATURES.TX_FEATURES.
    Note: tx_only=False recreates the RESULTS / REVIEW / MONITORING tables, which erases the results of other modules.
    """
    from data.generate import customers_transactions, inquiries, wh_credits

    session.use_database(DB)
    counts = {}
    if not tx_only:
        counts["RAW.WH_DAILY_CREDITS"] = write_table(session, wh_credits.generate(), "WH_DAILY_CREDITS")
    cust, tx = customers_transactions.generate()
    counts["RAW.CUSTOMERS"] = write_table(session, cust, "CUSTOMERS")
    counts["RAW.TRANSACTIONS"] = write_table(session, tx, "TRANSACTIONS")
    run_sql_file(session, ROOT / "setup" / "03_features.sql")
    counts["FEATURES.TX_FEATURES"] = session.table(f"{DB}.FEATURES.TX_FEATURES").count()
    if not tx_only:
        counts["RAW.INQUIRIES"] = write_table(session, inquiries.generate(lang="ja"), "INQUIRIES")
        counts["RAW.INQUIRIES_EN"] = write_table(session, inquiries.generate(lang="en"), "INQUIRIES_EN")
        counts.update(load_inquiries_new(session))
        counts.update(load_images(session))
        run_sql_file(session, ROOT / "setup" / "02_tables.sql")
    return counts


def validate(session) -> pd.DataFrame:
    """Validate the loaded data. Raises AssertionError on any mismatch; returns the result table (item, value, expected)."""
    rows = []

    def check(item, value, ok, expected):
        rows.append(
            {
                i18n.t("項目", "Item"): item,
                i18n.t("値", "Value"): value,
                i18n.t("期待", "Expected"): expected,
                "OK": bool(ok),
            }
        )

    for tbl, n in EXPECTED_ROWS.items():
        got = session.sql(f"SELECT COUNT(*) FROM {DB}.{tbl}").collect()[0][0]
        check(i18n.t(f"{tbl} の行数", f"Row count of {tbl}"), got, got == n, n)
    feat = session.sql(f"SELECT COUNT(*) FROM {DB}.FEATURES.TX_FEATURES").collect()[0][0]
    check(
        i18n.t("FEATURES.TX_FEATURES の行数", "Row count of FEATURES.TX_FEATURES"),
        feat,
        feat == EXPECTED_ROWS["RAW.TRANSACTIONS"],
        EXPECTED_ROWS["RAW.TRANSACTIONS"],
    )

    per = session.sql(
        f"SELECT PERIOD, COUNT(*) N, SUM(IFF(TRUE_FRAUD,1,0)) F, SUM(IFF(IS_FRAUD,1,0)) O "
        f"FROM {DB}.RAW.TRANSACTIONS GROUP BY PERIOD"
    ).to_pandas().set_index("PERIOD")
    check(
        i18n.t("期間の種類", "Period values"),
        sorted(per.index),
        sorted(per.index) == ["PROD_1", "PROD_2_DRIFT", "TEST", "TRAIN"],
        "TRAIN/TEST/PROD_1/PROD_2_DRIFT",
    )
    rate = per.F.sum() / per.N.sum()
    check(
        i18n.t("真の不正の比率", "Share of true fraud"),
        round(float(rate), 4),
        0.005 < rate < 0.02,
        i18n.t("0.5%〜2%（不均衡）", "0.5%-2% (imbalanced)"),
    )
    check(
        i18n.t("観測された不正は真の不正より少ない", "Observed fraud is fewer than true fraud"),
        int(per.O.sum()),
        per.O.sum() < per.F.sum(),
        i18n.t("観測 < 真（ラベルの欠落・遅延）", "observed < true (missing / delayed labels)"),
    )
    leak = session.sql(
        f"SELECT COUNT(*) FROM {DB}.RAW.TRANSACTIONS WHERE IS_FRAUD AND NOT TRUE_FRAUD"
    ).collect()[0][0]
    check(i18n.t("正常を不正とする誤ラベル", "Legitimate transactions labeled as fraud"), leak, leak == 0, 0)
    nulls = session.sql(
        f"SELECT SUM(IFF(LOG_AMOUNT IS NULL OR AMOUNT_RATIO IS NULL OR CNT_1H IS NULL OR PERIOD IS NULL,1,0)) "
        f"FROM {DB}.FEATURES.TX_FEATURES"
    ).collect()[0][0]
    check(i18n.t("特徴量の欠損", "Missing feature values"), nulls, nulls == 0, 0)
    viol = session.sql(f"SELECT AVG(IFF(IS_VIOLATION,1,0)) FROM {DB}.RAW.INQUIRIES").collect()[0][0]
    check(
        i18n.t("問い合わせ文の違反の比率", "Violation ratio of inquiries (ja)"),
        round(float(viol), 3),
        0.2 < float(viol) < 0.4,
        i18n.t("20%〜40%", "20%-40%"),
    )
    viol_en = session.sql(f"SELECT AVG(IFF(IS_VIOLATION,1,0)) FROM {DB}.RAW.INQUIRIES_EN").collect()[0][0]
    check(
        i18n.t("問い合わせ文（英語）の違反の比率", "Violation ratio of inquiries (en)"),
        round(float(viol_en), 3),
        0.2 < float(viol_en) < 0.4,
        i18n.t("20%〜40%", "20%-40%"),
    )
    # The two languages must stay row-aligned: same INQUIRY_ID -> same TRUE_CATEGORY (and the same set of IDs)
    mismatch = session.sql(
        f"SELECT COUNT(*) FROM {DB}.RAW.INQUIRIES a FULL OUTER JOIN {DB}.RAW.INQUIRIES_EN b USING (INQUIRY_ID) "
        "WHERE a.TRUE_CATEGORY IS NULL OR b.TRUE_CATEGORY IS NULL OR a.TRUE_CATEGORY <> b.TRUE_CATEGORY"
    ).collect()[0][0]
    check(
        i18n.t(
            "日本語版と英語版で TRUE_CATEGORY が異なる INQUIRY_ID",
            "INQUIRY_IDs whose TRUE_CATEGORY differs between ja and en",
        ),
        mismatch,
        mismatch == 0,
        0,
    )
    inj = session.sql(
        f"SELECT COUNT_IF(IS_INJECTED) FROM {DB}.RAW.WH_DAILY_CREDITS"
    ).collect()[0][0]
    check(
        i18n.t("注入した異常の件数", "Number of injected anomalies"),
        inj,
        inj > 0,
        i18n.t("> 0（評価用ラベル）", "> 0 (evaluation labels)"),
    )

    # Module 07 new arrivals: violation ratio and ja/en alignment (same INQUIRY_ID -> same category and pool)
    for tbl in ("INQUIRIES_NEW", "INQUIRIES_NEW_EN"):
        v = session.sql(f"SELECT AVG(IFF(IS_VIOLATION,1,0)) FROM {DB}.RAW.{tbl}").collect()[0][0]
        check(
            i18n.t(f"{tbl} の違反の比率", f"Violation ratio of {tbl}"),
            round(float(v), 3),
            0.3 < float(v) < 0.5,
            i18n.t("30%〜50%", "30%-50%"),
        )
        pools = {r[0]: r[1] for r in session.sql(f"SELECT POOL, COUNT(*) FROM {DB}.RAW.{tbl} GROUP BY POOL").collect()}
        check(
            i18n.t(f"{tbl} の REVIEW_POOL / HOLDOUT_POOL の件数", f"{tbl}: rows in REVIEW_POOL / HOLDOUT_POOL"),
            f"{pools.get('REVIEW_POOL', 0)} / {pools.get('HOLDOUT_POOL', 0)}",
            pools.get("REVIEW_POOL") == 60 and pools.get("HOLDOUT_POOL") == 40,
            "60 / 40",
        )
    mismatch_new = session.sql(
        f"SELECT COUNT(*) FROM {DB}.RAW.INQUIRIES_NEW a FULL OUTER JOIN {DB}.RAW.INQUIRIES_NEW_EN b USING (INQUIRY_ID) "
        "WHERE a.TRUE_CATEGORY IS NULL OR b.TRUE_CATEGORY IS NULL OR a.TRUE_CATEGORY <> b.TRUE_CATEGORY OR a.POOL <> b.POOL"
    ).collect()[0][0]
    check(
        i18n.t(
            "日本語版と英語版で TRUE_CATEGORY / POOL が異なる新着の INQUIRY_ID",
            "New-arrival INQUIRY_IDs whose TRUE_CATEGORY / POOL differs between ja and en",
        ),
        mismatch_new,
        mismatch_new == 0,
        0,
    )

    # Module 04a inspection images: split sizes, defect shares, pixel range, boxes inside the image, LIGHTING is not a defect
    img = session.sql(
        "SELECT SPLIT, COUNT(*) N, COUNT_IF(IS_DEFECT) D, COUNT_IF(DEFECT_TYPE = 'LIGHTING') L, "
        "COUNT_IF(IS_DEFECT AND DEFECT_TYPE = 'LIGHTING') LD, "
        "COUNT_IF(ARRAY_SIZE(PIXELS) <> 1024) BAD_LEN, "
        "COUNT_IF(IS_DEFECT AND (BBOX_X < 0 OR BBOX_Y < 0 OR BBOX_X + BBOX_W > 32 OR BBOX_Y + BBOX_H > 32)) BAD_BOX, "
        "COUNT_IF(NOT IS_DEFECT AND BBOX_X IS NOT NULL) BOX_ON_NORMAL, "
        "MIN(ARRAY_MIN(PIXELS)::INT) PMIN, MAX(ARRAY_MAX(PIXELS)::INT) PMAX "
        f"FROM {DB}.RAW.INSPECTION_IMAGES GROUP BY SPLIT"
    ).to_pandas().set_index("SPLIT")
    if {"TRAIN", "VAL", "TEST"} - set(img.index):
        check(i18n.t("画像の期間", "Image splits"), sorted(img.index), False, "TRAIN / VAL / TEST")
    else:
        check(
            i18n.t("画像の期間ごとの件数", "Images per split"),
            {s: int(img.N[s]) for s in sorted(img.index)},
            {s: int(img.N[s]) for s in img.index} == {"TRAIN": 2000, "VAL": 500, "TEST": 1000},
            "TRAIN 2000 / VAL 500 / TEST 1000",
        )
        check(
            i18n.t("画像の不良の比率（TRAIN / TEST）", "Defect share of images (TRAIN / TEST)"),
            (round(img.D["TRAIN"] / img.N["TRAIN"], 3), round(img.D["TEST"] / img.N["TEST"], 3)),
            img.D["TRAIN"] / img.N["TRAIN"] == 0.01 and img.D["TEST"] / img.N["TEST"] == 0.1,
            "(0.01, 0.1)",
        )
        check(
            i18n.t("LIGHTING が不良になっている画像 / TEST の LIGHTING 件数", "LIGHTING images marked defective / LIGHTING in TEST"),
            (int(img.LD.sum()), int(img.L["TEST"])),
            img.LD.sum() == 0 and img.L["TEST"] > 0,
            i18n.t("(0, > 0)", "(0, > 0)"),
        )
        check(
            i18n.t("画素数・範囲・枠の異常", "Pixel count / range / box problems"),
            (int(img.BAD_LEN.sum()), int(img.PMIN.min()), int(img.PMAX.max()), int(img.BAD_BOX.sum() + img.BOX_ON_NORMAL.sum())),
            img.BAD_LEN.sum() == 0 and img.PMIN.min() >= 0 and img.PMAX.max() <= 255 and img.BAD_BOX.sum() + img.BOX_ON_NORMAL.sum() == 0,
            "(0, >= 0, <= 255, 0)",
        )

    out = pd.DataFrame(rows)
    bad = out[~out.OK]
    assert bad.empty, i18n.t(
        f"検証に失敗した項目があります:\n{bad.to_string(index=False)}",
        f"Some checks failed:\n{bad.to_string(index=False)}",
    )
    return out
