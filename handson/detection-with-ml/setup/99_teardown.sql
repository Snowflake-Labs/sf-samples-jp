-- Hands-on teardown. The administrator (ACCOUNTADMIN) runs this as a Snowsight SQL file.
-- Run it block by block (select a block, then Run selected). Running the whole file top to bottom also works.
-- Every block starts with USE ROLE ACCOUNTADMIN, so each block can be run on its own.
-- Run it from a SQL file in My Workspace, not from the shared Workspace: block [3] drops DETECTION_ML_STUDY, which also deletes the shared Workspaces.
--
-- Structure:
--   [1 Stop / 停止]    Stop everything that keeps incurring cost (Tasks, Alerts, Model Monitor, Compute Pool). Nothing is deleted.
--   [2 Check / 確認]   Use SHOW to check what will be deleted. Confirm by eye that only DETECTION_ML_-prefixed objects are listed.
--   [3 Delete / 削除]  Irreversible. Run only after the check in [2 Check / 確認] is done.
-- Each block is independent. To only stop compute in the middle of the hands-on, run just [1 Stop / 停止].
-- Objects without this hands-on's mark (DETECTION_ML_HANDSON in the comment) are not deleted even if the name matches; the script stops instead.

-- ============================================================================
-- [1 Stop / 停止]
-- ============================================================================
USE ROLE ACCOUNTADMIN;
EXECUTE IMMEDIATE $$
DECLARE
  c INTEGER;
  msg VARCHAR DEFAULT '';
BEGIN
  -- Only objects that carry this hands-on's mark (DETECTION_ML_HANDSON in the comment) are touched
  SHOW DATABASES LIKE 'DETECTION_ML_STUDY';
  c := (SELECT COUNT(*) FROM TABLE(RESULT_SCAN(LAST_QUERY_ID())) WHERE COALESCE("comment", '') ILIKE '%DETECTION_ML_HANDSON%');
  IF (c > 0) THEN
    -- Suspend the task graph starting from the child tasks
    ALTER TASK IF EXISTS DETECTION_ML_STUDY.PIPELINES.CHECK_DRIFT SUSPEND;
    ALTER TASK IF EXISTS DETECTION_ML_STUDY.PIPELINES.METRICS SUSPEND;
    ALTER TASK IF EXISTS DETECTION_ML_STUDY.PIPELINES.ENQUEUE SUSPEND;
    ALTER TASK IF EXISTS DETECTION_ML_STUDY.PIPELINES.SCORE_BATCH SUSPEND;
    ALTER ALERT IF EXISTS DETECTION_ML_STUDY.MONITORING.RECALL_DROP_ALERT SUSPEND;
    ALTER MODEL MONITOR IF EXISTS DETECTION_ML_STUDY.MONITORING.FRAUD_MONITOR SUSPEND;
    msg := msg || 'Suspended Tasks / Alert / Model Monitor. ';
  END IF;
  -- Compute Pool (running services such as notebooks are stopped; ML Jobs keep running until they reach a terminal state, after which the nodes are released)
  SHOW COMPUTE POOLS LIKE 'DETECTION_ML_POOL';
  c := (SELECT COUNT(*) FROM TABLE(RESULT_SCAN(LAST_QUERY_ID())) WHERE COALESCE("comment", '') ILIKE '%DETECTION_ML_HANDSON%');
  IF (c > 0) THEN
    ALTER COMPUTE POOL IF EXISTS DETECTION_ML_POOL SUSPEND;
    msg := msg || 'Suspended the compute pool. ';
  END IF;
  -- The warehouse suspends itself via AUTO_SUSPEND=60. Running SUSPEND on an already-suspended warehouse raises an error, so it is not run here.
  RETURN msg || '(objects that did not exist, or that lack the mark, were left alone)';
END;
$$;

-- ============================================================================
-- [2 Check / 確認] Objects to be deleted. Confirm that only DETECTION_ML_-prefixed objects are listed.
-- ============================================================================
USE ROLE ACCOUNTADMIN;
SHOW DATABASES LIKE 'DETECTION_ML_STUDY';
SHOW WAREHOUSES LIKE 'DETECTION_ML_WH';
SHOW COMPUTE POOLS LIKE 'DETECTION_ML_POOL';
SHOW EXTERNAL ACCESS INTEGRATIONS LIKE 'DETECTION_ML_PYPI_ACCESS';
SHOW ROLES LIKE 'DETECTION_ML_ROLE';
-- Services in the database (ML Jobs, Streamlit), models, and Tasks
SHOW SERVICES IN DATABASE DETECTION_ML_STUDY;
SHOW MODELS IN DATABASE DETECTION_ML_STUDY;
SHOW TASKS IN DATABASE DETECTION_ML_STUDY;
-- Module 07 (LLMOps): experiments, datasets and AI functions (all are removed together with the database in [3])
SHOW EXPERIMENTS IN DATABASE DETECTION_ML_STUDY;
SHOW DATASETS IN DATABASE DETECTION_ML_STUDY;
SHOW USER FUNCTIONS LIKE 'JUDGE_INQUIRY%' IN SCHEMA DETECTION_ML_STUDY.MODELS;
SHOW USER FUNCTIONS LIKE 'LLMOPS_BUSINESS_SCORE%' IN SCHEMA DETECTION_ML_STUDY.MODELS;  -- custom metric (scalar UDF)

