# Privilege Design: Learner Role `DETECTION_ML_ROLE`

[日本語](../../ja/design/privileges.md)

## Purpose of This Document

This document describes the privilege design for running the hands-on with the dedicated `DETECTION_ML_ROLE`.
It separates administrator bootstrap work from the least privileges granted to the learner role. For the actual grants, see `setup/01_admin_setup.sql`.

- Created: 2026-11-10. Last confirmed: 2026-12-01 (00 through 07 completed in both Japanese and English with only `DETECTION_ML_ROLE`). See [`requirements.md`](requirements.md) for supporting official documentation.
- In another account, environment differences such as session policies apply, so verify the GRANT statements and least-privilege execution there.

---

## 1. Policy

| Policy | Rationale |
|---|---|
| **Make `DETECTION_ML_ROLE` own database `DETECTION_ML_STUDY` and all its schemas, including `PUBLIC`.** | A schema owner can create arbitrary objects in that schema. This hands-on creates tables, views, stages, models, Monitors, Experiments, Tasks, Alerts, Streamlit apps, services, `ANOMALY_DETECTION` objects, Datasets, and Code Bundles, so this approach reduces omissions compared with individual `CREATE <type>` grants. It grants no privileges to other databases. |
| **The administrator creates account-level objects (warehouse, Compute Pool, and EAI) and grants only required privileges.** | `CREATE COMPUTE POOL` and `CREATE INTEGRATION` are account privileges. Transferring warehouse or Compute Pool ownership would permit changes to size or node count and could remove cost limits. |
| **Keep account-level privileges to the minimum required.** | Task graphs and Alerts require `EXECUTE TASK` and `EXECUTE ALERT`. Serverless `EXECUTE MANAGED TASK` and `EXECUTE MANAGED ALERT` are not used. |
| **Explicitly grant privileges normally held by PUBLIC.** | Some organizations remove `SNOWFLAKE.CORTEX_USER`, `USE AI FUNCTIONS`, and `VIEW LINEAGE` from PUBLIC. `setup/01_admin_setup.sql` grants all three explicitly to reduce environment differences. `SNOWFLAKE.PYPI_REPOSITORY_USER` (Artifact Repository), which the review app (Streamlit container runtime) needs to install the dependencies in `pyproject.toml`, is granted explicitly for the same reason. |
| **Verify least privilege using a user that has only `DETECTION_ML_ROLE`.** | Notebooks and Code Bundles can run with secondary roles enabled. Verification by a user who has an administrator role could succeed using those privileges. |

---

## 2. Hands-on Operations and Required Privileges

