-- Initial administrator setup. ACCOUNTADMIN (or a role with equivalent privileges) runs this top to bottom as a Snowsight SQL file.
--
-- Objects created (all names start with DETECTION_ML_; the comment carries the DETECTION_ML_HANDSON mark):
--   Role DETECTION_ML_ROLE (used by the hands-on participant; owns the database and schemas, and only has USAGE / OPERATE / MONITOR on the warehouse and compute pool)
--   Database DETECTION_ML_STUDY and its schemas (RAW / FEATURES / MODELS / RESULTS / REVIEW / MONITORING / PIPELINES)
--   Warehouse DETECTION_ML_WH (XSMALL, AUTO_SUSPEND=60)
--   Compute Pool DETECTION_ML_POOL (CPU_X64_M, 1-3 nodes, AUTO_SUSPEND_SECS=600; 1 notebook + up to 2 ML Jobs)
--   Stage DETECTION_ML_STUDY.MODELS.JOB_STAGE (for ML Jobs)
--   (Optional) the External Access Integration DETECTION_ML_PYPI_ACCESS is created by setup/01a_admin_pypi_access.sql
-- Idempotent (safe to run any number of times). However, if an existing object with the same name lacks the mark, it stops with an error without creating anything.
-- If the participant is yourself (the same person as the administrator), run it as is. To grant the role to someone else, change HANDSON_USER below.
-- The conflict check (step 1) reads SHOW results with RESULT_SCAN, which needs a warehouse: select any warehouse you can use
-- (for example COMPUTE_WH) for this SQL file before running it. DETECTION_ML_WH does not exist yet at this point.

USE ROLE ACCOUNTADMIN;

-- ============================================================================
-- 0. Participant (the user who is granted DETECTION_ML_ROLE). No change needed if it is yourself
-- ============================================================================
SET HANDSON_USER = CURRENT_USER();

-- ============================================================================
-- 1. Conflict detection: stop if an existing object with the same name does not belong to this hands-on
-- ============================================================================
EXECUTE IMMEDIATE $$
DECLARE
  conflict EXCEPTION (-20001, 'An object with the same name already exists and lacks the DETECTION_ML_HANDSON mark. Aborted to protect the existing environment. Please check the names');
  c INTEGER;
BEGIN
  SHOW DATABASES LIKE 'DETECTION_ML_STUDY';
  c := (SELECT COUNT(*) FROM TABLE(RESULT_SCAN(LAST_QUERY_ID())) WHERE COALESCE("comment", '') NOT ILIKE '%DETECTION_ML_HANDSON%');
  IF (c > 0) THEN RAISE conflict; END IF;
  SHOW WAREHOUSES LIKE 'DETECTION_ML_WH';
  c := (SELECT COUNT(*) FROM TABLE(RESULT_SCAN(LAST_QUERY_ID())) WHERE COALESCE("comment", '') NOT ILIKE '%DETECTION_ML_HANDSON%');
  IF (c > 0) THEN RAISE conflict; END IF;
  SHOW COMPUTE POOLS LIKE 'DETECTION_ML_POOL';
  c := (SELECT COUNT(*) FROM TABLE(RESULT_SCAN(LAST_QUERY_ID())) WHERE COALESCE("comment", '') NOT ILIKE '%DETECTION_ML_HANDSON%');
  IF (c > 0) THEN RAISE conflict; END IF;
  SHOW ROLES LIKE 'DETECTION_ML_ROLE';
  c := (SELECT COUNT(*) FROM TABLE(RESULT_SCAN(LAST_QUERY_ID())) WHERE COALESCE("comment", '') NOT ILIKE '%DETECTION_ML_HANDSON%');
  IF (c > 0) THEN RAISE conflict; END IF;
  RETURN 'No conflicts';
END;
$$;

-- ============================================================================
-- 2. Role
-- ============================================================================
CREATE ROLE IF NOT EXISTS DETECTION_ML_ROLE COMMENT = 'DETECTION_ML_HANDSON: For participants of the anomaly / fraud detection hands-on';
GRANT ROLE DETECTION_ML_ROLE TO USER IDENTIFIER($HANDSON_USER);
GRANT ROLE DETECTION_ML_ROLE TO ROLE SYSADMIN;

