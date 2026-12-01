# Feature Availability and Prerequisites

[日本語](../../ja/design/requirements.md)

## Purpose of This Document

This document is a reference for people using this hands-on to check required Snowflake capabilities, account configuration, and constraints in advance. It incorporates official-documentation research from 2026-11-10, the environment rebuild and verification on **2026-11-19**, and the local FULL re-run on 2026-12-01. Availability can change, so also check the official documentation before use.

- Terminology: “GA” means Generally Available; “Preview” means preview; “Not verified” means this research did not obtain evidence. “No Preview label” means the page does not label it Preview, but no GA announcement was found.
- For privilege details see [`privileges.md`](privileges.md). For optional browser-free verification, consult the current official Code Bundle documentation.

---

## 1. Capability and Prerequisite Summary

| Capability | Status (2026-11-10) | Requirements | Notes | Official documentation |
|---|---|---|---|---|
| Workspaces (Snowsight) | GA (2025-09-11). Shared Workspaces also GA (2026-01-20). | To create a shared Workspace: schema OWNERSHIP, or USAGE plus `CREATE WORKSPACE` | If an account session policy prohibits secondary roles, **notebooks cannot execute in a shared Workspace**. | https://docs.snowflake.com/en/user-guide/ui-snowsight/workspaces-shared |
| Notebooks in Workspaces | GA. All commercial AWS, Azure, and GCP regions. | Compute Pool USAGE (`ALLOWED_SPCS_WORKLOAD_TYPES` must include NOTEBOOK; default is ALL); warehouse USAGE | `.ipynb` runs only in Container Runtime (Compute Pool). A Notebook service is created **per user** in a personal database and occupies one node. **Default idle timeout is 24 hours.** | https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-compute-setup |
| Reference: Legacy Notebooks | Being retired | - | Cannot be created in accounts created after April 2026. Cannot run or be edited from November 2026. The `snow notebook` command is also Legacy-only and deprecated. | https://docs.snowflake.com/en/developer-guide/snowflake-cli/command-reference/notebook-commands/overview |
| Compute Pool (Snowpark Container Services) | GA. Commercial AWS, Azure, and GCP regions, with some exceptions. | Account `CREATE COMPUTE POOL` to create (normally administrator); USAGE to use | Accounts automatically provide `SYSTEM_COMPUTE_POOL_CPU` / `SYSTEM_COMPUTE_POOL_GPU`. **Trial availability is unverified** (section 3). | https://docs.snowflake.com/en/developer-guide/snowpark-container-services/overview |
| Add packages (External Access Integration) | GA | Administrator creates EAI (`SNOWFLAKE.EXTERNAL_ACCESS.PYPI_RULE`) and grants USAGE | **Trial accounts cannot use external network access.** Use Artifact Repository or runtime-preinstalled packages instead. | https://docs.snowflake.com/en/user-guide/admin-trial-account |
| Add packages (Artifact Repository: `snowflake.snowpark.pypi_shared_repository`) | Preview (as labeled in Notebooks package-management UI) | Database role `SNOWFLAKE.PYPI_REPOSITORY_USER` (granted to PUBLIC by default) | Selected when creating a Notebook service. When selected, installation through EAI is not used. Trial availability is unverified. | https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-artifact-repositories |
| Container Runtime preinstalled packages | - | - | CPU Container Runtime 3.0 (2026-10-27) includes `plotly 7.1.0`, `xgboost 3.3.0`, `torch 2.13.0+cpu`, `scikit-learn 1.9.1`, `lightgbm 4.7.0`, and `snowflake-ml-python 2.5.0` (Python 3.12). Releases are applied gradually. | https://docs.snowflake.com/en/developer-guide/container-runtime/release-notes |
| ML Jobs (`snowflake.ml.jobs`) | GA (2025-08-12) | `snowflake-ml-python` 1.26.0 or higher; DB and schema USAGE; schema `CREATE SERVICE`; Compute Pool USAGE; stage USAGE (or `CREATE STAGE`) | `pip_requirements` requires EAI. SQL submission through a Code Bundle (`type: ml`) is Preview. | https://docs.snowflake.com/en/developer-guide/snowflake-ml/ml-jobs/access-control-requirements |
| Feature Store | GA (2024-09-25, all regions) | Producer: schema `CREATE VIEW` / `CREATE DYNAMIC TABLE` / `CREATE TAG` / `CREATE TABLE` / `CREATE DATASET`; warehouse USAGE | Database roles cannot manage privileges. Internally uses tags (object tags are Enterprise functionality, so **Standard Edition availability is unverified**). | https://docs.snowflake.com/en/developer-guide/snowflake-ml/feature-store/rbac |
| Experiment Tracking (`snowflake.ml.experiment`) | GA (2026-02-19) | `snowflake-ml-python` 1.19.0 or higher; schema `CREATE EXPERIMENT` | View results in Snowsight: AI & ML » Experiments. Module 07 additionally uses SQL `EXPERIMENT`; see §6.5 for its separately checked page status. | https://docs.snowflake.com/en/developer-guide/snowflake-ml/experiments |
| Model Registry (versions, aliases, metrics) | GA (2024-05-03) | Schema `CREATE MODEL`. Inference only requires model USAGE. | An alias maps to one version. Metadata including metrics is limited to 100 KB per version. **Tags are object tags (Enterprise functionality).** | https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/overview |
| Model Monitor (`CREATE MODEL MONITOR`) | No Preview label (GA announcement not found) | Schema `CREATE MODEL MONITOR`; source SELECT; DB, schema, warehouse, and model USAGE | Timestamp must be `TIMESTAMP_NTZ`; prediction and label columns must be NUMBER. NULL/NaN or probabilities outside 0-1 cause failure or suspension. Baselines cannot be added later (recreate the Monitor). Aggregation is daily. Limit: 250 per account. Creation, updates, and the Snowsight dashboard use a warehouse. | https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/model-observability |
| `SNOWFLAKE.ML.ANOMALY_DETECTION` | No Preview label (GA announcement not found) | Schema `CREATE SNOWFLAKE.ML.ANOMALY_DETECTION` | Supply training data using `SYSTEM$REFERENCE` and similar mechanisms because functions do not access data by default. Autocommit is required. | https://docs.snowflake.com/en/user-guide/ml-functions/anomaly-detection |
| Cortex AI functions (`AI_CLASSIFY` / `AI_FILTER` / `AI_COMPLETE`) | GA (2025-11-04) | Account `USE AI FUNCTIONS` plus database role `SNOWFLAKE.CORTEX_USER` (both granted to PUBLIC by default) | **Self-service trials disable AI capabilities until a credit card is registered.** `AI_CLASSIFY` / text `AI_FILTER` are available in major regions including Tokyo and cross-region. | https://docs.snowflake.com/en/user-guide/snowflake-cortex/aisql-privileges-and-access |
| `AI_COUNT_TOKENS` | GA (2026-01-27) | Same as above | Can be called from every region even when a model is not local. | https://docs.snowflake.com/en/sql-reference/functions/ai_count_tokens |
| Cross-region inference (`CORTEX_ENABLED_CROSS_REGION`) | GA | Account parameter (ACCOUNTADMIN) | The default varies by account (organizations created after 2026-03-09 use `ANY_REGION`; older organizations can use same-cloud-and-region values, among others). Data is not stored; billing is in the account region. | https://docs.snowflake.com/en/user-guide/snowflake-cortex/cross-region-inference |
| `llama3.3-70b` model (04b `AI_COMPLETE`) | GA (`SHOW CORTEX BASE MODELS`) | - | Runs in-region only in AWS US West 2. Cross-region requires `ANY_REGION` / `AWS_GLOBAL` / `AWS_US`. It cannot be used in Japanese accounts with `AWS_JP`, `AWS_APJ`, or `DISABLED` (see §2.4 below). | https://docs.snowflake.com/en/user-guide/snowflake-cortex/aisql-regional-availability |
| Streamlit in Snowflake (Container Runtime) | GA (2026-03-09; commercial regions; government and China regions differ) | Schema `CREATE STREAMLIT`; warehouse USAGE; Compute Pool USAGE; READ on source stage | `RUNTIME_NAME = 'SYSTEM$ST_CONTAINER_RUNTIME_PY3_11'` (Python 3.11). Runs with owner privileges. `SYSTEM_COMPUTE_POOL_CPU` supports three apps per node; other pools allocate one node per app. Stops after viewers are inactive for three days. | https://docs.snowflake.com/en/developer-guide/streamlit/app-development/runtime-environments |
| Streamlit in Workspaces (deployment from Workspace) | No Preview label (status unverified) | Compute Pool USAGE; account default Compute Pool configuration; user's default warehouse; `CREATE STREAMLIT` at destination | In a shared Workspace, only the Workspace owner role can deploy. A development app releases its node after 3 hours of inactivity. | https://docs.snowflake.com/en/developer-guide/streamlit/streamlit-in-workspaces/streamlit-in-workspaces-overview |
| Task graph (SQL `CREATE TASK ... AFTER`) | No Preview label | Schema `CREATE TASK`; warehouse USAGE; **account `EXECUTE TASK`** (or `EXECUTE MANAGED TASK` for serverless) | This hands-on uses SQL definitions. The Python API is `snowflake.core.task.dagv1` (`DAG` / `DAGTask` / `DAGOperation`), not `snowflake.core.task.dag`. | https://docs.snowflake.com/en/user-guide/tasks-intro |
| Alert (`CREATE ALERT` / `EXECUTE ALERT`) | No Preview label | **Account `EXECUTE ALERT` (only ACCOUNTADMIN can grant it)**; schema `CREATE ALERT`; warehouse USAGE (or `EXECUTE MANAGED ALERT` for serverless); SELECT on condition sources | Using INSERT into a table rather than notifications requires no notification integration. | https://docs.snowflake.com/en/user-guide/alerts |
| ML Lineage (`SNOWFLAKE.CORE.GET_LINEAGE`) | GA (data lineage, 2025-02) | **Enterprise Edition or higher**; `VIEW LINEAGE` (granted to PUBLIC by default) | `snowflake-ml-python` 1.6.0 or higher. | https://docs.snowflake.com/en/developer-guide/snowflake-ml/ml-lineage |
| Code Bundles (headless notebook execution; formerly Notebook Project) | Compute Pool execution GA. Warehouse execution, `type: ml`, inline `WITH SPECIFICATION`, CLI / Python API / REST API Preview. | Schema `CREATE CODE BUNDLE`; Code Bundle USAGE; warehouse USAGE and MONITOR; Compute Pool USAGE; EAI USAGE | Optional verification method. Consult the current official Code Bundle documentation before use. | https://docs.snowflake.com/en/developer-guide/code-bundles/code-bundles |