| Module | Operation | Required privilege | Official-documentation basis |
|---|---|---|---|
| 00 Data generation | `CREATE OR REPLACE TABLE` (RAW and FEATURES), `CREATE SCHEMA IF NOT EXISTS` | Schema ownership. `CREATE SCHEMA IF NOT EXISTS` requires `CREATE SCHEMA` on the database even when it already exists, which database ownership provides. | - |
| 01 Unsupervised | `CREATE OR REPLACE SNOWFLAKE.ML.ANOMALY_DETECTION`, `SYSTEM$REFERENCE`, create tables and views | Schema ownership; SELECT on referenced tables and views | Anomaly Detection |
| 01 Unsupervised | LOF ML Job, `job.status`, `job.get_logs()` | USAGE on Compute Pool; `CREATE SERVICE` on the schema that creates the job; USAGE / READ / WRITE on the payload stage; MONITOR on the service | ML Jobs access control |
| 02 Supervised | `Registry.log_model(...)`, `mv.run(...)`, `SHOW VERSIONS IN MODEL`, `MODEL(...)!PREDICT_PROBA` | Schema ownership; warehouse USAGE | Model Registry overview |
| 03 Evaluation | `CREATE OR REPLACE TABLE RESULTS.EVAL_SCORES` | Schema ownership | - |
| 04a AutoEncoder | ML Job, custom-model registration in Registry | Same as 01 and 02. EAI USAGE when using `pip_requirements`. | ML Jobs |
| 04b LLM | `AI_CLASSIFY`, `AI_FILTER(PROMPT(...))`, `AI_COMPLETE`, `AI_COUNT_TOKENS`, table creation and modification | `USE AI FUNCTIONS`, `SNOWFLAKE.CORTEX_USER`. Organizations that use model RBAC need `SNOWFLAKE."CORTEX-MODEL-ROLE-<model>"`. | Privileges and model access for Cortex AI Functions |
| 05 HITL | Create tables, deploy Streamlit, retraining ML Job | `CREATE STREAMLIT` and `CREATE STAGE` on schema; READ on stage; warehouse USAGE; `SYSTEM_COMPUTE_POOL_CPU` USAGE. Retraining Job is the same as 01. | Privileges required to create and use a Streamlit app |
| 06 Feature Store | Register Entity and Feature View; create training data and views | `CREATE VIEW`, `CREATE TAG`, `CREATE TABLE`, `CREATE DATASET`; warehouse USAGE | Feature Store access control model |
| 06 Experiment | Create, run, record metrics for, and delete Experiment | `CREATE EXPERIMENT` on schema; OWNERSHIP of Experiment to delete | Run an experiment |
| 06 Registry | Manage model versions, aliases, and metrics; delete a version | OWNERSHIP of the model | Managing models |
| 06 Task graph | `CREATE TASK ... AFTER`, `ALTER TASK`, `EXECUTE TASK`, query history | Schema ownership; warehouse USAGE; account `EXECUTE TASK` | Introduction to tasks |
| 06 Model Monitor | `CREATE MODEL MONITOR`, suspend, inspect status | `CREATE MODEL MONITOR` on schema; SELECT on source; USAGE on database, schema, warehouse, and model | ML Observability |
| 06 Alert | `CREATE ALERT`, `EXECUTE ALERT`, suspend, inspect status | Account `EXECUTE ALERT`; `CREATE ALERT` on schema; warehouse USAGE; SELECT on tables used in the condition | Setting up alerts |
| 06 Lineage | `SNOWFLAKE.CORE.GET_LINEAGE(...)` | Account `VIEW LINEAGE`; Enterprise Edition or higher | ML Lineage |
| 07 LLMOps | Create and run AI functions, Datasets, and Evaluate / Optimize Experiments | Schema OWNERSHIP (including `CREATE FUNCTION` / `CREATE DATASET` / `CREATE EXPERIMENT`), `SNOWFLAKE.CORTEX_USER`, and `USE AI FUNCTIONS`. Organizations with model RBAC also need application roles for `llama3.1-8b`, `claude-haiku-4-5`, and `claude-sonnet-4-6`. | AI Function Evaluation and Optimization |
| Optional headless execution | `CREATE CODE BUNDLE`, `EXECUTE CODE BUNDLE` | `CREATE CODE BUNDLE` on schema; Code Bundle USAGE; warehouse USAGE and MONITOR; Compute Pool and EAI USAGE | Consult the current official Code Bundle documentation |

That schema OWNERSHIP alone permits creation of `ANOMALY_DETECTION`, `MODEL MONITOR`, and `EXPERIMENT` was confirmed on 2026-11-19, when 00 through 07 completed with `DETECTION_ML_ROLE` (local Jupyter FULL runs; `CODE BUNDLE` also worked in headless execution). Environment differences can apply in another account, so verify it in the account you use.

---

## 3. Administrator Bootstrap Work

An administrator runs `setup/01_admin_setup.sql` once initially. In a personal account, the same person can be both administrator and learner.

