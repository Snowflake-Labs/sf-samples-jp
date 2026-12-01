> [!IMPORTANT]
> 
> **Disclaimer / 免責事項**
> 
> This application is not part of the Snowflake Service and is governed by the terms in LICENSE, unless expressly agreed to in writing. You use this application at your own risk, and Snowflake has no obligation to support your use of this application.
> 
> [Read more](../../LEGAL.md)

# ML/AI-Based Anomaly Detection, Violation Detection, Fraud Detection, and MLOps Hands-on

[日本語](README.md)

Using synthetic data, this hands-on implements anomaly detection, fraud detection, text-based violation classification, and continuous model operations. It uses Snowsight Workspace Notebooks as the primary path and covers the end-to-end flow from detection results to human review and improvement.

Author: [@sfc-gh-yshibui](https://github.com/sfc-gh-yshibui)

This document is based on information available as of November 2026. The environment was rebuilt on 2026-12-01, and modules 00 through 07 were verified with local Jupyter FULL runs in both Japanese and English (the Workspace headless execution was verified on 2026-11-19; see Validation Status). Feature availability, pricing, and available models can change. Before use, review the [Snowflake official documentation](https://docs.snowflake.com/) and [feature availability and prerequisites](docs/en/design/requirements.md).

## Languages

The Japanese and English versions use the same hands-on data and workflow, with the language selected for the learner-facing material.

| Surface | How it changes |
|---|---|
| Notebooks | Open Japanese notebooks in `notebooks/ja/` or English notebooks in `notebooks/en/` (see [notebooks/README.md](notebooks/README.md)). The `LANG` parameter in every notebook switches common displays. |
| Inquiry data and 04b | Module 00 creates Japanese and English inquiry data. Module 04b selects its data, prompts, and result table from `LANG`. |
| Review application | Select `日本語` or `English` in the Streamlit sidebar. If you append `?streamlit-lang=en` to the app URL, the app opens in English. |
| Code and documentation | Comments in non-notebook code are English. Public documents are provided in Japanese under `docs/ja/` and in English under `docs/en/`, with the same structure (see [docs/README.md](docs/README.md)). |

## What You Will Learn

- Explain how to choose among unsupervised learning, supervised learning, AutoEncoders, and LLMs based on the presence and amount of labels and the data format.
- Create anomaly candidates from unlabeled time-series and multivariate data using statistical methods and machine learning, then compare them using Precision, Recall, PR-AUC, and alert counts.
- Train a fraud detection model on time-ordered, imbalanced transaction data, register it in Model Registry, and run batch inference.
- Choose a threshold appropriate for the business using a confusion matrix, Precision, Recall, F1, PR-AUC, and the expected costs of FP/FN.
- Use an image AutoEncoder to inspect product-surface anomaly candidates with reconstruction error and error maps, and use Cortex AI functions for text violation candidates and rationales.
- Design Human-in-the-Loop (HITL) operations that combine review queues, double checks, confirmed labels, and retraining.
- Build an MLOps operating loop that includes training, registration, promotion, periodic scoring, monitoring, retraining, and rollback.
- Version an LLM judgement function and operate Evaluate, Optimize, promotion, and rollback with versioned evaluation data, a holdout set, business metrics, and a cost gate.

## Intended Audience and Prerequisites

This hands-on assumes basic SQL and basic Python sufficient to read pandas code. Practical machine-learning experience is not required. It is intended for data engineers, data scientists, analysts, SEs, and others who need to identify records that merit review in logs, transactions, or inquiry text.

| Item | Prerequisite |
|---|---|
| Edition | Enterprise Edition or higher is recommended. ML Lineage (06) requires Enterprise Edition. Whether Feature Store, Experiment Tracking, and Model Monitor are available in Standard Edition is unverified. |
| Region | Commercial AWS, Azure, and GCP regions are in scope. The default model for 04b, `llama3.3-70b`, is available in AWS US West 2, or when `CORTEX_ENABLED_CROSS_REGION` is `ANY_REGION`, `AWS_GLOBAL`, or `AWS_US`. If it is unavailable, change `LLM_MODEL` in the notebook to an available model. |
| Trial account | The workflow may not complete as-is. External Access Integration (EAI) cannot be used, and AI features are disabled until a credit card is registered. Availability of Compute Pool, Notebooks in Workspaces, ML Jobs, and Artifact Repository is unverified. |
| Administrator | `ACCOUNTADMIN`, or an equivalent role, is required only for initial setup. It configures the role, Compute Pool, EAI, `EXECUTE TASK`, and `EXECUTE ALERT`. |
| Participant | Use the `DETECTION_ML_ROLE` created by the administrator. In a personal account, one person can serve as both administrator and participant. |
| Local environment (optional) | Python 3.11 only (`requires-python` in `pyproject.toml` is `>=3.11,<3.12`; Python 3.12 resolves other numpy and xgboost versions than `uv.lock`, so it was not verified). uv obtains Python. |
| Workspace | The one-command setup creates shared Workspaces for the Japanese and English notebooks. The manual setup uses a personal Workspace. The differences, the Publish caution, and the limitation caused by session policies that prohibit secondary roles are described in one place: [notebooks/en/README.md](notebooks/en/README.md#which-workspace-to-use). |
| Models and packages | Module 07 uses `llama3.1-8b`, `claude-haiku-4-5`, and `claude-sonnet-4-6` as the model that produces improvement proposals (reflection model). Check cross-region configuration and Model RBAC. OpenAI models are not required and were unavailable in the verified account's cross-region configuration. Add packages through EAI or Artifact Repository only when they are not already available in Container Runtime. |

Workspace `.ipynb` files run with Container Runtime and a Compute Pool. The default idle timeout for a Notebook service is 24 hours. Choose a short timeout when creating the service and stop it after use. See [requirements.md](docs/en/design/requirements.md) and [privileges.md](docs/en/design/privileges.md) for details.

## Overview

```mermaid
flowchart LR
  S00["00 Data preparation"] --> M01["01 Unsupervised anomaly detection"]
  S00 --> M02["02 Supervised fraud detection"]
  M02 --> M03["03 Metrics and thresholds"]
  S00 --> M04A["04a AutoEncoder"]
  S00 --> M04B["04b LLM compliance classification"]
  S00 --> M07["07 LLMOps"]
  M04B -.recommended.-> M07
  M02 --> M05["05 Human-in-the-Loop"]
  M02 --> M06["06 MLOps"]
  M05 --> M06
  M06 --> Z99["99 Cleanup"]
```

## Modules and Execution Order

Run `notebooks/en/00_setup_data.ipynb` first (the Japanese version is `notebooks/ja/00_setup_data.ipynb`). Modules 01, 04a, 04b, and 07 can be run independently after 00; 07 is recommended after 04b. Module 03 uses the scores created by 02, 05 uses the scores from 02, and 06 uses the results from 02 and 05.

| Module | Theme | Subject | Snowflake features used | Estimated runtime (FULL, Japanese / English notebooks) | English | 日本語 |
|---|---|---|---|---|---|---|
| 00 | Data preparation | Synthetic data for usage, payments, and inquiries | Warehouse, Snowpark | 56 s / 57 s | [`notebooks/en/00_setup_data.ipynb`](notebooks/en/00_setup_data.ipynb) | [`notebooks/ja/00_setup_data.ipynb`](notebooks/ja/00_setup_data.ipynb) |
| 01 | Unsupervised anomaly detection | Anomalies in daily usage | `SNOWFLAKE.ML.ANOMALY_DETECTION`, Z-score, Isolation Forest, LOF, ML Jobs | 258 s / 248 s | [`notebooks/en/01_anomaly_detection.ipynb`](notebooks/en/01_anomaly_detection.ipynb) | [`notebooks/ja/01_anomaly_detection.ipynb`](notebooks/ja/01_anomaly_detection.ipynb) |
| 02 | Supervised fraud detection | Card-payment fraud risk | XGBoost, Model Registry, SQL batch inference | 80 s / 94 s | [`notebooks/en/02_fraud_detection.ipynb`](notebooks/en/02_fraud_detection.ipynb) | [`notebooks/ja/02_fraud_detection.ipynb`](notebooks/ja/02_fraud_detection.ipynb) |
| 03 | Metrics and thresholds | Risk scores from 02 | SQL aggregation, metric functions | 7 s / 7 s | [`notebooks/en/03_metrics_and_threshold.ipynb`](notebooks/en/03_metrics_and_threshold.ipynb) | [`notebooks/ja/03_metrics_and_threshold.ipynb`](notebooks/ja/03_metrics_and_threshold.ipynb) |
| 04a | AutoEncoder | Product-image surface anomalies | PyTorch, ML Jobs, Model Registry | 125 s / 124 s | [`notebooks/en/04a_autoencoder.ipynb`](notebooks/en/04a_autoencoder.ipynb) | [`notebooks/ja/04a_autoencoder.ipynb`](notebooks/ja/04a_autoencoder.ipynb) |
| 04b | LLM compliance classification | Japanese / English inquiry text | `AI_FILTER`, `AI_CLASSIFY`, `AI_COMPLETE`, `AI_COUNT_TOKENS` | 59 s / 48 s | [`notebooks/en/04b_llm_compliance.ipynb`](notebooks/en/04b_llm_compliance.ipynb) | [`notebooks/ja/04b_llm_compliance.ipynb`](notebooks/ja/04b_llm_compliance.ipynb) |
| 05 | Human-in-the-Loop | Review queue and retraining | SQL, Streamlit in Snowflake, ML Jobs | 262 s / 183 s | [`notebooks/en/05_human_in_the_loop.ipynb`](notebooks/en/05_human_in_the_loop.ipynb) | [`notebooks/ja/05_human_in_the_loop.ipynb`](notebooks/ja/05_human_in_the_loop.ipynb) |
| 06 | MLOps | Continuous operation of a fraud detection model | Feature Store, Experiment Tracking, Model Registry, Task, Model Monitor, Alert, ML Lineage | 355 s / 290 s | [`notebooks/en/06_mlops.ipynb`](notebooks/en/06_mlops.ipynb) | [`notebooks/ja/06_mlops.ipynb`](notebooks/ja/06_mlops.ipynb) |
| 07 | LLMOps | Evaluate, improve, promote, and roll back inquiry judgement | AI functions, Datasets, AI Function Evaluation / Optimization, Experiments | 393 s / 354 s | [`notebooks/en/07_llmops.ipynb`](notebooks/en/07_llmops.ipynb) | [`notebooks/ja/07_llmops.ipynb`](notebooks/ja/07_llmops.ipynb) |
| 99 | Cleanup | Stop and remove created resources | SQL | Run after checking the target resources | [`setup/99_teardown.sql`](setup/99_teardown.sql) | [`setup/99_teardown.sql`](setup/99_teardown.sql) |

The runtimes are whole-notebook values measured in FULL runs of the Japanese and English notebooks, each executed from local Jupyter on 2026-12-01 in a fresh `CPU_X64_M` environment (Python 3.11.6, `snowflake-ml-python` 2.7.0, and `xgboost` 3.2.0). They include ML Job cold starts and can vary by tens of seconds between runs. The runtime of 07 varies with the result of the Optimize search, which differs from run to run. The values are the same as section 3.1 of [cost and runtime](docs/en/cost.md).

The FULL durations in seconds from headless execution in a Snowsight Workspace (`RUNTIME 'V3-CPU-PY3.12'`) were as follows (2026-11-19; they include container start; Japanese 00-07 were run, and English only 04a, 04b, and 07; not run again in the 2026-12-01 re-run).

| Workspace headless (FULL) | 00 | 01 | 02 | 03 | 04a | 04b | 05 | 06 | 07 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Japanese notebooks | 235 s | 352 s | 205 s | 107 s | 214 s | 143 s | 306 s | 432 s | 480 s |
| English notebooks | Not run | Not run | Not run | Not run | 225 s | 138 s | Not run | Not run | 505 s |

`RUN_MODE` exists in 01, 04a, 04b, 05, and 07. In 07, `LIGHT` reduces candidate models and evaluation records; Optimize remains asynchronous, and its status cell can be rerun. Modules 00, 02, 03, and 06 have no `RUN_MODE` and always run the same processing (including the Task graph in 06). `LIGHT` was not measured in the 2026-12-01 re-run. For the `LIGHT` values measured on 2026-11-10 (04a was the earlier tabular version, and 07 was not measured), see section 2 of [cost and runtime](docs/en/cost.md).

## Setup

### Step 1: Obtain the repository

Clone the repository or download the ZIP file, then use `handson/detection-with-ml/`.

```bash
git clone https://github.com/Snowflake-Labs/sf-samples-jp.git
cd sf-samples-jp/handson/detection-with-ml
```

### Recommended for administrators: one-command setup

`scripts/setup_environment.py` performs Steps 2 and 3 in one command. It runs the admin SQL, generates and loads the data, creates and uploads (commits) the shared Japanese and English Workspaces, and deploys the review app. No objects are dropped when you run it again, but a re-run changes the following. Files in the Workspaces under the synced folders that are not in the repository are removed (prune; disable with `--no-prune`), and files that exist in the repository are overwritten.

The data stage (`RAW`, `FEATURES`, and the result, review, and monitoring tables) is not rebuilt when the data is already complete (the expected row counts) and the result tables have no rows; it is only checked. It stops when results of other modules (`RESULTS.FRAUD_SCORES`, `RESULTS.INQUIRY_JUDGEMENTS(_EN)`) are present. Add `--confirm-reset` only when it is fine to recreate them on a re-run, or skip the stage with `--skip-data`. With `--confirm-reset`, `RAW` and `FEATURES` are recreated with the same data (random seed 42). Of `RESULTS`, `REVIEW`, and `MONITORING`, only the objects that [`setup/02_tables.sql`](setup/02_tables.sql) creates with `CREATE OR REPLACE` are recreated: the fraud scores `RESULTS.FRAUD_SCORES`, the 04b judgements `RESULTS.INQUIRY_JUDGEMENTS(_EN)`, and the view `REVIEW.LABELS`. Tables created with `CREATE TABLE IF NOT EXISTS` keep their contents: the review queue and review decisions, the inference log, the metric history, the promotion log, `RESULTS.AE_IMAGE_*` for 04a, and the tables for 07. Run the modules from 02 onward again so that they match the recreated result tables. To reset everything and start over, delete the environment with `setup/99_teardown.sql` first. If learners are already using the environment, add `--skip-data --no-prune`.

Prerequisites: the repository is obtained, and the steps in [Authentication](#authentication) are done (installing uv, creating and registering a key pair, and defining a connection in `connections.toml`). The connecting user can use `ACCOUNTADMIN`, and an existing Warehouse (for example `COMPUTE_WH`) is available for the conflict check of the admin SQL.

```bash
uv sync
export SNOWFLAKE_CONNECTION_NAME=<your_connection>
export SNOWFLAKE_PRIVATE_KEY_FILE=<path_to_private_key>
uv run python scripts/setup_environment.py --dry-run --admin-warehouse <warehouse>   # print the plan only (no connection)
uv run python scripts/setup_environment.py --admin-warehouse <warehouse>             # run it
```

| Option | Meaning |
|---|---|
| `--lang ja\|en\|both` | Shared Workspaces to create. Default `both` (`DETECTION_ML_STUDY.PUBLIC.DETECTION_ML_JA` and `DETECTION_ML_EN`). Rename them with `--workspace-ja` and `--workspace-en`. |
| `--with-pypi` | Also runs `setup/01a_admin_pypi_access.sql` (only when additional packages must come from PyPI). |
| `--skip-admin`, `--skip-data`, `--skip-workspaces`, `--skip-app` | Skip the corresponding stage. |
| `--admin-warehouse <warehouse>` | An existing Warehouse used for the conflict check of the admin SQL. If omitted, the environment variable `SNOWFLAKE_WAREHOUSE` is used. Not needed with `--skip-admin` or `--dry-run`. |
| `--dry-run` | Prints the plan only and does not connect to Snowflake. |
| `--confirm-reset` | Allows the data stage to recreate the data even when result tables hold rows of other modules (the default is to stop; when the data is complete and the result tables are empty, the stage only checks the data even without this option). `RAW` and `FEATURES` are recreated and the rows of the `CREATE OR REPLACE` result tables are erased. |
| `--no-prune` | Does not remove files that are not in the repository from the Workspaces (the default removes them). |
| `--force` | Syncs a Workspace even if it has unpublished changes (a live version, that is, someone's work in progress). By default the sync stops and the command exits with code 2 when unpublished changes exist. Work in progress can be published or removed, so use it only when you are sure. |
| `--admin-role`, `--role` | Initial role of the session that runs the admin SQL (default `ACCOUNTADMIN`) and the participant role (default `DETECTION_ML_ROLE`). The admin SQL runs `USE ROLE ACCOUNTADMIN` itself, so `ACCOUNTADMIN` is required; `--admin-role` cannot select a different role for it. The participant stages run as `DETECTION_ML_ROLE`, so it also owns the Workspaces. |

When it finishes, it prints, for each Workspace, the file to open first and its Snowsight URL (the URL format is not documented, so it is best effort; if it does not open, use **Share » Copy URL** on a file in the Workspace. The URL is only printed, never written to a file). `--dry-run` does not need `--admin-warehouse`. Participants open the Workspace in Snowsight and follow [`notebooks/en/README.md`](notebooks/en/README.md) (English) or [`notebooks/ja/README.md`](notebooks/ja/README.md) (Japanese). Besides the notebooks, the Workspace also contains `README.md`, `README.en.md`, and `docs/`.

### Step 2: Initial setup by an administrator

Open a SQL file or worksheet in Snowsight and run `setup/01_admin_setup.sql` from top to bottom with `ACCOUNTADMIN`. Its conflict check requires a Warehouse, so select a usable Warehouse first, such as `COMPUTE_WH`. `DETECTION_ML_WH` does not exist yet at this point. For a local run, use `SNOWFLAKE_WAREHOUSE=<warehouse> uv run python scripts/run_sql.py setup/01_admin_setup.sql`. In a personal account, the same person can serve as both administrator and participant.

| Name | Purpose |
|---|---|
| `DETECTION_ML_ROLE` | Dedicated role for participants |
| `DETECTION_ML_STUDY` | Database for the hands-on. It includes `RAW`, `FEATURES`, `MODELS`, `RESULTS`, `REVIEW`, `MONITORING`, and `PIPELINES`. |
| `DETECTION_ML_WH` | XSMALL Warehouse for SQL, Snowpark, and inference. `AUTO_SUSPEND = 60`. |
| `DETECTION_ML_POOL` | CPU Compute Pool for notebooks and ML Jobs. It uses the `CPU_X64_M` instance family, has one to three nodes, and `AUTO_SUSPEND_SECS = 600`. |
| `DETECTION_ML_STUDY.MODELS.JOB_STAGE` | Stage for ML Job code and artifacts |

Only when packages must be obtained from PyPI, the administrator also runs `setup/01a_admin_pypi_access.sql`. This step is normally unnecessary when the packages preinstalled in Container Runtime are sufficient. EAI cannot be created in trial accounts.

### Step 3: Prepare a Workspace as a participant

1. Switch to the `DETECTION_ML_ROLE` role.
2. Create a personal Workspace (for the difference from a shared Workspace, see [notebooks/en/README.md](notebooks/en/README.md#which-workspace-to-use)).
3. Upload `README.md`, `README.en.md`, `docs/` (including `docs/ja/` and `docs/en/`), `notebooks/` (including `notebooks/ja/` and `notebooks/en/` and the `README.md` guide in each), `common/`, `jobs/`, `data/`, `setup/`, `pipelines/`, `monitoring/`, and `review_app/` while preserving the directory structure. If you may need to add packages, also place `requirements.txt` at the same level (the commented-out `!pip install -q -r ../../requirements.txt` in the Japanese and English notebooks refers to it).
4. Open a notebook in `notebooks/en/` (English) or `notebooks/ja/` (Japanese), then select Container Runtime, Compute Pool `DETECTION_ML_POOL`, and Warehouse `DETECTION_ML_WH`.
5. Set a short idle timeout for the Notebook service. The default is 24 hours, during which charges continue.

This manual path is the alternative to `scripts/setup_environment.py` above. An administrator can also place the files in a shared Workspace with `uv run python scripts/sync_workspace.py --workspace <DB>.<SCHEMA>.<WORKSPACE>` (add `--prune` to remove files left from an older layout from the Workspace). The default Workspace is `DETECTION_ML_STUDY.PUBLIC.DETECTION_ML_JA`. The Workspace is owned by the role that runs the script, so run it with `SNOWFLAKE_ROLE=DETECTION_ML_ROLE` (a different role prints a warning; participants then need `GRANT READ/WRITE ON WORKSPACE ...`).

A Workspace can also be created from Git, but that requires an API Integration. Snowsight labels can change, so also review the [official Workspace Notebook documentation](https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-compute-setup).

### Step 4: Run the notebooks in order

Start with `notebooks/en/00_setup_data.ipynb` (English) — the Japanese notebooks are in `notebooks/ja/` — and follow the dependencies in [Modules and Execution Order](#modules-and-execution-order). Run each notebook from top to bottom. Data is generated using random seed 42, and no external dataset is used.

### Step 5: Run locally (optional, for developers)

Local Jupyter execution is an optional path when a Workspace cannot be used. Packages are managed with [uv](https://docs.astral.sh/uv/). Dependencies are declared in `pyproject.toml`, and the versions that were verified are recorded in `uv.lock`, so `uv sync` reproduces the same environment (Python 3.11 only, specified by `.python-version`). `xgboost` 3.2.0 and `plotly` 7.1.0 are pinned in `pyproject.toml` and `requirements.txt`, and `torch` 2.15.0 is pinned in `pyproject.toml` (`requirements.txt` leaves it unpinned so that it does not replace the `torch` in Container Runtime). Configure key-pair authentication as described in [Authentication](#authentication), then open the notebooks under `notebooks/en/` or `notebooks/ja/` in a local Jupyter environment that uses `.venv` and run them from top to bottom.

```bash
uv sync                      # creates .venv and installs the versions in uv.lock
export SNOWFLAKE_CONNECTION_NAME=<your_connection>
export SNOWFLAKE_PRIVATE_KEY_FILE=<path_to_private_key>
export SNOWFLAKE_ROLE=DETECTION_ML_ROLE
```

Replace `<your_connection>` with a connection name defined in `connections.toml` (account and user are read from it), and `<path_to_private_key>` with your private-key path. Authentication uses a JWT key pair (see Authentication below). Local execution does not replace the Workspace primary path.

## Authentication

When you connect to Snowflake from your own machine (the one-command setup, `scripts/run_sql.py`, `scripts/sync_workspace.py`, and local Jupyter), use **key-pair authentication (JWT)** instead of a password or browser SSO. The OS keychain is not used either. If you only run the notebooks in Snowsight Workspaces, you do not need this section.

### 1. Install uv

Install uv by following the [official uv documentation](https://docs.astral.sh/uv/getting-started/installation/). Example for macOS / Linux:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
uv --version
```

Running `uv sync` in the repository folder (`handson/detection-with-ml/`) creates `.venv` and installs the packages at the versions in `uv.lock`. uv obtains the required Python (3.11).

### 2. Create a key pair

```bash
mkdir -p ~/.snowflake
openssl genrsa 2048 | openssl pkcs8 -topk8 -inform PEM -out ~/.snowflake/rsa_key.p8 -nocrypt
openssl rsa -in ~/.snowflake/rsa_key.p8 -pubout -out ~/.snowflake/rsa_key.pub
chmod 600 ~/.snowflake/rsa_key.p8
```

To keep the steps simple, this creates an unencrypted private key. Do not share the private key (`rsa_key.p8`) and do not put it in the repository. See the [official key-pair authentication documentation](https://docs.snowflake.com/en/user-guide/key-pair-auth) for details.

### 3. Register the public key on your Snowflake user

Print the body of the public key (without the `-----BEGIN PUBLIC KEY-----` and `-----END PUBLIC KEY-----` lines):

```bash
grep -v "PUBLIC KEY" ~/.snowflake/rsa_key.pub | tr -d '\n'
```

In a Snowsight worksheet, run the following with a role that can alter users (for example `SECURITYADMIN`). `<your_user>` is the user you connect with.

```sql
ALTER USER <your_user> SET RSA_PUBLIC_KEY = '<body of the public key>';
DESC USER <your_user>;   -- the key is registered when RSA_PUBLIC_KEY_FP shows a value
```

### 4. Define the connection in `connections.toml`

Put the connection name and account in `~/.snowflake/connections.toml`, replacing the values with your own. Make the file readable only by you with `chmod 600 ~/.snowflake/connections.toml`.

```toml
[your_connection]
account = "<your_organization>-<your_account>"
user = "<your_user>"
```

The hands-on code reads `account`, `user`, and `role` from this connection and overrides the authentication method with JWT and the private key (a password or SSO setting in the file is not used).

### 5. Set the environment variables and test the connection

```bash
export SNOWFLAKE_CONNECTION_NAME=your_connection
export SNOWFLAKE_PRIVATE_KEY_FILE=~/.snowflake/rsa_key.p8
export SNOWFLAKE_ROLE=DETECTION_ML_ROLE   # set this after the administrator has created the role
uv run python -c "from snowflake.snowpark import Session; from common.session import local_connection_config as c; print(Session.builder.configs(c()).create().sql('SELECT CURRENT_ROLE()').collect())"
```

If you do not set the variables, the defaults are the connection name `DETECTION_ML` and the private key `~/.snowflake/rsa_key.p8`. If you do not set `SNOWFLAKE_ROLE`, the role defined in the connection (or the user's default role) is used. Before the administrator has created `DETECTION_ML_ROLE` (before [Step 2](#step-2-initial-setup-by-an-administrator)), test the connection without setting `SNOWFLAKE_ROLE`. If you see `Private key not found`, check the path in `SNOWFLAKE_PRIVATE_KEY_FILE`.

## Main Objects Created

- 04a: `RAW.INSPECTION_IMAGES`, `RESULTS.AE_IMAGE_SCORES`, `RESULTS.AE_IMAGE_RECON_SAMPLES`, and the Model Registry model `INSPECTION_AE`.
- 07: `RAW.INQUIRIES_NEW(_EN)`, `RESULTS.LLM_JUDGEMENTS(_EN)`, `REVIEW.LLM_REVIEW_QUEUE(_EN)`, AI functions `MODELS.JUDGE_INQUIRY_V1` / `_V2` / `_PROD` (suffix `_EN` in English), Datasets `INQUIRY_DEV_DS` / `INQUIRY_HOLDOUT_DS` (suffix `_EN` in English), UDF `LLMOPS_BUSINESS_SCORE(_EN)`, and Experiments `LLMOPS_EVAL_*` / `LLMOPS_OPT_*`.

## Cost and Cleanup

Key billable resources include an idle Notebook service, Compute Pool, ML Jobs, Warehouse, Cortex AI functions, Task, Alert, Model Monitor, and Streamlit. Module 07 is billed through two meters, serverless Experiments and Cortex tokens; in the 2026-11-19 JST FULL measurements it used 0.208 serverless credits in English and 0.214 in Japanese. Inference tokens were about 1.1 credits per language run, including usage that cannot be isolated by language. In the 2026-12-01 re-run, the English serverless Experiment history was reflected (0.0836 credits), the Japanese history had not been reflected yet so no credits appear, and the inference tokens were about 1.04 credits in Japanese and about 0.78 in English. Use `LIGHT` mode, choose a short idle timeout, and stop Compute Pools and periodic execution that are no longer needed. See [cost and runtime](docs/en/cost.md) for details.

To pause work temporarily, run section [1 Stop / 停止] of `setup/99_teardown.sql`. In section [2 Check / 確認], verify that only targets beginning with `DETECTION_ML_` are selected. Run section [3 Delete / 削除] only when you want to remove the environment completely. Deletion is irreversible.

Section [3 Delete / 削除] drops the database `DETECTION_ML_STUDY`, which also deletes the shared Workspaces inside it. Therefore, run `setup/99_teardown.sql` from a SQL file in **My Workspace**, not from a file in a shared Workspace (copy `setup/99_teardown.sql` to My Workspace with **Copy to**, or create a new SQL file and paste the contents). With a role that can use `ACCOUNTADMIN`, select each block and run it with **Run selected** (Cmd+Return / Ctrl+Enter). Each block starts with `USE ROLE ACCOUNTADMIN`, so a block can also be run on its own.

**Before you run [3 Delete / 削除], select a Warehouse other than `DETECTION_ML_WH` in the worksheet (for example `COMPUTE_WH` or any other existing Warehouse you can use).** The block uses a Warehouse to read the results of `SHOW`, and `DETECTION_ML_WH` itself is dropped at the end of the same block. The block first checks the mark of every target and stops without deleting anything if one of them lacks it. When the check passes, it deletes the database, the Compute Pool, the EAI, the role, and the Warehouse, in that order.

## Validation Status

On 2026-12-01, the Japanese and English notebooks were run separately: `DETECTION_ML_*` was removed with `setup/99_teardown.sql`, the environment was set up again with `scripts/setup_environment.py --skip-app --skip-workspaces` (validation was 27/27 OK), and then 00 through 07 were run with local Jupyter FULL. Both languages completed 00 through 07 using only `DETECTION_ML_ROLE`. The local environment used Python 3.11.6, `snowflake-ml-python` 2.7.0, and `xgboost` 3.2.0. Both languages passed the gate in 07 and promoted V2 (`V2:ITER_7` in Japanese, `V2:ITER_2` in English; the English output is from a re-run, because in another English run on 2026-12-01 two Optimize candidates failed and the gate was held). The Workspaces were not synced in this run. On 2026-11-19, both Workspaces were backed up and the environment was recreated, and the file sync to the Japanese and English Workspaces and the deployment of the review app were verified.

The Workspace runtime was also verified using only `DETECTION_ML_ROLE`: Notebook Projects were created and executed through `EXECUTE NOTEBOOK PROJECT` with `RUNTIME 'V3-CPU-PY3.12'`, Compute Pool `DETECTION_ML_POOL`, and Warehouse `DETECTION_ML_WH`. Japanese modules 00 through 07 succeeded; English 04a, 04b, and 07 succeeded. The runtime probe reported Python 3.12.16, `snowflake-ml-python` 2.5.0, and `xgboost` 3.3.0. `EXECUTE NOTEBOOK PROJECT` does not expose executed cell outputs through SQL, so this verifies completion, not equality of output values. Notebook Project objects are now called Code Bundles; this is an optional CI-style headless verification route. `RUNTIME 'V3-CPU-PY3.12'` worked, whereas `'V3.0-CPU-PY3.12'` did not, as observed on 2026-11-19.

The following remain unverified: Workspace execution of English 00-03, 05, and 06; interactive browser operation in Snowsight (the learners' primary path); and behavior in trial accounts and Standard Edition. A runtime difference was measured on 2026-11-19: V1 of module 02 was first registered in the Workspace runtime, which affected later local results. In the 2026-12-01 re-run, V1 was registered in the local environment. See [execution results summary](docs/en/results/summary.md) for metrics and the drift explanation.

### Verify interactive execution in Snowsight (unverified item)

The learners' primary path, running the Workspace notebooks interactively in Snowsight, has been verified only through headless execution, as described above. Verify it with the following steps before publishing or when you first use the material, and share any differences you notice, for example as an issue.

1. Switch to `DETECTION_ML_ROLE` and open the shared Workspace `DETECTION_ML_EN` (steps 1-3 of [notebooks/en/README.md](notebooks/en/README.md)).
2. Run `notebooks/en/00_setup_data.ipynb` from top to bottom with Container Runtime, Compute Pool `DETECTION_ML_POOL`, and Warehouse `DETECTION_ML_WH`.
3. Continue from 00 through 07 and confirm that the checkpoint cells pass, that the Plotly charts and tables render correctly, and that the review app (05) and the Task graph, Model Monitor, and Alert screens (06) open.
4. Repeat the steps for the Japanese notebooks in `DETECTION_ML_JA`.
5. After verifying, suspend the services you created and the Tasks, Alerts, and Model Monitor (see "Cost and Cleanup").

## Documentation

Each document below links to its English version. See the Japanese README for the corresponding Japanese documents.

| Document | Contents |
|---|---|
| [Method selection](docs/en/concepts/method_selection.md) | Selecting a method from labels, data format, and business requirements |
| [Metrics and threshold selection](docs/en/concepts/metrics_and_thresholds.md) | Confusion matrix, PR-AUC, expected cost, and review capacity |
| [Human-in-the-Loop design](docs/en/concepts/hitl_design.md) | Bands, double checks, and review labels |
| [Production operations checklist](docs/en/concepts/mlops_checklist.md) | Promotion, monitoring, retraining, and rollback |
| [Responsible use](docs/en/concepts/responsible_use.md) | False positives, fairness, personal information, and LLM limitations |
| [Feature availability and prerequisites](docs/en/design/requirements.md) | Edition, region, permissions, and trial limitations |
| [Privilege design](docs/en/design/privileges.md) | Required privileges for administrators and participants |
| [Implementation matrix](docs/en/design/implementation_matrix.md) | Implementation approach and rationale for each method |
| [Data specification](docs/en/design/data_spec.md) | Specifications for synthetic data, labels, and features |
| [Troubleshooting](docs/en/troubleshooting.md) | Common errors and remediation |
| [Cost and runtime](docs/en/cost.md) | Compute, measured runtimes, and cost reduction |
| [Execution results summary](docs/en/results/summary.md) | Key values from the final FULL execution and FULL/LIGHT differences |

## Directory Structure

```text
handson/detection-with-ml/
├── README.md / README.en.md # Japanese / English entry points
├── requirements.txt
├── pyproject.toml / uv.lock / .python-version   # local environment definition for uv
├── setup/                 # Administrator setup, tables, features, cleanup
├── notebooks/             # Notebooks 00 through 07 (see README.md)
│   ├── ja/                # Japanese notebooks
│   └── en/                # English notebooks
├── common/                # Shared Python modules
├── jobs/                  # ML Job scripts
├── review_app/            # Streamlit review application
├── pipelines/             # Task graph SQL
├── monitoring/            # Model Monitor and Alert SQL
├── data/                  # Synthetic-data generation code
├── docs/                  # Concepts, design, results, troubleshooting (see README.md)
│   ├── ja/                # Japanese documents
│   └── en/                # English documents
└── scripts/               # Environment setup, Workspace sync, SQL execution
```

## License

This hands-on is subject to the [Apache License 2.0](../../LICENSE). The licenses of the main libraries used are listed below. They were checked on 2026-12-01 in the package metadata of the versions recorded in `uv.lock` (the Python 3.11 environment). Streamlit is not in `uv.lock`, so it was checked in the metadata of the latest PyPI release (1.67.0).

| Library | Version checked | License |
|---|---|---|
| `snowflake-ml-python` | 2.7.0 | Apache-2.0 |
| `snowflake-snowpark-python` | 1.56.0 | Apache-2.0 |
| scikit-learn | 1.9.1 | BSD-3-Clause |
| XGBoost | 3.2.0 | Apache-2.0 |
| PyTorch | 2.15.0 | A combination of licenses (Apache-2.0, BSD-2-Clause, BSD-3-Clause, MIT, and others, depending on the bundled component) |
| pandas | 2.3.3 | BSD-3-Clause |
| NumPy | 2.4.6 | A combination of licenses centered on BSD-3-Clause (including 0BSD, MIT, Zlib, and CC0-1.0) |
| Plotly | 7.1.0 | MIT |
| Streamlit | 1.67.0 | Apache-2.0 |

Container Runtime and ML Job containers can contain different versions. For the license of the version you use, refer to the distribution of each project.

All data is synthetic, and no external dataset is used.
