-- (Optional) External Access Integration for fetching packages from PyPI. Run by the administrator (ACCOUNTADMIN).
--
-- When to use: running pip install in a notebook, or installing packages through pip_requirements of an ML Job.
-- When not needed: when the packages preinstalled in Container Runtime (plotly, xgboost, torch, scikit-learn, etc.) are enough.
-- Note: External Access Integrations cannot be created in trial accounts. Do not run this file in an environment where they cannot be created.
-- It uses the Snowflake-managed network rule SNOWFLAKE.EXTERNAL_ACCESS.PYPI_RULE.

USE ROLE ACCOUNTADMIN;

EXECUTE IMMEDIATE $$
DECLARE
  conflict EXCEPTION (-20001, 'An External Access Integration with the same name already exists and lacks the DETECTION_ML_HANDSON mark. Aborted');
  c INTEGER;
BEGIN
  SHOW EXTERNAL ACCESS INTEGRATIONS LIKE 'DETECTION_ML_PYPI_ACCESS';
  c := (SELECT COUNT(*) FROM TABLE(RESULT_SCAN(LAST_QUERY_ID())) WHERE COALESCE("comment", '') NOT ILIKE '%DETECTION_ML_HANDSON%');
  IF (c > 0) THEN RAISE conflict; END IF;
  RETURN 'No conflicts';
END;
$$;

CREATE EXTERNAL ACCESS INTEGRATION IF NOT EXISTS DETECTION_ML_PYPI_ACCESS
  ALLOWED_NETWORK_RULES = (SNOWFLAKE.EXTERNAL_ACCESS.PYPI_RULE)
  ENABLED = TRUE
  COMMENT = 'DETECTION_ML_HANDSON: Fetch packages from PyPI';

GRANT USAGE ON INTEGRATION DETECTION_ML_PYPI_ACCESS TO ROLE DETECTION_ML_ROLE;
