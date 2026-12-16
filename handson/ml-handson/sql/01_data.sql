-- =============================================================================
-- 01_data.sql : 合成データ生成（サプライチェーン需要予測ハンズオン）
--
-- 架空の小売チェーン: 100 SKU × 20 店舗 = 2,000 系列、日次の販売実績 2024-01-01 〜 2026-11-01（約 207 万行）。
-- 乱数は HASH から作るため、何度実行しても同じデータになる（再現性）。
--
-- テーブル
--   PRODUCTS          : 商品マスタ（SKU、カテゴリ、基準価格、基準需要）
--   STORES            : 店舗マスタ（地域、規模）
--   PRICE_PROMO_PLAN  : 週次（月曜始まり）の計画価格・販促・祝日日数。**予測時点で既知の将来変数**
--   DAILY_SALES       : 日次の販売実績（UNITS、実績価格、販促フラグ）
--   DEMAND_LABELS     : 学習・評価用のスパイン。予測起点（毎週月曜）ごとの「翌 7 日間の需要合計」
--
-- ドリフトの仕込み（2026-08-03 の週〜、BEVERAGE / SNACK カテゴリ）
--   - データドリフト : 販促の頻度が 8% → 35% に増加、価格改定（+8%）
--   - コンセプトドリフト : 販促の効き（需要の押し上げ）が 1.4 倍 → 2.8 倍に、需要水準も +18%
--     （学習済みモデルは「販促で 1.4 倍」と学習しているため、過小予測になり誤差が拡大する）
-- =============================================================================
USE ROLE ML_HANDSON_ROLE;
USE WAREHOUSE ML_HANDSON_WH;
USE SCHEMA ML_HANDSON_DB.DEMAND;

-- 0〜1 の決定的な一様乱数（キーと用途ラベルから生成）
CREATE OR REPLACE FUNCTION U01(K VARCHAR, TAG VARCHAR)
RETURNS FLOAT
AS '(MOD(ABS(HASH(K, TAG)), 1000000) / 1000000.0)::FLOAT';

-- 標準正規乱数（Box-Muller 法）
CREATE OR REPLACE FUNCTION NORM01(K VARCHAR, TAG VARCHAR)
RETURNS FLOAT
AS 'SQRT(-2 * LN(U01(K, TAG || ''_a'') + 1e-9)) * COS(2 * PI() * U01(K, TAG || ''_b''))';

-- 祝日・大型連休（年末年始、ゴールデンウィーク、お盆）なら 1
CREATE OR REPLACE FUNCTION IS_HOLIDAY(D DATE)
RETURNS INT
AS 'IFF((MONTH(D) = 12 AND DAY(D) >= 28) OR (MONTH(D) = 1 AND DAY(D) <= 3)
        OR (MONTH(D) = 4 AND DAY(D) >= 29) OR (MONTH(D) = 5 AND DAY(D) <= 5)
        OR (MONTH(D) = 8 AND DAY(D) BETWEEN 13 AND 16), 1, 0)';

-- ---------- 商品マスタ（100 SKU、5 カテゴリ × 20） ----------
CREATE OR REPLACE TABLE PRODUCTS AS
WITH base AS (
    SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) AS N FROM TABLE(GENERATOR(ROWCOUNT => 100))
)
SELECT
    'S' || LPAD(N, 3, '0')                                                      AS SKU_ID,
    CASE MOD(N - 1, 5) WHEN 0 THEN 'BEVERAGE' WHEN 1 THEN 'SNACK' WHEN 2 THEN 'FROZEN'
                       WHEN 3 THEN 'DAILY' ELSE 'DAIRY' END                     AS CATEGORY,
    ROUND(CASE MOD(N - 1, 5) WHEN 0 THEN 150 WHEN 1 THEN 220 WHEN 2 THEN 380 WHEN 3 THEN 300 ELSE 190 END
          * (0.7 + 0.8 * U01('S' || N, 'price')), -1)                           AS BASE_PRICE,      -- 円
    ROUND(3 + 12 * POWER(U01('S' || N, 'demand'), 2), 2)                        AS BASE_DEMAND      -- 1 店舗・1 日あたりの基準需要（個）
FROM base;