### Account Prerequisites

| Item | Conclusion | Basis |
|---|---|---|
| Edition | **Enterprise Edition or higher is recommended.** ML Lineage (06) requires Enterprise. Feature Store and Model Registry tags may depend on object tags (Enterprise functionality); Standard Edition availability is unverified. | Enterprise labels on ML Lineage and object-tagging documentation |
| Region | Commercial AWS, Azure, or GCP region. To use `llama3.3-70b` for 04b, use AWS US West 2 or set cross-region to `ANY_REGION` / `AWS_GLOBAL` / `AWS_US`; otherwise change the notebook parameter's model. | Section 2.4 |
| Trial accounts | **Probably cannot complete without changes.** EAI is unavailable and AI capabilities are disabled until a credit card is registered. Snowpark Container Services tutorials state that trial accounts are unsupported; Compute Pool availability itself is unverified. | Section 3 |
| Administrator | ACCOUNTADMIN is needed only for initial setup: role, Compute Pool, EAI, and grants of `EXECUTE TASK` / `EXECUTE ALERT`. | [`privileges.md`](privileges.md) |
| Secondary roles | When using a shared Workspace, the session policy must permit secondary roles. | Notebooks in Workspaces limitations |

---

## 2. Capability Details

### 2.1 Workspaces and Notebooks in Workspaces

