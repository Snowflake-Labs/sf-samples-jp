-- =============================================================================
-- 97_resume.sql : 98_suspend.sql で止めた環境を再開する
-- 再学習パイプライン（Task Graph）のスケジュールは再開しない（再学習は Notebook の Step 8 から手動で 1 回だけ実行する）。
-- =============================================================================
USE ROLE ACCOUNTADMIN;
ALTER COMPUTE POOL IF EXISTS ML_HANDSON_POOL RESUME;

USE ROLE ML_HANDSON_ROLE;
USE SCHEMA ML_HANDSON_DB.DEMAND;
ALTER SERVICE IF EXISTS ML_HANDSON_DEMAND_SVC RESUME;          -- min_instances=1 で常駐。RUNNING まで数分かかる
ALTER MODEL MONITOR IF EXISTS DEMAND_MODEL_V1_MONITOR RESUME;
ALTER DYNAMIC TABLE IF EXISTS "PRICE_PROMO_PLAN_FV$V1" RESUME;
ALTER DYNAMIC TABLE IF EXISTS "SALES_TILES_FV$V1" RESUME;      -- Tile 集計 Feature View の実体名は SHOW DYNAMIC TABLES で確認

SHOW SERVICES IN SCHEMA ML_HANDSON_DB.DEMAND;                   -- ML_HANDSON_DEMAND_SVC の status が RUNNING になるまで待つ