-- ---------- 店舗マスタ（20 店舗、5 地域） ----------
CREATE OR REPLACE TABLE STORES AS
WITH base AS (
    SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) AS N FROM TABLE(GENERATOR(ROWCOUNT => 20))
)
SELECT
    'T' || LPAD(N, 2, '0')                                                      AS STORE_ID,
    CASE MOD(N - 1, 5) WHEN 0 THEN 'KANTO' WHEN 1 THEN 'KANSAI' WHEN 2 THEN 'CHUBU'
                       WHEN 3 THEN 'KYUSHU' ELSE 'TOHOKU' END                   AS REGION,
    ROUND(0.6 + 1.0 * U01('T' || N, 'size'), 2)                                 AS STORE_SIZE       -- 店舗規模の係数
FROM base;

-- ---------- 週次の計画価格・販促（予測時点で既知。月曜始まり、2024-01-01 〜 2026-10-26 の 148 週） ----------
CREATE OR REPLACE TABLE PRICE_PROMO_PLAN AS
WITH weeks AS (
    SELECT DATEADD(week, ROW_NUMBER() OVER (ORDER BY SEQ4()) - 1, '2024-01-01'::DATE) AS WEEK_START
    FROM TABLE(GENERATOR(ROWCOUNT => 148))
),
g AS (
    SELECT
        p.SKU_ID, s.STORE_ID, w.WEEK_START, p.BASE_PRICE,
        p.SKU_ID || s.STORE_ID || TO_VARCHAR(w.WEEK_START, 'YYYYMMDD') AS K,
        p.SKU_ID || TO_VARCHAR(w.WEEK_START, 'YYYYMMDD')               AS KP,
        (w.WEEK_START >= '2026-08-03'::DATE AND p.CATEGORY IN ('BEVERAGE', 'SNACK')) AS DRIFT
    FROM PRODUCTS p CROSS JOIN STORES s CROSS JOIN weeks w
),
promo AS (
    SELECT g.*, IFF(U01(K, 'promo') < IFF(DRIFT, 0.35, 0.08), 1, 0) AS PLANNED_PROMO FROM g
)
SELECT
    SKU_ID, STORE_ID,
    WEEK_START::TIMESTAMP_NTZ                                                   AS WEEK_START,
    -- 計画価格 = 基準価格 × 価格改定（ドリフト対象は +8%）× 小さな週次変動 × 販促時 15% 値引き
    ROUND(BASE_PRICE * IFF(DRIFT, 1.08, 1.0) * (1 + 0.02 * NORM01(KP, 'pricejit'))
          * IFF(PLANNED_PROMO = 1, 0.85, 1.0), 0)                               AS PLANNED_PRICE,
    PLANNED_PROMO,
    IS_HOLIDAY(WEEK_START) + IS_HOLIDAY(DATEADD(day, 1, WEEK_START)) + IS_HOLIDAY(DATEADD(day, 2, WEEK_START))
      + IS_HOLIDAY(DATEADD(day, 3, WEEK_START)) + IS_HOLIDAY(DATEADD(day, 4, WEEK_START))
      + IS_HOLIDAY(DATEADD(day, 5, WEEK_START)) + IS_HOLIDAY(DATEADD(day, 6, WEEK_START)) AS HOLIDAY_DAYS
FROM promo;