| Operation | Why administrator privilege is required | Why it is needed |
|---|---|---|
| `CREATE ROLE DETECTION_ML_ROLE`, grant the role | Role creation and grants are account privileges | Creates the dedicated learner role |
| `CREATE DATABASE DETECTION_ML_STUDY`, schemas, transfer ownership | Do not grant account-wide `CREATE DATABASE` to learners | Creates the dedicated workspace |
| `CREATE WAREHOUSE DETECTION_ML_WH` (XSMALL, `AUTO_SUSPEND = 60`) | `CREATE WAREHOUSE` is an account privilege | Used for SQL, Snowpark, inference, Tasks, Alerts, and Monitors |
| `CREATE COMPUTE POOL DETECTION_ML_POOL` (CPU) | `CREATE COMPUTE POOL` is an account privilege | Used for notebooks and ML Jobs |
| `CREATE EXTERNAL ACCESS INTEGRATION DETECTION_ML_PYPI_ACCESS` (optional) | `CREATE INTEGRATION` is an account privilege | Required for `pip install` and ML Job `pip_requirements`; unnecessary when preinstalled packages suffice |
| `GRANT EXECUTE TASK ON ACCOUNT` | Account-level privilege | Runs Task graphs |
| `GRANT EXECUTE ALERT ON ACCOUNT` | Only ACCOUNTADMIN can grant it | Creates and runs Alerts |
| `GRANT DATABASE ROLE SNOWFLAKE.CORTEX_USER`, `GRANT USE AI FUNCTIONS ON ACCOUNT` | ACCOUNTADMIN is required to administer AI functions | Uses Cortex AI functions |
| Grant model application role (only when applicable) | Model access control is administered by an administrator | Provides access to the 04b `AI_COMPLETE` model and to `llama3.1-8b`, `claude-haiku-4-5`, and `claude-sonnet-4-6` in 07 |
| `GRANT VIEW LINEAGE ON ACCOUNT` | Account-level privilege | Displays lineage in 06 |
| API Integration for creating a Workspace from Git (optional) | `CREATE API INTEGRATION` is an account privilege | Used when importing the material from the public repository |

---

## 4. Privileges Granted to the Learner Role

| Target | Privilege | Why it is needed |
|---|---|---|
| Database `DETECTION_ML_STUDY` | OWNERSHIP | Schema creation and cleanup within the database |
| All schemas (`RAW`, `FEATURES`, `MODELS`, `RESULTS`, `REVIEW`, `MONITORING`, `PIPELINES`, `PUBLIC`) | OWNERSHIP | Creates objects in schemas. ML Jobs create services in the current schema, so `PUBLIC` is included. |
| Stages in the database | OWNERSHIP | Uses ML Job payloads and Streamlit source. |
| Warehouse `DETECTION_ML_WH` | USAGE, MONITOR, OPERATE | Execute SQL, Tasks, Alerts, and Monitors; inspect status; stop and resume; headless execution. |
| Compute Pool `DETECTION_ML_POOL` | USAGE, MONITOR, OPERATE | Execute Notebook services and ML Jobs; inspect status; stop and resume. |
| Compute Pool `SYSTEM_COMPUTE_POOL_CPU` | USAGE | Runs Streamlit. |
| EAI `DETECTION_ML_PYPI_ACCESS` | USAGE (when created) | Obtains packages for Notebook services and ML Jobs. |
| Account | `EXECUTE TASK`, `EXECUTE ALERT` | Runs Task graphs and Alerts. |
| Account | `USE AI FUNCTIONS`, `VIEW LINEAGE` | Uses Cortex AI functions and Lineage. |
| `SNOWFLAKE` database (optional) | `SNOWFLAKE.USAGE_VIEWER` database role, or `GRANT IMPORTED PRIVILEGES ON DATABASE SNOWFLAKE` | An administrator grants this only when the 07 cost cell must read `ACCOUNT_USAGE` Experiment and AI-function usage history. Current `setup/` does not grant it. If permission or history is unavailable, the cell prints guidance and continues. |
| Database role | `SNOWFLAKE.CORTEX_USER`, `SNOWFLAKE.PYPI_REPOSITORY_USER` | Cortex AI functions, and installing the dependencies of the review app (Streamlit) through Artifact Repository. |

### Current Bootstrap Configuration

`setup/01_admin_setup.sql` does not transfer ownership of the warehouse or Compute Pool to the learner role. It grants USAGE, MONITOR, and OPERATE instead. Learners can use, inspect, stop, and resume them, but cannot change warehouse size or Compute Pool node configuration.

