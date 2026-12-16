-- =============================================================================
-- 98_suspend.sql : 課金を止めるが、環境は残す（作業の中断時など）
-- 再開は 97_resume.sql。完全に削除する場合は teardown（99_teardown.sql）。
-- コンピュートプールは IDLE 状態でも課金されるため、必ず SUSPEND する。
-- 注意: ALTER COMPUTE POOL ... STOP ALL はサービスを「停止」ではなく「削除」するので、ここでは使わない。
-- =============================================================================
USE ROLE ML_HANDSON_ROLE;
USE SCHEMA ML_HANDSON_DB.DEMAND;

-- 再学習パイプライン（Task Graph）のスケジュールを止める（ルートタスクを SUSPEND）
ALTER TASK IF EXISTS DEMAND_RETRAIN_DAG SUSPEND;

-- 推論サービスを停止（再開は ALTER SERVICE ... RESUME）
ALTER SERVICE IF EXISTS ML_HANDSON_DEMAND_SVC SUSPEND;

-- モデルモニターのリフレッシュを止める（再学習で作られた V2 以降のモニターも含む）
ALTER MODEL MONITOR IF EXISTS DEMAND_MODEL_V1_MONITOR SUSPEND;
ALTER MODEL MONITOR IF EXISTS DEMAND_MODEL_V2_MONITOR SUSPEND;
ALTER MODEL MONITOR IF EXISTS DEMAND_MODEL_V3_MONITOR SUSPEND;

-- Feature View（Dynamic Table）の自動リフレッシュを止める
ALTER DYNAMIC TABLE IF EXISTS "PRICE_PROMO_PLAN_FV$V1" SUSPEND;
ALTER DYNAMIC TABLE IF EXISTS "SALES_TILES_FV$V1" SUSPEND;   -- Tile 集計 Feature View の実体名は SHOW DYNAMIC TABLES で確認

-- Notebook（Workspaces）のサービスは Snowsight の Notebook 画面で Stop する（ユーザー単位のサービス）

USE ROLE ACCOUNTADMIN;
ALTER COMPUTE POOL IF EXISTS ML_HANDSON_POOL SUSPEND;  -- プール上のサービスもサスペンドされる（実行中のジョブは完了まで動く）
-- ウェアハウスは AUTO_SUSPEND = 60 秒で自動停止する（停止済みの状態で SUSPEND するとエラーになるため実行しない）