-- ============================================================================
-- 3. Compute
-- ============================================================================
CREATE WAREHOUSE IF NOT EXISTS DETECTION_ML_WH
  WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60 AUTO_RESUME = TRUE INITIALLY_SUSPENDED = TRUE
  COMMENT = 'DETECTION_ML_HANDSON: For SQL / Snowpark / inference';

CREATE COMPUTE POOL IF NOT EXISTS DETECTION_ML_POOL
  MIN_NODES = 1 MAX_NODES = 3 INSTANCE_FAMILY = CPU_X64_M
  AUTO_RESUME = TRUE AUTO_SUSPEND_SECS = 600 INITIALLY_SUSPENDED = TRUE
  COMMENT = 'DETECTION_ML_HANDSON: For Container Runtime (notebooks) and ML Jobs';

-- ============================================================================
-- 4. Database and schemas
-- ============================================================================
CREATE DATABASE IF NOT EXISTS DETECTION_ML_STUDY COMMENT = 'DETECTION_ML_HANDSON: Anomaly / fraud detection hands-on';
CREATE SCHEMA IF NOT EXISTS DETECTION_ML_STUDY.RAW;
CREATE SCHEMA IF NOT EXISTS DETECTION_ML_STUDY.FEATURES;
CREATE SCHEMA IF NOT EXISTS DETECTION_ML_STUDY.MODELS;
CREATE SCHEMA IF NOT EXISTS DETECTION_ML_STUDY.RESULTS;
CREATE SCHEMA IF NOT EXISTS DETECTION_ML_STUDY.REVIEW;
CREATE SCHEMA IF NOT EXISTS DETECTION_ML_STUDY.MONITORING;
CREATE SCHEMA IF NOT EXISTS DETECTION_ML_STUDY.PIPELINES;

CREATE STAGE IF NOT EXISTS DETECTION_ML_STUDY.MODELS.JOB_STAGE
  ENCRYPTION = (TYPE = 'SNOWFLAKE_SSE') COMMENT = 'DETECTION_ML_HANDSON: ML Jobs code and artifacts';

-- ============================================================================
-- 5. Privileges
--    The database and schemas (including PUBLIC) are owned by the participant role (so it can create any object in them).
--    Ownership of the warehouse and compute pool is not handed over (so that size and node count cannot be changed); only use / stop / view privileges are granted.
-- ============================================================================
GRANT OWNERSHIP ON DATABASE DETECTION_ML_STUDY TO ROLE DETECTION_ML_ROLE COPY CURRENT GRANTS;
GRANT OWNERSHIP ON ALL SCHEMAS IN DATABASE DETECTION_ML_STUDY TO ROLE DETECTION_ML_ROLE COPY CURRENT GRANTS;
GRANT OWNERSHIP ON ALL STAGES IN DATABASE DETECTION_ML_STUDY TO ROLE DETECTION_ML_ROLE COPY CURRENT GRANTS;