The `DETECTION_ML_POOL` Compute Pool has `MAX_NODES = 3`. Streamlit is deployed on `SYSTEM_COMPUTE_POOL_CPU`, so it does not occupy a node in the dedicated pool. EAI is optional and is created only when required with `setup/01a_admin_pypi_access.sql`.

### Privileges Intentionally Not Granted

| Privilege | Why it is not granted |
|---|---|
| OWNERSHIP / MODIFY of warehouse or Compute Pool | Would permit changing size, node count, or instance type and removing cost limits. |
| Account `CREATE DATABASE`, `CREATE WAREHOUSE`, `CREATE COMPUTE POOL`, `CREATE INTEGRATION` | Could affect other projects; an administrator creates them. |
| `EXECUTE MANAGED TASK`, `EXECUTE MANAGED ALERT` | Tasks and Alerts run on a warehouse. |
| `IMPERSONATE`, `MANAGE GRANTS`, account `APPLY TAG` | Not used by this hands-on. |

---

## 5. Workspace Selection

| Option | Required privilege | Benefit | Caveat |
|---|---|---|---|
| **Personal Workspace** (manual setup; use it to avoid secondary-role restrictions) | No additional privilege (Compute Pool and warehouse USAGE) | Not affected by session policies that restrict secondary roles. The learner can deploy Streamlit personally. | Files cannot be shared directly with others. |
| Shared Workspace (default of the one-command setup) | OWNERSHIP on the schema with the Workspace, or USAGE plus `CREATE WORKSPACE`. Recipients need database USAGE and Workspace READ / WRITE. | Can distribute the same files to multiple learners. | A session policy that prohibits secondary roles prevents notebook execution. Only the Workspace owner role can deploy Streamlit. `COMMIT`, upload, and deletion are immediately shared. |

