"""Feature Store (Entity CUSTOMER, two externally managed Feature Views, point-in-time training data generation)."""

from snowflake.ml.feature_store import CreationMode, Entity, FeatureStore, FeatureView

from . import i18n

DB = "DETECTION_ML_STUDY"
SPINE_COLS = "TX_ID, CUSTOMER_ID, TX_TS, PERIOD, IS_FRAUD, TRUE_FRAUD"

BASE_VIEW_SQL = f"""
CREATE OR REPLACE VIEW {DB}.FEATURES.V_TX_BASE AS
SELECT t.CUSTOMER_ID, t.TX_TS,
  LN(t.AMOUNT) AS LOG_AMOUNT, t.AMOUNT / c.AVG_AMOUNT AS AMOUNT_RATIO,
  HOUR(t.TX_TS) AS HOUR, (HOUR(t.TX_TS) BETWEEN 0 AND 5) AS IS_NIGHT,
  (t.TX_COUNTRY <> c.HOME_COUNTRY) AS IS_FOREIGN, t.DEVICE_NEW,
  (t.CHANNEL = 'ec') AS CHANNEL_EC,
  (t.MERCHANT_CATEGORY = 'grocery') AS CAT_GROCERY, (t.MERCHANT_CATEGORY = 'restaurant') AS CAT_RESTAURANT,
  (t.MERCHANT_CATEGORY = 'travel') AS CAT_TRAVEL, (t.MERCHANT_CATEGORY = 'electronics') AS CAT_ELECTRONICS,
  (t.MERCHANT_CATEGORY = 'ec_digital') AS CAT_EC_DIGITAL, (t.MERCHANT_CATEGORY = 'fuel') AS CAT_FUEL,
  (t.MERCHANT_CATEGORY = 'luxury') AS CAT_LUXURY, (t.MERCHANT_CATEGORY = 'other') AS CAT_OTHER,
  DATEDIFF('day', c.SIGNUP_DATE, t.TX_TS) AS DAYS_SINCE_SIGNUP
FROM {DB}.RAW.TRANSACTIONS t JOIN {DB}.RAW.CUSTOMERS c USING (CUSTOMER_ID)"""

AGG_VIEW_SQL = f"""
CREATE OR REPLACE VIEW {DB}.FEATURES.V_CUSTOMER_AGG AS
SELECT CUSTOMER_ID, TX_TS,
  COUNT(*) OVER (PARTITION BY CUSTOMER_ID ORDER BY TX_TS
    RANGE BETWEEN INTERVAL '1 hour' PRECEDING AND INTERVAL '1 second' PRECEDING) AS CNT_1H,
  COUNT(*) OVER (PARTITION BY CUSTOMER_ID ORDER BY TX_TS
    RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 second' PRECEDING) AS CNT_24H,
  COALESCE(SUM(AMOUNT) OVER (PARTITION BY CUSTOMER_ID ORDER BY TX_TS
    RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 second' PRECEDING), 0) AS SUM_24H,
  COUNT(*) OVER (PARTITION BY CUSTOMER_ID ORDER BY TX_TS
    RANGE BETWEEN INTERVAL '7 days' PRECEDING AND INTERVAL '1 second' PRECEDING) AS CNT_7D
FROM {DB}.RAW.TRANSACTIONS"""


def get_fs(session, create=True):
    return FeatureStore(
        session,
        DB,
        "FEATURES",
        "DETECTION_ML_WH",
        creation_mode=CreationMode.CREATE_IF_NOT_EXIST
        if create
        else CreationMode.FAIL_IF_NOT_EXIST,
    )


def register_all(session, version="V1"):
    """Register the Entity and the two externally managed FVs (views). Safe to re-run."""
    fs = get_fs(session)
    session.sql(BASE_VIEW_SQL).collect()
    session.sql(AGG_VIEW_SQL).collect()
    ent = Entity("CUSTOMER", ["CUSTOMER_ID"], desc=i18n.t("カード会員（取引の主体）", "Card member (the party making transactions)"))
    fs.register_entity(ent)
    base = FeatureView(
        "TX_BASE_FV",
        [ent],
        feature_df=session.table(f"{DB}.FEATURES.V_TX_BASE"),
        timestamp_col="TX_TS",
        desc=i18n.t(
            "取引ごとの基本特徴量（金額・時間帯・海外・カテゴリなど）",
            "Basic per-transaction features (amount, time of day, foreign, category, etc.)",
        ),
    )
    agg = FeatureView(
        "CUSTOMER_AGG_FV",
        [ent],
        feature_df=session.table(f"{DB}.FEATURES.V_CUSTOMER_AGG"),
        timestamp_col="TX_TS",
        desc=i18n.t(
            "顧客ごとの直近1時間・24時間・7日間の利用回数と金額（現在の取引は含めない）",
            "Per-customer transaction counts and amounts over the last 1 hour, 24 hours, and 7 days "
            "(the current transaction is excluded)",
        ),
    )
    base = fs.register_feature_view(base, version, overwrite=True)
    agg = fs.register_feature_view(agg, version, overwrite=True)
    return fs, base, agg


def training_set(session, fs, base, agg, where="PERIOD IN ('TRAIN','PROD_1')"):
    # The features are keyed by (CUSTOMER_ID, TX_TS) and joined as of the spine timestamp. In the seed-42 data only 2 pairs
    # (4 rows) share the same customer and timestamp, both inside one period, so a row can get the features of its twin
    # (checked 2026-12-01); no pair spans two periods. A transaction-id key would remove the ambiguity but is not a
    # Feature Store entity pattern that this module teaches.
    spine = session.sql(f"SELECT {SPINE_COLS} FROM {DB}.RAW.TRANSACTIONS WHERE {where}")
    return fs.generate_training_set(
        spine,
        [base, agg],
        spine_timestamp_col="TX_TS",
        include_feature_view_timestamp_col=False,
    )