-- ============================================================================
-- [3 Delete / 削除] Irreversible (UNDROP DATABASE works within the Time Travel retention period, but do not count on it).
-- Before running: in the Snowsight worksheet, select a warehouse other than DETECTION_ML_WH (or any other warehouse you own),
-- because the block runs queries and DETECTION_ML_WH is dropped by it.
-- The block first checks the mark of EVERY target (database, compute pool, EAI, role, warehouse) and stops without deleting
-- anything if one of them lacks it. Only then does it delete, with the warehouse last.
-- ============================================================================
USE ROLE ACCOUNTADMIN;
EXECUTE IMMEDIATE $$
DECLARE
  not_ours EXCEPTION (-20010, 'Deletion aborted because the DETECTION_ML_HANDSON mark is missing on one of the targets. Nothing was deleted. Please check the targets with the SHOW statements in [2 Check]');
  c INTEGER;
BEGIN
  -- Step 1: check the mark of every target before deleting anything (a missing object is fine; an object without the mark is not)
  SHOW DATABASES LIKE 'DETECTION_ML_STUDY';
  c := (SELECT COUNT(*) FROM TABLE(RESULT_SCAN(LAST_QUERY_ID())) WHERE COALESCE("comment", '') NOT ILIKE '%DETECTION_ML_HANDSON%');
  IF (c > 0) THEN RAISE not_ours; END IF;
  SHOW COMPUTE POOLS LIKE 'DETECTION_ML_POOL';
  c := (SELECT COUNT(*) FROM TABLE(RESULT_SCAN(LAST_QUERY_ID())) WHERE COALESCE("comment", '') NOT ILIKE '%DETECTION_ML_HANDSON%');
  IF (c > 0) THEN RAISE not_ours; END IF;
  SHOW EXTERNAL ACCESS INTEGRATIONS LIKE 'DETECTION_ML_PYPI_ACCESS';
  c := (SELECT COUNT(*) FROM TABLE(RESULT_SCAN(LAST_QUERY_ID())) WHERE COALESCE("comment", '') NOT ILIKE '%DETECTION_ML_HANDSON%');
  IF (c > 0) THEN RAISE not_ours; END IF;
  SHOW ROLES LIKE 'DETECTION_ML_ROLE';
  c := (SELECT COUNT(*) FROM TABLE(RESULT_SCAN(LAST_QUERY_ID())) WHERE COALESCE("comment", '') NOT ILIKE '%DETECTION_ML_HANDSON%');
  IF (c > 0) THEN RAISE not_ours; END IF;
  SHOW WAREHOUSES LIKE 'DETECTION_ML_WH';
  c := (SELECT COUNT(*) FROM TABLE(RESULT_SCAN(LAST_QUERY_ID())) WHERE COALESCE("comment", '') NOT ILIKE '%DETECTION_ML_HANDSON%');
  IF (c > 0) THEN RAISE not_ours; END IF;

  -- Step 2: delete. Database (including the Workspace, models, Experiments, Feature Store, Streamlit, stages, and Tasks)
  DROP DATABASE IF EXISTS DETECTION_ML_STUDY;
  ALTER COMPUTE POOL IF EXISTS DETECTION_ML_POOL STOP ALL;
  DROP COMPUTE POOL IF EXISTS DETECTION_ML_POOL;
  DROP INTEGRATION IF EXISTS DETECTION_ML_PYPI_ACCESS;
  -- The role goes after the database (it owned the database and the objects inside it). Its grants to users are removed as well
  DROP ROLE IF EXISTS DETECTION_ML_ROLE;
  -- The warehouse goes last: nothing after this statement needs it
  DROP WAREHOUSE IF EXISTS DETECTION_ML_WH;
  RETURN 'Deleted DETECTION_ML_* objects';
END;
$$;

-- Verification (all return 0 rows)
SHOW DATABASES LIKE 'DETECTION_ML_STUDY';
SHOW COMPUTE POOLS LIKE 'DETECTION_ML_POOL';
SHOW WAREHOUSES LIKE 'DETECTION_ML_WH';
SHOW EXTERNAL ACCESS INTEGRATIONS LIKE 'DETECTION_ML_PYPI_ACCESS';
SHOW ROLES LIKE 'DETECTION_ML_ROLE';