- `.ipynb` runs only in Container Runtime (Compute Pool). The primary path therefore **requires Compute Pool USAGE**. Warehouse Runtime is for Legacy Notebooks, scheduled execution of Workspace Python files (`.py`), and Code Bundle warehouse execution. Sources: https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/python-files-in-workspaces and https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-migrate
- A Notebook service is created per user in a personal database (PDB). One service occupies one Compute Pool node, incurring credits while RUNNING. Stopping it discards in-memory state, installed packages, files written to the Workspace filesystem, and `/tmp`.
- The default idle timeout is 24 hours. Select a short timeout (for example, 30-60 minutes) when creating the service. `NOTEBOOK_VNEXT_IDLE_TIMEOUT_OPTIONS_MINUTES` can be configured by ACCOUNTADMIN, but affects the entire account and is not required for this hands-on.
- A shared Workspace cannot execute a notebook when session policy prohibits secondary roles. The one-command setup creates a shared Workspace, and the manual setup uses a personal Workspace. How to choose is described in [notebooks/en/README.md](../../../notebooks/en/README.md#which-workspace-to-use).
- Shared Workspace file privileges are READ, WRITE, and OWNERSHIP. File privileges do not grant data or compute access; each person executes with their own privileges. Upload, rename, delete, and move/copy operations are immediately shared; `COMMIT` can overwrite another person's changes.
- Python cell output is limited to 20 MB. Changes to imported `.py` files require a kernel restart unless `%autoreload` is used. If execution context (database/schema) or warehouse is not configured, table display and cell references might not work correctly.

### 2.2 Compute Pools and Packages

- Every account provides `SYSTEM_COMPUTE_POOL_CPU` and `SYSTEM_COMPUTE_POOL_GPU`. A dedicated pool per role makes usage visible by role.
- A Notebook service uses one node, and an ML Job submitted from a notebook uses at least one node. This hands-on deploys Streamlit to `SYSTEM_COMPUTE_POOL_CPU` so it does not occupy a dedicated-pool node. The dedicated pool has `MAX_NODES = 3`.
- The CPU edition of Container Runtime 3.0 preinstalls `plotly`, `xgboost`, `torch`, and `scikit-learn`. Depending on the runtime version, `requirements.txt` installation may be unnecessary. EAI or Artifact Repository is needed to install pinned versions.
- The optional local development and verification environment targets Python 3.11 only (`requires-python` in `pyproject.toml` is `>=3.11,<3.12`). Python 3.12 resolves other numpy and xgboost versions than `uv.lock`, so it was not verified.
- `requirements.txt` pins `xgboost` 3.2.0 and `plotly` 7.1.0 but does not pin `torch`, because the Container Runtime preinstalls `torch 2.13.0+cpu`. `pyproject.toml` (for local use) pins `torch` 2.15.0. The verified `torch` versions are 2.15.0 locally and 2.13.0+cpu in the ML Job. The Container Runtime preinstalls `xgboost` 3.3.0, so running `pip install -r requirements.txt` replaces it with 3.2.0. It is normally unnecessary.
- When both EAI and Artifact Repository are specified, packages are installed only through Artifact Repository. Installing packages from an external stage is not supported.

### 2.3 ML Jobs

- ML Jobs became GA on 2025-08-12 and require `snowflake-ml-python` 1.26.0 or newer.
- Running in an existing environment requires DB and schema USAGE, `CREATE SERVICE` on the schema creating the Job, Compute Pool USAGE, payload-stage USAGE, and privileges on data and warehouse used.
- Jobs (services) are created in the session's current DB and schema. This hands-on has the learner role own `PUBLIC` as well.
- Adding packages through `pip_requirements` requires EAI. The retraining ML Job of 05 pins `xgboost==3.2.0` and `snowflake-ml-python==2.7.0` only when the EAI `DETECTION_ML_PYPI_ACCESS` exists (`common/jobs.py`); without the EAI it runs with the packages preinstalled in the container. `job.result()` waits for completion and raises an exception on failure.

### 2.4 Cortex AI Functions and Models

- Cortex AI functions require both account `USE AI FUNCTIONS` (or `USE AI FUNCTION <name>` per function) and database role `SNOWFLAKE.CORTEX_USER` (or `AI_FUNCTIONS_USER`). Both are granted to PUBLIC by default, but may have been revoked by an administrator.
- As of 2026-11-10, `llama3.3-70b` is GA. It is available in-region only in `AWS_US_WEST_2`; cross-region requires `ANY_REGION`, `AWS_GLOBAL`, or `AWS_US`. It is unavailable in Tokyo and other Japanese accounts using `DISABLED`, `AWS_JP`, or `AWS_APJ`.
- GA models usable with `AWS_JP` include `claude-sonnet-4-6`, `claude-sonnet-4-5`, `claude-haiku-4-5`, `mistral-large3`, and `qwen3-32b`. `llama3.1-8b` is a GA text-generation model available in the Tokyo region. In 04b, `LLM_MODEL` is configurable, with guidance for model availability and configuration when a selected model is unavailable.
- `AI_CLASSIFY` and text `AI_FILTER` are available in major regions including Tokyo and through cross-region inference. Models are retired through Legacy then End of life, so check availability if one cannot be used.

### 2.5 Workspace Runtime Verification (2026-11-19)

The 2026-11-19 verification created Notebook Projects as `DETECTION_ML_ROLE` without extra grants and ran them using `EXECUTE NOTEBOOK PROJECT`, `RUNTIME 'V3-CPU-PY3.12'`, Compute Pool `DETECTION_ML_POOL`, and Warehouse `DETECTION_ML_WH`. Japanese modules 00-07 all succeeded; English modules 04a, 04b, and 07 succeeded. English 00-03, 05, and 06 were not run through this Workspace route. The runtime probe reported Python 3.12.16, `snowflake-ml-python` 2.5.0, and `xgboost` 3.3.0.

Notebook Project objects are now called Code Bundles. The older Notebook Project syntax is an optional CI-style way to execute notebooks headlessly; see the [official `EXECUTE NOTEBOOK PROJECT` reference](https://docs.snowflake.com/en/sql-reference/sql/execute-notebook-project). `RUNTIME 'V3-CPU-PY3.12'` worked, while `'V3.0-CPU-PY3.12'` did not, as observed on 2026-11-19. The executed cell outputs cannot be retrieved through SQL, so this verifies completion but not output-value equality. Interactive browser operation in Snowsight remains unverified.

### 2.6 Feature Store, Experiment Tracking, Model Registry, Model Monitor, and Lineage

- A Feature Store producer needs `CREATE VIEW`, `CREATE DYNAMIC TABLE`, `CREATE TAG`, `CREATE TASK`, `CREATE TABLE`, `CREATE DATASET`, and warehouse USAGE. This hands-on uses externally managed (view) Feature Views, so Dynamic Table OPERATE is unnecessary.
- Experiment Tracking requires schema `CREATE EXPERIMENT`. `EXPERIMENT` does not support FUTURE grants, which does not affect this hands-on because the learner role owns it.
- Model Registry creation requires `CREATE MODEL`. Object tags and their privileges are necessary if tags are used, but this hands-on's per-version record uses `set_metric`, so it does not rely on tags.
- Model Monitor source and baseline configuration cannot be altered; recreate the Monitor to change them. Data retention for Monitor data was not verified.
- ML Lineage requires Enterprise Edition or higher and `VIEW LINEAGE`.

### 2.7 Streamlit in Snowflake

- Container Runtime became GA on 2026-03-09. Use Python 3.11 and Streamlit 1.50 or higher; adding dependencies requires EAI. Apps run with owner privileges, and all viewers share one instance.
- Deploy with SQL: `CREATE STREAMLIT ... FROM '@stage/...' RUNTIME_NAME = 'SYSTEM$ST_CONTAINER_RUNTIME_PY3_11' COMPUTE_POOL = ... QUERY_WAREHOUSE = ...`.
- If the app source has neither `pyproject.toml` nor `requirements.txt`, the container runtime fails while installing dependencies and the app does not start (log: `Could not find a pyproject.toml or requirements.txt in the project folder`; confirmed on a real account on 2026-12-01).
- This hands-on's review app ships `review_app/pyproject.toml` (`streamlit[snowflake]`), attaches the built-in PyPI mirror (Artifact Repository `snowflake.snowpark.pypi_shared_repository`), and runs on `SYSTEM_COMPUTE_POOL_CPU`, so no EAI is needed. Attaching the Artifact Repository requires `SNOWFLAKE.PYPI_REPOSITORY_USER`, which `setup/01_admin_setup.sql` grants.

### 2.8 Task Graphs and Alerts

- Creating a Task requires schema `CREATE TASK` and warehouse USAGE; execution requires account `EXECUTE TASK`. Serverless tasks needing `EXECUTE MANAGED TASK` are not used.
- Resume child Tasks first, then execute the root with `EXECUTE TASK ... USING CONFIG`. `SUSPEND_TASK_AFTER_NUM_FAILURES` can be configured only on the root Task.
- Creating and executing an Alert requires account `EXECUTE ALERT`, schema `CREATE ALERT`, warehouse USAGE, and SELECT privileges on condition sources. Only ACCOUNTADMIN can grant `EXECUTE ALERT`.

---

## 3. Trial Account Availability

| Item | Conclusion | Basis |
|---|---|---|
| External network access (EAI) | **Unavailable** | “Current limitations for trial accounts” lists external network access. |
| Cortex AI functions | **Disabled by default.** Registering a credit card enables them while the trial continues. | Trial accounts documentation |
| Compute Pool / Notebooks in Workspaces / ML Jobs | **Unverified.** An SPCS tutorial prerequisites section says trial accounts are not supported, but the trial limitation list does not list SPCS. | https://docs.snowflake.com/en/developer-guide/snowpark-container-services/tutorials/common-setup and https://docs.snowflake.com/en/user-guide/admin-trial-account |
| Artifact Repository | Unverified | - |
| Enterprise capabilities (Lineage, tags) | Available when Enterprise is selected at trial creation. | Trial account documentation |

In trial accounts, EAI is unavailable and AI functions are disabled until a credit card is registered. Compute Pool availability was unverified as of November 2026. Even with `RUN_MODE = "LIGHT"`, 04b (LLM) and Compute Pool processing might not run.

---

## 4. Preview Capabilities and Alternatives

| Preview capability | Use in this hands-on | Alternative |
|---|---|---|
| Artifact Repository (packages) | Optional, for environments without trial or EAI support | Use preinstalled runtime versions or EAI. |
| Code Bundle CLI (`snow bundle`), Python API, REST API, `WITH SPECIFICATION` | Not used | SQL `CREATE CODE BUNDLE` / `EXECUTE CODE BUNDLE` and `code_bundle.yml`. |
| Code Bundle warehouse execution, `type: ml` | Not used | GA Compute Pool execution and GA `snowflake.ml.jobs`. |
| Streamlit restricted caller's rights | Not used | Owner's rights (default). [`troubleshooting.md`](../troubleshooting.md) describes that review-result writes use owner privileges. |
| Model Registry `model_init_once`, and similar | Not used | - |

For Model Monitor, `ANOMALY_DETECTION`, Task, Alert, and Streamlit in Workspaces, the documentation has no Preview label but this research did not identify a GA announcement. This material does not assert GA / Preview status; it only records that the capabilities were available as of November 2026. If Model Monitor is unavailable, use SQL PSI and Recall monitoring through `MONITORING.METRIC_HISTORY` and the `CHECK_DRIFT` Task.

The GA / Preview status of the SQL `CREATE/EXECUTE EXPERIMENT` (serverless Experiments) that 07 uses is also not shown on the official pages (§6.5). Optimize has no built-in substitute, so check the latest official documentation and the 2026-11-19 run record before use.

---

## 5. Handling in This Hands-on

| Finding | Impact | Response in this hands-on |
|---|---|---|
| `llama3.3-70b` is unavailable with `AWS_JP` / `AWS_APJ` / `DISABLED` | 04b `AI_COMPLETE` fails | **Implemented.** 04b and `common/llm_guard.py` direct learners to change `LLM_MODEL`, list available models, and check cross-region configuration. |
| Trials do not provide EAI and disable AI capabilities by default | Package installation and LLM processing may be unavailable | **Implemented.** EAI is separated into optional `setup/01a_admin_pypi_access.sql`. README documents trial constraints. |
| Container Runtime 3.0 preinstalls major packages | Some environments run without EAI | **Implemented.** EAI is optional; learners first check packages in their runtime. |
| Notebook service default idle timeout is 24 hours | Compute Pool charges may continue unnecessarily | **Implemented.** README and notebooks instruct learners to choose a short idle timeout and stop services after use. |
| Session policies can prohibit secondary roles in shared Workspaces | Shared environments may not reproduce | **Implemented.** The one-command setup uses a shared Workspace and the manual setup uses a personal Workspace; if secondary-role restrictions prevent use of the shared Workspace, copy it to a personal Workspace ([notebooks/en/README.md](../../../notebooks/en/README.md#which-workspace-to-use)). |
| Legacy Notebooks cannot run | Older CLI or SQL methods fail | **Implemented.** Uses Workspace Notebooks and Code Bundles, not `EXECUTE NOTEBOOK` or `snow notebook execute`. |
| Running Notebook, ML Job, Streamlit, and Code Bundle together on one Pool can queue work | Affects duration and required nodes | **Implemented.** Dedicated Pool uses `MAX_NODES = 3`; Streamlit uses `SYSTEM_COMPUTE_POOL_CPU`. |
| ML Lineage requires Enterprise; tags may also be edition-dependent | Parts of 06 may be unavailable | **Not implemented (documented constraint).** Enterprise Edition or higher is recommended; omit Lineage confirmation if unavailable. |
| Notebook Project / Code Bundle can run notebooks headlessly but enables default and all secondary roles | Least-privilege verification could inadvertently use admin privileges | **The 2026-11-19 verification covered the legacy Notebook Project SQL syntax** with only `DETECTION_ML_ROLE`. Consult the current official documentation before using the newer Code Bundle path. |
| Alerts require administrator-granted `EXECUTE ALERT` | Alert creation and execution can fail | **Implemented.** `setup/01_admin_setup.sql` grants `EXECUTE ALERT`. |

---

## 6. Items Not Yet Verified (Check Before Use)

1. Whether Compute Pools, Notebooks in Workspaces, ML Jobs, and Artifact Repository can be used in trial accounts.
2. Whether Standard Edition supports Feature Store (internal tags), Experiment Tracking, and Model Monitor.
3. Explicit GA / Preview labeling for Model Monitor, `ANOMALY_DETECTION`, Task, Alert, and Streamlit in Workspaces.
4. Model Monitor data-retention period.
5. Whether secondary roles are active in a Notebook session in a personal Workspace.
6. Preinstalled packages varying by runtime version in Workspace Notebook services.
7. Whether the API Integration used to create a Workspace from Git works in trial accounts.

The item previously listed as unverified, whether schema OWNERSHIP alone permits `CREATE SNOWFLAKE.ML.ANOMALY_DETECTION`, `CREATE MODEL MONITOR`, and `CREATE EXPERIMENT`, was confirmed in the 2026-11-19 verification: `DETECTION_ML_ROLE`, holding only the privileges granted by `setup/01_admin_setup.sql`, completed 00 through 07 in both Japanese and English (local Jupyter FULL runs). `CREATE CODE BUNDLE` (formerly Notebook Project) also worked for the same role in headless Workspace execution.

---

## 6.5 Module 07 LLMOps Availability (2026-11-19)

Module 07 uses `CREATE AI FUNCTION`, `SNOWFLAKE.ML.DATASET`, `AI_FUNCTION_EVALUATION`, `AI_FUNCTION_OPTIMIZATION`, and SQL `EXPERIMENT`s. It ran in the verified environment where `DETECTION_ML_ROLE` owns the schemas and has `SNOWFLAKE.CORTEX_USER`. Optimize is asynchronous, and `EXECUTE EXPERIMENT` runs only once for an Experiment; recreate the Experiment to run it again. `ADD VERSION` has no `IF NOT EXISTS` form.

The official pages fetched on 2026-11-19 do not show an explicit GA or Preview status banner for `AI_FUNCTION_EVALUATION`, `AI_FUNCTION_OPTIMIZATION`, `CREATE AI FUNCTION`, SQL `EXPERIMENT`, or AI Function Studio. Their status is therefore not shown on those pages; check the current official documentation before use. Those pages describe a versioned `SNOWFLAKE.ML.DATASET`, asynchronous serverless evaluation/optimization, `AI_COMPLETE` requirements for optimization targets, and the create-evaluate-optimize workflow in AI Function Studio.

In this account on 2026-11-18/19, `test_score` and `is_frontier`, although documented output metrics, were not returned by Optimize. The Pareto frontier is read from `pareto_frontier_runs` in `DESCRIBE EXPERIMENT`. The file name `eval_detail.json` is not documented by Snowflake; it was observed on 2026-11-18 in US Pacific time as a JSON array at `snow://experiment`, and `LATERAL FLATTEN` produces rows. Module 07 measurement dates use JST; platform-record timestamps use US Pacific time (PST, UTC-8). OpenAI models were unavailable in this account's cross-region configuration and are not required by 07.

Official documentation:
- https://docs.snowflake.com/en/sql-reference/functions/ai_function_evaluation
- https://docs.snowflake.com/en/sql-reference/functions/ai_function_optimization
- https://docs.snowflake.com/en/sql-reference/sql/create-ai-function
- https://docs.snowflake.com/en/sql-reference/sql/experiment
- https://docs.snowflake.com/en/user-guide/snowflake-cortex/ai-function-studio

## 7. Main Official Documentation Referenced

- Workspaces GA: https://docs.snowflake.com/en/release-notes/2025/other/2025-09-11-workspaces-ga
- Shared Workspaces GA: https://docs.snowflake.com/en/release-notes/2026/other/2026-01-20-shared-workspaces
- Notebooks in Workspaces: https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-limitations
- Code Bundles: https://docs.snowflake.com/en/developer-guide/code-bundles/code-bundles
- ML Jobs: https://docs.snowflake.com/en/developer-guide/snowflake-ml/ml-jobs/overview
- Feature Store GA: https://docs.snowflake.com/en/release-notes/2024/other/2024-09-25-feature-store-ga
- Model Registry GA: https://docs.snowflake.com/en/release-notes/2024/other/2024-05-03-snowflake-model-registry
- ML Observability: https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/model-observability
- Cortex AI functions GA: https://docs.snowflake.com/en/release-notes/2025/other/2025-11-04-cortex-aisql-operators-ga
- Model availability: https://docs.snowflake.com/en/user-guide/snowflake-cortex/model-availability
- Trial accounts: https://docs.snowflake.com/en/user-guide/admin-trial-account
