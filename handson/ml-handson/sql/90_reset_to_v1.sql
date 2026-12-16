-- =============================================================================
-- 90_reset_to_v1.sql : 再学習（Step 8）を実行した後、初期状態（V1 が既定、再学習前）に戻す
--
-- 再学習パイプライン（Step 8）で作られたものを削除する:
--   モデルバージョン V2・V3、Dataset バージョン V2・V3、V2 用モニター・モニター用テーブル
-- V4 以降も作った場合は、同じ要領で該当バージョンを削除する。
-- Dataset のバージョン名はモデルのバージョン名と同じ番号なので、両方削除すること（残すと次の再学習で重複エラー）。
-- =============================================================================
USE ROLE ML_HANDSON_ROLE;
USE WAREHOUSE ML_HANDSON_WH;
USE SCHEMA ML_HANDSON_DB.DEMAND;

-- 既定バージョンと PRODUCTION エイリアスを V1 に戻す
ALTER MODEL DEMAND_MODEL SET DEFAULT_VERSION = 'V1';
EXECUTE IMMEDIATE $$
BEGIN
  ALTER MODEL DEMAND_MODEL VERSION V2 UNSET ALIAS;   -- V2 が PRODUCTION のとき（V2 がない、またはエイリアスがない場合は読み飛ばす）
  RETURN 'unset alias on V2';
EXCEPTION WHEN OTHER THEN RETURN 'V2 alias: skipped';
END;
$$;
EXECUTE IMMEDIATE $$
BEGIN
  ALTER MODEL DEMAND_MODEL VERSION V1 SET ALIAS = PRODUCTION;
  RETURN 'set alias PRODUCTION on V1';
EXCEPTION WHEN OTHER THEN RETURN 'V1 alias: already set';
END;
$$;

-- V2 用のモニターとモニター用テーブル（モニターを先に削除）
DROP MODEL MONITOR IF EXISTS DEMAND_MODEL_V2_MONITOR;
DROP TABLE IF EXISTS DEMAND_MONITOR_SRC_V2;

-- モデルバージョン V2・V3 と Dataset バージョン V2・V3（存在しない場合は IF EXISTS で読み飛ばす）
-- （ALTER MODEL / DATASET ... DROP VERSION には IF EXISTS がないため、例外を捕捉して読み飛ばす）
EXECUTE IMMEDIATE $$
BEGIN
  ALTER MODEL DEMAND_MODEL DROP VERSION V3;
  RETURN 'dropped model V3';
EXCEPTION WHEN OTHER THEN RETURN 'model V3: skipped';
END;
$$;
EXECUTE IMMEDIATE $$
BEGIN
  ALTER MODEL DEMAND_MODEL DROP VERSION V2;
  RETURN 'dropped model V2';
EXCEPTION WHEN OTHER THEN RETURN 'model V2: skipped';
END;
$$;
EXECUTE IMMEDIATE $$
BEGIN
  ALTER DATASET DEMAND_TRAINING_DS DROP VERSION 'V3';
  RETURN 'dropped dataset V3';
EXCEPTION WHEN OTHER THEN RETURN 'dataset V3: skipped';
END;
$$;
EXECUTE IMMEDIATE $$
BEGIN
  ALTER DATASET DEMAND_TRAINING_DS DROP VERSION 'V2';
  RETURN 'dropped dataset V2';
EXCEPTION WHEN OTHER THEN RETURN 'dataset V2: skipped';
END;
$$;

-- 再学習パイプラインのスケジュールは停止したまま
ALTER TASK DEMAND_RETRAIN_DAG SUSPEND;

-- 確認
SHOW VERSIONS IN MODEL DEMAND_MODEL;
SHOW VERSIONS IN DATASET DEMAND_TRAINING_DS;
SHOW MODEL MONITORS IN SCHEMA ML_HANDSON_DB.DEMAND;
