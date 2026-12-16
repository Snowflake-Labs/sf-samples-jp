-- =============================================================================
-- 00_setup.sql : デモ環境のセットアップ（ACCOUNTADMIN で 1 回だけ実行）
--
-- 作成するもの（すべて ML_HANDSON_ プレフィックス）
--   ロール          : ML_HANDSON_ROLE（デモの全操作はこのロールで実行する）
--   ウェアハウス    : ML_HANDSON_WH（XSMALL、60 秒で自動停止）
--   DB / スキーマ   : ML_HANDSON_DB.DEMAND（Feature Store・モデル・モニターすべてここに作る）
--   コンピュートプール : ML_HANDSON_POOL（CPU_X64_M〔6 vCPU / 28 GiB〕。Notebook / ML Jobs / Model Serving 共用。GPU は使わない）
--   ステージ / イメージリポジトリ : ML Jobs のペイロード、Task Graph、Model Serving 用
-- =============================================================================
USE ROLE ACCOUNTADMIN;

-- ---------- ロール ----------
CREATE ROLE IF NOT EXISTS ML_HANDSON_ROLE COMMENT = 'ML ハンズオン用ロール';
SET MY_USER = CURRENT_USER();
GRANT ROLE ML_HANDSON_ROLE TO USER IDENTIFIER($MY_USER);
-- ロール階層に組み込む（SYSADMIN → ACCOUNTADMIN がこのロールの所有物を管理・削除できるようにする）
GRANT ROLE ML_HANDSON_ROLE TO ROLE SYSADMIN;

-- ---------- ウェアハウス ----------
CREATE WAREHOUSE IF NOT EXISTS ML_HANDSON_WH
  WAREHOUSE_SIZE = XSMALL
  AUTO_SUSPEND = 60
  AUTO_RESUME = TRUE
  INITIALLY_SUSPENDED = TRUE
  COMMENT = 'ML ハンズオン用';
GRANT USAGE, OPERATE ON WAREHOUSE ML_HANDSON_WH TO ROLE ML_HANDSON_ROLE;

-- ---------- データベース / スキーマ（所有権をデモ用ロールに渡す） ----------
CREATE DATABASE IF NOT EXISTS ML_HANDSON_DB COMMENT = 'ML ハンズオン用';
GRANT OWNERSHIP ON DATABASE ML_HANDSON_DB TO ROLE ML_HANDSON_ROLE COPY CURRENT GRANTS;

USE ROLE ML_HANDSON_ROLE;
CREATE SCHEMA IF NOT EXISTS ML_HANDSON_DB.DEMAND COMMENT = '需要予測デモ（Feature Store / Model Registry / Model Monitor）';
USE ROLE ACCOUNTADMIN;

-- ---------- コンピュートプール（CPU のみ） ----------
CREATE COMPUTE POOL IF NOT EXISTS ML_HANDSON_POOL
  MIN_NODES = 1
  MAX_NODES = 3
  INSTANCE_FAMILY = CPU_X64_M
  AUTO_RESUME = TRUE
  AUTO_SUSPEND_SECS = 600
  INITIALLY_SUSPENDED = TRUE
  COMMENT = 'ML ハンズオン用（Notebook / ML Jobs / Model Serving）';
GRANT USAGE, MONITOR, OPERATE ON COMPUTE POOL ML_HANDSON_POOL TO ROLE ML_HANDSON_ROLE;

-- ---------- アカウントレベル権限 ----------
-- Model Serving で ingress（公開エンドポイント）を作るため
GRANT BIND SERVICE ENDPOINT ON ACCOUNT TO ROLE ML_HANDSON_ROLE;
-- Task Graph（再学習パイプライン）を実行するため
GRANT EXECUTE TASK ON ACCOUNT TO ROLE ML_HANDSON_ROLE;
GRANT EXECUTE MANAGED TASK ON ACCOUNT TO ROLE ML_HANDSON_ROLE;

-- ---------- スキーマ内オブジェクト（デモ用ロールで作成） ----------
USE ROLE ML_HANDSON_ROLE;
USE WAREHOUSE ML_HANDSON_WH;
USE SCHEMA ML_HANDSON_DB.DEMAND;

-- ML Jobs のペイロード（コード）と Task Graph の配置先
CREATE STAGE IF NOT EXISTS ML_HANDSON_JOB_STAGE COMMENT = 'ML Jobs payload';
CREATE STAGE IF NOT EXISTS ML_HANDSON_DAG_STAGE COMMENT = 'Task Graph (DAG) payload';
-- Notebook ファイルの配置先
CREATE STAGE IF NOT EXISTS ML_HANDSON_NOTEBOOK_STAGE COMMENT = 'Notebook files';
-- Model Serving のコンテナイメージ格納先
CREATE IMAGE REPOSITORY IF NOT EXISTS ML_HANDSON_IMAGE_REPO;

SHOW GRANTS TO ROLE ML_HANDSON_ROLE;