How to choose and the Publish caution are described in [notebooks/en/README.md](../../../notebooks/en/README.md#which-workspace-to-use).

---

## 6. Example GRANT Statements

```sql
-- Run by an administrator. Object creation and collision detection are omitted.
USE ROLE ACCOUNTADMIN;

CREATE ROLE IF NOT EXISTS DETECTION_ML_ROLE COMMENT = 'DETECTION_ML_HANDSON: learner role';
GRANT ROLE DETECTION_ML_ROLE TO ROLE SYSADMIN;
GRANT ROLE DETECTION_ML_ROLE TO USER IDENTIFIER($HANDSON_USER);

GRANT OWNERSHIP ON DATABASE DETECTION_ML_STUDY TO ROLE DETECTION_ML_ROLE COPY CURRENT GRANTS;
GRANT OWNERSHIP ON ALL SCHEMAS IN DATABASE DETECTION_ML_STUDY TO ROLE DETECTION_ML_ROLE COPY CURRENT GRANTS;
GRANT OWNERSHIP ON ALL STAGES IN DATABASE DETECTION_ML_STUDY TO ROLE DETECTION_ML_ROLE COPY CURRENT GRANTS;
-- Objects that already exist are moved to the participant role too (0 objects in a fresh environment).
-- Objects created while running notebooks or SQL as ACCOUNTADMIN are owned by ACCOUNTADMIN, and `DETECTION_ML_ROLE` cannot see them.
-- This is why the review app (owner's rights) and ML functions that cannot use secondary roles fail with "does not exist or not authorized". Re-running repairs it.
GRANT OWNERSHIP ON ALL TABLES IN DATABASE DETECTION_ML_STUDY TO ROLE DETECTION_ML_ROLE COPY CURRENT GRANTS;
-- VIEWS / FUNCTIONS / MODELS / EXPERIMENTS / DATASETS / MODEL MONITORS / ALERTS / TASKS take the same form (see setup/01_admin_setup.sql).

GRANT USAGE, MONITOR, OPERATE ON WAREHOUSE DETECTION_ML_WH TO ROLE DETECTION_ML_ROLE;
GRANT USAGE, MONITOR, OPERATE ON COMPUTE POOL DETECTION_ML_POOL TO ROLE DETECTION_ML_ROLE;
GRANT USAGE ON COMPUTE POOL SYSTEM_COMPUTE_POOL_CPU TO ROLE DETECTION_ML_ROLE;

-- Create EAI in a separate script (setup/01a_admin_pypi_access.sql) and grant it only when package retrieval is required.
-- GRANT USAGE ON INTEGRATION DETECTION_ML_PYPI_ACCESS TO ROLE DETECTION_ML_ROLE;
-- Artifact Repository (built-in PyPI mirror) for the dependencies of the review app (Streamlit).
GRANT DATABASE ROLE SNOWFLAKE.PYPI_REPOSITORY_USER TO ROLE DETECTION_ML_ROLE;

GRANT EXECUTE TASK ON ACCOUNT TO ROLE DETECTION_ML_ROLE;
GRANT EXECUTE ALERT ON ACCOUNT TO ROLE DETECTION_ML_ROLE;

GRANT USE AI FUNCTIONS ON ACCOUNT TO ROLE DETECTION_ML_ROLE;
GRANT DATABASE ROLE SNOWFLAKE.CORTEX_USER TO ROLE DETECTION_ML_ROLE;
GRANT VIEW LINEAGE ON ACCOUNT TO ROLE DETECTION_ML_ROLE;
```

### SQL for Verification

```sql
SHOW GRANTS TO ROLE DETECTION_ML_ROLE;
SHOW FUTURE GRANTS IN DATABASE DETECTION_ML_STUDY;

USE ROLE DETECTION_ML_ROLE;
USE SECONDARY ROLES NONE;
```

### Least-Privilege Verification

1. Create a test user with only `DETECTION_ML_ROLE` and PUBLIC. Set `DEFAULT_ROLE = DETECTION_ML_ROLE`; do not configure secondary roles.
2. Run a notebook in a personal Workspace as that user. For optional headless execution, consult the current official Code Bundle documentation.
3. If a privilege error occurs, add the operation and needed privilege to this document before granting the minimum additional privilege. Remove unneeded privileges and rerun when they are found.
4. Record both successful and rejected operations.

---

## 7. Operational Notes

| Note | Response |
|---|---|
| Secondary roles might contain administrator privileges, causing unintended writes to succeed | Verify with a dedicated user and combine with `USE SECONDARY ROLES NONE`. |
| `EXPERIMENT` does not support FUTURE grants | Make the learner role the owner. For a read-only role, run `GRANT USAGE ON ALL EXPERIMENTS` after creating Experiments. |
| Streamlit runs with owner privileges | When sharing with other roles, verify that viewer saves also execute with owner privileges. |
| Notebook services are created in a personal database | `CREATE SERVICE` in `DETECTION_ML_STUDY` is not needed for notebooks, but is required for ML Jobs. |
| Feature Store consumer privileges | Views need SELECT + REFERENCES; Dynamic Tables need SELECT + MONITOR. |

---

## 8. Official Documentation Referenced

- ML Jobs access control: https://docs.snowflake.com/en/developer-guide/snowflake-ml/ml-jobs/access-control-requirements
- Notebook compute and governance: https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-compute-setup
- Shared Workspaces: https://docs.snowflake.com/en/user-guide/ui-snowsight/workspaces-shared
- Feature Store access control: https://docs.snowflake.com/en/developer-guide/snowflake-ml/feature-store/rbac
- Model Registry privileges: https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/overview
- ML Observability privileges: https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/model-observability
- Anomaly Detection privileges: https://docs.snowflake.com/en/user-guide/ml-functions/anomaly-detection
- Cortex AI Functions privileges: https://docs.snowflake.com/en/user-guide/snowflake-cortex/aisql-privileges-and-access
- Streamlit privileges: https://docs.snowflake.com/en/developer-guide/streamlit/object-management/privileges
- Task security: https://docs.snowflake.com/en/user-guide/tasks-intro
- Alert privileges: https://docs.snowflake.com/en/user-guide/alerts
- ML Lineage: https://docs.snowflake.com/en/developer-guide/snowflake-ml/ml-lineage
- EXECUTE CODE BUNDLE privileges: https://docs.snowflake.com/en/sql-reference/sql/execute-code-bundle