-- Objects that already exist are moved to the participant role too (no effect on a fresh environment).
-- Anything created while running a notebook or SQL as ACCOUNTADMIN is owned by ACCOUNTADMIN, and then DETECTION_ML_ROLE cannot read it:
-- the review app (Streamlit, which runs with owner's rights as DETECTION_ML_ROLE) and the ML functions that do not use secondary roles fail
-- with "does not exist or not authorized". Re-running this file repairs that state. Running the notebooks as DETECTION_ML_ROLE avoids it.
GRANT OWNERSHIP ON ALL TABLES IN DATABASE DETECTION_ML_STUDY TO ROLE DETECTION_ML_ROLE COPY CURRENT GRANTS;
GRANT OWNERSHIP ON ALL VIEWS IN DATABASE DETECTION_ML_STUDY TO ROLE DETECTION_ML_ROLE COPY CURRENT GRANTS;
GRANT OWNERSHIP ON ALL FUNCTIONS IN DATABASE DETECTION_ML_STUDY TO ROLE DETECTION_ML_ROLE COPY CURRENT GRANTS;
GRANT OWNERSHIP ON ALL MODELS IN DATABASE DETECTION_ML_STUDY TO ROLE DETECTION_ML_ROLE COPY CURRENT GRANTS;
GRANT OWNERSHIP ON ALL EXPERIMENTS IN DATABASE DETECTION_ML_STUDY TO ROLE DETECTION_ML_ROLE COPY CURRENT GRANTS;
GRANT OWNERSHIP ON ALL DATASETS IN DATABASE DETECTION_ML_STUDY TO ROLE DETECTION_ML_ROLE COPY CURRENT GRANTS;
GRANT OWNERSHIP ON ALL MODEL MONITORS IN DATABASE DETECTION_ML_STUDY TO ROLE DETECTION_ML_ROLE COPY CURRENT GRANTS;
GRANT OWNERSHIP ON ALL ALERTS IN DATABASE DETECTION_ML_STUDY TO ROLE DETECTION_ML_ROLE COPY CURRENT GRANTS;
GRANT OWNERSHIP ON ALL TASKS IN DATABASE DETECTION_ML_STUDY TO ROLE DETECTION_ML_ROLE COPY CURRENT GRANTS;
GRANT USAGE, MONITOR, OPERATE ON WAREHOUSE DETECTION_ML_WH TO ROLE DETECTION_ML_ROLE;
GRANT USAGE, MONITOR, OPERATE ON COMPUTE POOL DETECTION_ML_POOL TO ROLE DETECTION_ML_ROLE;

-- System compute pool used by Streamlit (container runtime); one node hosts multiple apps and does not take nodes from DETECTION_ML_POOL
-- If the account has no such pool, the grant is skipped (a plain GRANT would stop this file here and skip the privileges below);
-- only the review app (module 05) needs it, so deploy it on another pool in that case
EXECUTE IMMEDIATE $$
BEGIN
  SHOW COMPUTE POOLS LIKE 'SYSTEM_COMPUTE_POOL_CPU';
  IF ((SELECT COUNT(*) FROM TABLE(RESULT_SCAN(LAST_QUERY_ID()))) > 0) THEN
    GRANT USAGE ON COMPUTE POOL SYSTEM_COMPUTE_POOL_CPU TO ROLE DETECTION_ML_ROLE;
    RETURN 'Granted USAGE on SYSTEM_COMPUTE_POOL_CPU';
  END IF;
  RETURN 'SYSTEM_COMPUTE_POOL_CPU was not found: the grant was skipped (the review app of module 05 cannot be deployed there)';
END;
$$;

-- Account-level privileges (needed to run Tasks and Alerts in module 06; only ACCOUNTADMIN can grant EXECUTE ALERT)
GRANT EXECUTE TASK ON ACCOUNT TO ROLE DETECTION_ML_ROLE;
GRANT EXECUTE ALERT ON ACCOUNT TO ROLE DETECTION_ML_ROLE;

-- Cortex AI functions (modules 04b and the module 05 review screen) and ML Lineage (module 06).
-- These are granted to PUBLIC by default, but some organizations' administrators revoke them, so grant them explicitly
GRANT USE AI FUNCTIONS ON ACCOUNT TO ROLE DETECTION_ML_ROLE;
GRANT DATABASE ROLE SNOWFLAKE.CORTEX_USER TO ROLE DETECTION_ML_ROLE;
GRANT VIEW LINEAGE ON ACCOUNT TO ROLE DETECTION_ML_ROLE;

-- Artifact Repository (built-in PyPI mirror) for the review app. The container runtime of Streamlit installs the packages of
-- review_app/pyproject.toml from it, and the app does not start without it (or an EAI). Also granted to PUBLIC by default
GRANT DATABASE ROLE SNOWFLAKE.PYPI_REPOSITORY_USER TO ROLE DETECTION_ML_ROLE;

-- ============================================================================
-- 6. Verification (switch to the participant role and check what it can see)
-- ============================================================================
USE ROLE DETECTION_ML_ROLE;
USE WAREHOUSE DETECTION_ML_WH;
USE DATABASE DETECTION_ML_STUDY;
SHOW SCHEMAS IN DATABASE DETECTION_ML_STUDY;
SHOW COMPUTE POOLS LIKE 'DETECTION_ML_POOL';
SELECT CURRENT_ROLE(), CURRENT_WAREHOUSE(), CURRENT_DATABASE();
USE ROLE ACCOUNTADMIN;
