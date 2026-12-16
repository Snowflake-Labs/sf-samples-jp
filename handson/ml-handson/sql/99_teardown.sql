-- =============================================================================
-- 99_teardown.sql : ハンズオンで作成した Snowflake リソースをすべて削除する
--
-- 実行: bash teardown.sh（削除前の一覧表示・確認・削除後の検証を行う）
--       単体で実行する場合: python src/run_sql.py sql/99_teardown.sql
-- 前提: ACCOUNTADMIN を使えること（コンピュートプール・ウェアハウス・ロールの削除のため）
--
-- 削除対象（00_setup.sql と src/*.py が作成するもの。ML_HANDSON_ 以外には触れない）
--   1. Workspace ML_HANDSON_DEMO（Notebook・SQL・README を含む）、推論サービス、タスク（ML_HANDSON_DB.DEMAND 内）
--   2. コンピュートプール ML_HANDSON_POOL（プール上に残るサービス・ジョブを含む）
--   3. データベース ML_HANDSON_DB
--        （テーブル、Feature Store〔Dynamic Table・View・タグ〕、Dataset、Experiment、モデル、
--          Model Monitor、Task Graph、ステージ、イメージリポジトリ、Code Bundle、UDF をすべて含む）
--   4. ウェアハウス ML_HANDSON_WH
--   5. ロール ML_HANDSON_ROLE（ロールに付与したアカウント権限も一緒に消える）
--
-- 削除しないもの
--   - ユーザーの個人用 DB（USER$<ユーザー>）に残る Notebook 非対話実行のジョブ記録（所有者 SYSTEM$MANAGED、
--     完了済みで課金なし、ユーザーは削除できない）
--   - ユーザーが Snowsight で自分で作った Workspace（ML_HANDSON_DEMO 以外）。必要なら Snowsight から削除する
--
-- 何度実行しても安全（IF EXISTS）。途中まで作られた環境にも使える。
-- =============================================================================
USE ROLE ACCOUNTADMIN;

-- ---------- 1. スケジュール・常駐サービスを止めて削除（ML_HANDSON_DB がある場合のみ） ----------
-- IF EXISTS はオブジェクトがなくても通るが、親の DB がないとエラーになるため、DB の存在を確認してから実行する
EXECUTE IMMEDIATE $$
BEGIN
  IF (EXISTS (SELECT 1 FROM SNOWFLAKE.INFORMATION_SCHEMA.DATABASES WHERE DATABASE_NAME = 'ML_HANDSON_DB')) THEN
    -- ルートタスクを止めてから削除（スケジュールで再学習が走らないようにする）
    ALTER TASK IF EXISTS ML_HANDSON_DB.DEMAND.DEMAND_RETRAIN_DAG SUSPEND;
    DROP TASK IF EXISTS ML_HANDSON_DB.DEMAND."DEMAND_RETRAIN_DAG$SKIP_PROMOTION";
    DROP TASK IF EXISTS ML_HANDSON_DB.DEMAND."DEMAND_RETRAIN_DAG$PROMOTE_MODEL";
    DROP TASK IF EXISTS ML_HANDSON_DB.DEMAND."DEMAND_RETRAIN_DAG$CHECK_QUALITY";
    DROP TASK IF EXISTS ML_HANDSON_DB.DEMAND."DEMAND_RETRAIN_DAG$RETRAIN_MODEL";
    DROP TASK IF EXISTS ML_HANDSON_DB.DEMAND.DEMAND_RETRAIN_DAG;
    -- ハンズオン専用 Workspace（Notebook・関連ファイル。upload_workspace.py が作成）
    DROP WORKSPACE IF EXISTS ML_HANDSON_DB.DEMAND.ML_HANDSON_DEMO;
    -- 推論サービス（サービスが使っているモデルは削除できないため、モデルより先に削除する）
    DROP SERVICE IF EXISTS ML_HANDSON_DB.DEMAND.ML_HANDSON_DEMAND_SVC;
    RETURN 'dropped workspace, tasks and service in ML_HANDSON_DB';
  END IF;
  RETURN 'ML_HANDSON_DB does not exist (skipped)';
END;
$$;

-- ---------- 2. コンピュートプール ----------
-- STOP ALL はプール上のすべてのサービス・ジョブを「削除」する（ML Job の記録、Notebook サービスを含む）
ALTER COMPUTE POOL IF EXISTS ML_HANDSON_POOL STOP ALL;
DROP COMPUTE POOL IF EXISTS ML_HANDSON_POOL;

-- ---------- 3. データベース（スキーマ内のオブジェクトをすべて含む） ----------
DROP DATABASE IF EXISTS ML_HANDSON_DB;

-- ---------- 4. ウェアハウス ----------
DROP WAREHOUSE IF EXISTS ML_HANDSON_WH;

-- ---------- 5. ロール（アカウント権限 BIND SERVICE ENDPOINT / EXECUTE TASK / EXECUTE MANAGED TASK も消える） ----------
DROP ROLE IF EXISTS ML_HANDSON_ROLE;