-- ---------- 日次の販売実績 ----------
CREATE OR REPLACE TABLE DAILY_SALES AS
WITH base AS (
    SELECT
        pl.SKU_ID, pl.STORE_ID, pl.WEEK_START, pl.PLANNED_PRICE, pl.PLANNED_PROMO,
        p.CATEGORY, p.BASE_PRICE, p.BASE_DEMAND, s.STORE_SIZE,
        (pl.WEEK_START >= '2026-08-03'::TIMESTAMP_NTZ AND p.CATEGORY IN ('BEVERAGE', 'SNACK')) AS DRIFT,
        EXP(0.30 * NORM01(pl.SKU_ID || pl.STORE_ID, 'series'))                 AS SERIES_EFFECT   -- 系列ごとの固有の水準
    FROM PRICE_PROMO_PLAN pl
    JOIN PRODUCTS p USING (SKU_ID)
    JOIN STORES s USING (STORE_ID)
),
days AS (
    SELECT b.*, DATEADD(day, o.VALUE::INT, b.WEEK_START::DATE) AS D,
           b.SKU_ID || b.STORE_ID || TO_VARCHAR(DATEADD(day, o.VALUE::INT, b.WEEK_START::DATE), 'YYYYMMDD') AS K
    FROM base b, TABLE(FLATTEN(INPUT => ARRAY_CONSTRUCT(0, 1, 2, 3, 4, 5, 6))) o
),
mu AS (
    SELECT
        SKU_ID, STORE_ID, D, K, PLANNED_PRICE, PLANNED_PROMO,
        BASE_DEMAND * STORE_SIZE * SERIES_EFFECT
        -- 年間の季節性（カテゴリごとに振幅と山の時期が違う）
        * (1 + CASE CATEGORY WHEN 'BEVERAGE' THEN 0.35 * SIN(2 * PI() * (DAYOFYEAR(D) - 120) / 365)
                             WHEN 'FROZEN'   THEN 0.15 * SIN(2 * PI() * (DAYOFYEAR(D) - 290) / 365)
                             WHEN 'SNACK'    THEN 0.10 * SIN(2 * PI() * (DAYOFYEAR(D) - 330) / 365)
                             ELSE 0.05 * SIN(2 * PI() * (DAYOFYEAR(D) - 300) / 365) END)
        * IFF(DAYOFWEEK(D) IN (0, 6), 1.30, 0.92)                              -- 週末は売れる
        * (1 + 0.20 * IS_HOLIDAY(D))                                           -- 大型連休
        * (1 + 0.05 * DATEDIFF(day, '2024-01-01'::DATE, D) / 365)             -- 緩やかな成長トレンド
        * POWER(PLANNED_PRICE / (BASE_PRICE * IFF(PLANNED_PROMO = 1, 0.85, 1.0)), -1.2)  -- 価格弾力性（販促の値引きは販促の効きに含める）
        * IFF(PLANNED_PROMO = 1, IFF(DRIFT, 2.8, 1.4), 1.0)                    -- 販促の効き（ドリフト後は 2.8 倍）
        * IFF(DRIFT, 1.18, 1.0)                                                -- ドリフト後の需要水準
        * EXP(0.25 * NORM01(K, 'noise'))                                       -- 日次ノイズ
        AS MU
    FROM days
)
SELECT
    SKU_ID, STORE_ID,
    D::TIMESTAMP_NTZ                                                           AS SALES_DATE,
    GREATEST(0, ROUND(MU, 0))::INT                                             AS UNITS,
    PLANNED_PRICE                                                              AS PRICE,
    PLANNED_PROMO                                                              AS PROMO_FLAG
FROM mu;

-- ---------- スパイン: 予測起点（毎週月曜 00:00）と、起点からの 7 日間の需要合計（正解） ----------
-- 起点は履歴（直近 91 日）が揃う 2024-04-01 以降。ORIGIN_DATE の特徴量は「起点より前」の実績だけから作る。
CREATE OR REPLACE TABLE DEMAND_LABELS AS
SELECT SKU_ID, STORE_ID, ORIGIN_DATE, GREATEST(1, TOTAL)::NUMBER(10, 0) AS TARGET_UNITS
FROM (
    SELECT
        SKU_ID, STORE_ID,
        DATEADD(day, -MOD(DATEDIFF(day, '2024-01-01'::DATE, SALES_DATE::DATE), 7), SALES_DATE::DATE)::TIMESTAMP_NTZ AS ORIGIN_DATE,
        SUM(UNITS) AS TOTAL, COUNT(*) AS DAYS
    FROM DAILY_SALES
    GROUP BY 1, 2, 3
)
WHERE ORIGIN_DATE >= '2024-04-01'::TIMESTAMP_NTZ AND DAYS = 7;

-- ---------- 確認 ----------
SELECT TO_VARCHAR(ORIGIN_DATE, 'YYYY-MM') AS MONTH, COUNT(*) AS N, ROUND(AVG(TARGET_UNITS), 1) AS AVG_WEEKLY_UNITS
FROM DEMAND_LABELS GROUP BY 1 ORDER BY 1;
