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

This document is based on information available as of November 2026. Feature availability, pricing, and available models can change. Before use, review the [Snowflake official documentation](https://docs.snowflake.com/) (the entry points are in [References](#references) at the end) and [Intended Audience and Prerequisites](#intended-audience-and-prerequisites).

**Contents**: [What you can do](#what-you-will-learn) ・ [Quick start](#quick-start) ・ [Prerequisites](#intended-audience-and-prerequisites) ・ [Modules](#modules-and-execution-order) ・ [Setup](#setup) ・ [Authentication](#authentication) ・ [Billing and cleanup](#billing-and-cleanup) ・ [Documentation](#documentation) ・ [References](#references)

## What You Will Learn

| Theme | What you can do | Modules |
|---|---|---|
| Choosing a method | Explain how to choose among unsupervised learning, supervised learning, AutoEncoders, and LLMs based on the presence and amount of labels and the data format. | [01](notebooks/en/01_anomaly_detection.ipynb)-[04b](notebooks/en/04b_llm_compliance.ipynb) |
| Anomaly detection | Create anomaly candidates from unlabeled time-series and multivariate data using statistical methods and machine learning, then compare them using Precision, Recall, PR-AUC, and alert counts. | [01](notebooks/en/01_anomaly_detection.ipynb) |
| Fraud detection and thresholds | Train a fraud detection model on time-ordered, imbalanced transaction data, register it in Model Registry, and run batch inference. Choose a threshold appropriate for the business using a confusion matrix, Precision, Recall, F1, PR-AUC, and the expected costs of FP/FN. | [02](notebooks/en/02_fraud_detection.ipynb), [03](notebooks/en/03_metrics_and_threshold.ipynb) |
| Images and text | Use an image AutoEncoder to inspect product-surface anomaly candidates with reconstruction error and error maps. Use Cortex AI functions for text violation candidates and rationales. | [04a](notebooks/en/04a_autoencoder.ipynb), [04b](notebooks/en/04b_llm_compliance.ipynb) |
| Human review | Design Human-in-the-Loop (HITL) operations that combine review queues, double checks, confirmed labels, and retraining. | [05](notebooks/en/05_human_in_the_loop.ipynb) |
| MLOps and LLMOps | Build an MLOps operating loop that includes training, registration, promotion, periodic scoring, monitoring, retraining, and rollback. Version an LLM judgement function and operate it with versioned evaluation data, a holdout set, business metrics, and a cost gate (Evaluate, Optimize, promotion, and rollback). | [06](notebooks/en/06_mlops.ipynb), [07](notebooks/en/07_llmops.ipynb) |

## Quick Start

An administrator creates the environment first, and then a participant runs the notebooks in order. See each section for details.

```mermaid
flowchart LR
  subgraph ADMIN["Administrator (first time only)"]
    A1["Prepare key-pair authentication"] --> A2["Run setup_environment.py"]
  end
  subgraph USER["Participant"]
    U1["Open the Workspace"] --> U2["Run from 00 in order"] --> U3["Stop and clean up"]
  end
  A2 --> U1
```

1. Obtain the repository ([Step 1](#step-1-obtain-the-repository)).
2. [Administrator] Prepare key-pair authentication ([Authentication](#authentication)). This is not needed if you set things up in a Snowsight worksheet ([Step 2](#step-2-initial-setup-by-an-administrator)).
3. [Administrator] Run `uv run python scripts/setup_environment.py --admin-warehouse <warehouse>` ([one-command setup](#recommended-for-administrators-one-command-setup)).
4. [Participant] In Snowsight, switch to `DETECTION_ML_ROLE` and open a shared Workspace (`DETECTION_ML_JA` or `DETECTION_ML_EN`). Follow [notebooks/en/README.md](notebooks/en/README.md) (Japanese: [notebooks/ja/README.md](notebooks/ja/README.md)).
5. [Participant] Run from `00_setup_data.ipynb` in order ([Modules and Execution Order](#modules-and-execution-order)), then stop the services and periodic execution ([Billing and Cleanup](#billing-and-cleanup)).

## Languages

The Japanese and English versions use the same hands-on data and workflow, with the language selected for the learner-facing material.

| Surface | How it changes |
|---|---|
| Notebooks | Open Japanese notebooks in `notebooks/ja/` or English notebooks in `notebooks/en/` (see [notebooks/README.md](notebooks/README.md)). The `LANG` parameter in every notebook switches common displays. |
| Inquiry data and 04b | Module 00 creates Japanese and English inquiry data. Module 04b selects its data, prompts, and result table from `LANG`. |
| Review application | Select `日本語` or `English` in the Streamlit sidebar. If you append `?streamlit-lang=en` to the app URL, the app opens in English. |
| Code and documentation | Comments in non-notebook code are English. Public documents are provided in Japanese under `docs/ja/` and in English under `docs/en/`, with the same structure (see [docs/README.md](docs/README.md)). |

## Intended Audience and Prerequisites

This hands-on assumes basic SQL and basic Python sufficient to read pandas code. Practical machine-learning experience is not required.

It is intended for data engineers, data scientists, analysts, SEs, and others who need to identify records that merit review in logs, transactions, or inquiry text.

| Item | Prerequisite |
|---|---|
| Edition | Enterprise Edition or higher is recommended. ML Lineage (06) requires Enterprise Edition. Whether Feature Store, Experiment Tracking, and Model Monitor are available in Standard Edition is unverified. |
| Region | Commercial AWS, Azure, and GCP regions are in scope. For the default model of 04b, see "Models and Packages" below. |
| Trial account | The workflow may not complete as-is. External Access Integration (EAI) cannot be used, and AI features are disabled until a credit card is registered. Availability of Compute Pool, Notebooks in Workspaces, ML Jobs, and Artifact Repository is unverified. |
| Administrator | `ACCOUNTADMIN`, or an equivalent role, is required only for initial setup. It configures the role, Compute Pool, EAI, `EXECUTE TASK`, and `EXECUTE ALERT`. |
| Participant | Use the `DETECTION_ML_ROLE` created by the administrator. In a personal account, one person can serve as both administrator and participant. `DETECTION_ML_ROLE` owns the database and schemas. |
| Cortex AI function privileges | The account privilege `USE AI FUNCTIONS` and the database role `SNOWFLAKE.CORTEX_USER` are required. Both are granted to PUBLIC by default, but some organizations revoke them, so `setup/01_admin_setup.sql` grants them explicitly to `DETECTION_ML_ROLE`. |
| Local environment (optional) | Python 3.11 only (`requires-python` in `pyproject.toml` is `>=3.11,<3.12`). Python 3.12 resolves other numpy and xgboost versions than `uv.lock`, so it was not verified. uv obtains Python. |
| Workspace | The one-command setup creates shared Japanese and English Workspaces, and the manual setup uses a personal Workspace. The differences, the Publish caution, and the limitation caused by session policies that prohibit secondary roles are described in [notebooks/en/README.md](notebooks/en/README.md#which-workspace-to-use). |

### Models and Packages

- The default model for 04b, `llama3.3-70b`, is available in AWS US West 2, or when `CORTEX_ENABLED_CROSS_REGION` is `ANY_REGION`, `AWS_GLOBAL`, or `AWS_US`. If it is unavailable, change `LLM_MODEL` in the notebook to an available model.
- Module 07 uses `llama3.1-8b`, `claude-haiku-4-5`, and `claude-sonnet-4-6` as the model that produces improvement proposals (reflection model). Check cross-region configuration and Model RBAC.
- OpenAI models are not used. Depending on the account's cross-region configuration, they may be unavailable.
- Add packages through EAI or Artifact Repository only when they are not already available in Container Runtime.

> [!WARNING]
> Workspace `.ipynb` files run with Container Runtime and a Compute Pool. The default idle timeout for a Notebook service is 24 hours. Choose a short timeout when creating the service and stop it after use.
> For the privileges granted to `DETECTION_ML_ROLE`, see "5. Privileges" in `setup/01_admin_setup.sql`.

## Overview

```mermaid
flowchart LR
  S00["00 Data preparation"] --> M01["01 Unsupervised anomaly detection"]
  S00 --> M02["02 Supervised fraud detection"]
  M02 --> M03["03 Metrics and thresholds"]
  S00 --> M04A["04a AutoEncoder"]
  S00 --> M04B["04b LLM compliance classification"]
  S00 --> M07["07 LLMOps"]
  M04B -. "recommended" .-> M07
  M02 --> M05["05 Human-in-the-Loop"]
  M02 --> M06["06 MLOps"]
  M05 --> M06
  M06 --> Z99["99 Cleanup"]
```

## Modules and Execution Order

- Run `notebooks/en/00_setup_data.ipynb` first (the Japanese version is `notebooks/ja/00_setup_data.ipynb`).
- Modules 01, 04a, 04b, and 07 can be run independently after 00. Running 07 after 04b is recommended.
- Module 03 uses the scores created by 02. Module 05 also uses the scores of 02. Module 06 uses the results of 02 and 05.

| Module | Theme | Subject | Snowflake features used | Notebook |
|---|---|---|---|---|
| 00 | Data preparation | Synthetic data for usage, payments, and inquiries | Warehouse, Snowpark | [00_setup_data](notebooks/en/00_setup_data.ipynb) |
| 01 | Unsupervised anomaly detection | Anomalies in daily usage | `SNOWFLAKE.ML.ANOMALY_DETECTION`, Z-score, Isolation Forest, LOF, ML Jobs | [01_anomaly_detection](notebooks/en/01_anomaly_detection.ipynb) |
| 02 | Supervised fraud detection | Card-payment fraud risk | XGBoost, Model Registry, SQL batch inference | [02_fraud_detection](notebooks/en/02_fraud_detection.ipynb) |
| 03 | Metrics and thresholds | Risk scores from 02 | SQL aggregation, metric functions | [03_metrics_and_threshold](notebooks/en/03_metrics_and_threshold.ipynb) |
| 04a | AutoEncoder | Product-image surface anomalies | PyTorch, ML Jobs, Model Registry | [04a_autoencoder](notebooks/en/04a_autoencoder.ipynb) |
| 04b | LLM compliance classification | Japanese / English inquiry text | `AI_FILTER`, `AI_CLASSIFY`, `AI_COMPLETE`, `AI_COUNT_TOKENS` | [04b_llm_compliance](notebooks/en/04b_llm_compliance.ipynb) |
| 05 | Human-in-the-Loop | Review queue and retraining | SQL, Streamlit in Snowflake, ML Jobs | [05_human_in_the_loop](notebooks/en/05_human_in_the_loop.ipynb) |
| 06 | MLOps | Continuous operation of a fraud detection model | Feature Store, Experiment Tracking, Model Registry, Task, Model Monitor, Alert, ML Lineage | [06_mlops](notebooks/en/06_mlops.ipynb) |
| 07 | LLMOps | Evaluate, improve, promote, and roll back inquiry judgement | AI functions, Datasets, AI Function Evaluation / Optimization, Experiments | [07_llmops](notebooks/en/07_llmops.ipynb) |
| 99 | Cleanup | Stop and remove created resources | SQL | [99_teardown.sql](setup/99_teardown.sql) |

### FULL and LIGHT

- `RUN_MODE` exists in 01, 04a, 04b, 05, and 07. In 07, `LIGHT` reduces candidate models and evaluation records. Optimize remains asynchronous, and its status cell can be rerun.
- Modules 00, 02, 03, and 06 have no `RUN_MODE` and always run the same processing (including the Task graph in 06).
- The Optimize search in 07 gives different results from run to run.

## Setup

### Step 1: Obtain the repository

Clone the repository or download the ZIP file, then use `handson/detection-with-ml/`.

```bash
git clone https://github.com/Snowflake-Labs/sf-samples-jp.git
cd sf-samples-jp/handson/detection-with-ml
```

### Recommended for administrators: one-command setup

`scripts/setup_environment.py` performs Steps 2 and 3 in one command. It does the following in order:

- Runs the admin SQL
- Generates and loads the data
- Creates and uploads (commits) the shared Japanese and English Workspaces
- Deploys the review app

No objects are dropped, but a re-run changes some of them ([Impact of a re-run](#impact-of-a-re-run)).

**Prerequisites**

- The repository is obtained, and the steps in [Authentication](#authentication) are done (installing uv, creating and registering a key pair, and defining a connection in `connections.toml`).
- The connecting user can use `ACCOUNTADMIN`.
- An existing Warehouse (for example `COMPUTE_WH`) is available for the conflict check of the admin SQL.

**Run**

```bash
uv sync
```

```bash
export SNOWFLAKE_CONNECTION_NAME=<your_connection>
export SNOWFLAKE_PRIVATE_KEY_FILE=<path_to_private_key>
```

```bash
# print the plan only (no connection)
uv run python scripts/setup_environment.py --dry-run --admin-warehouse <warehouse>
```

```bash
# run it
uv run python scripts/setup_environment.py --admin-warehouse <warehouse>
```

**Options**

| Option | Meaning |
|---|---|
| `--lang ja\|en\|both` | Shared Workspaces to create. Default `both` (`DETECTION_ML_STUDY.PUBLIC.DETECTION_ML_JA` and `DETECTION_ML_EN`). Rename them with `--workspace-ja` and `--workspace-en`. |
| `--with-pypi` | Also runs `setup/01a_admin_pypi_access.sql` (only when additional packages must come from PyPI). |
| `--skip-admin`, `--skip-data`, `--skip-workspaces`, `--skip-app` | Skip the corresponding stage. |
| `--admin-warehouse <warehouse>` | An existing Warehouse used for the conflict check of the admin SQL. If omitted, the environment variable `SNOWFLAKE_WAREHOUSE` is used. Not needed with `--skip-admin` or `--dry-run`. |
| `--dry-run` | Prints the plan only and does not connect to Snowflake. |
| `--confirm-reset` | Allows the data stage to recreate the data even when result tables hold rows of other modules (the default is to stop). For the effect, see "Impact of a re-run". |
| `--no-prune` | Does not remove files that are not in the repository from the Workspaces (the default removes them). |
| `--force` | Syncs a Workspace even if it has unpublished changes (a live version, that is, someone's work in progress). By default the sync stops and the command exits with code 2. Work in progress can be published or removed, so use it only when you are sure. |
| `--admin-role`, `--role` | Initial role of the session that runs the admin SQL (default `ACCOUNTADMIN`) and the participant role (default `DETECTION_ML_ROLE`). The admin SQL runs `USE ROLE ACCOUNTADMIN` itself, so `ACCOUNTADMIN` is required and `--admin-role` cannot select a different role for it. The participant stages run as `DETECTION_ML_ROLE`, so it also owns the Workspaces. |

**After it runs**

- For each Workspace, it prints the file to open first and its Snowsight URL.
- The URL format is not documented, so it is best effort. If it does not open, use **Share » Copy URL** on a file in the Workspace. The URL is only printed, never written to a file.
- Besides the notebooks, the Workspace also contains `README.md`, `README.en.md`, and `docs/`.
- Participants open the Workspace in Snowsight and follow [`notebooks/en/README.md`](notebooks/en/README.md) (English) or [`notebooks/ja/README.md`](notebooks/ja/README.md) (Japanese).

#### Impact of a re-run

On a re-run, the data stage (`RAW`, `FEATURES`, and the result, review, and monitoring tables) decides as follows.

```mermaid
flowchart TD
  R{"Do result tables of other modules hold rows?"}
  R -->|"Yes"| S["Stop (default)"]
  R -->|"No"| D{"Is the data complete? (expected row counts)"}
  D -->|"Yes"| K["Only check; do not rebuild"]
  D -->|"No"| C["Generate and load the data"]
  S -->|"--confirm-reset"| X["Recreate"]
  S -->|"--skip-data"| Y["Skip the data stage"]
```

The result tables that cause the stop are `RESULTS.FRAUD_SCORES` and `RESULTS.INQUIRY_JUDGEMENTS(_EN)`.

| Target | Behavior on a re-run |
|---|---|
| Files under the synced folders of the Workspaces | Files not in the repository are removed (prune; disable with `--no-prune`). Files in the repository are overwritten |
| `RAW`, `FEATURES` | Recreated with the same data (random seed 42) only with `--confirm-reset` |
| `CREATE OR REPLACE` objects (`RESULTS.FRAUD_SCORES`, `RESULTS.INQUIRY_JUDGEMENTS(_EN)`, and the view `REVIEW.LABELS`; defined in [`setup/02_tables.sql`](setup/02_tables.sql)) | Recreated with `--confirm-reset`, and their rows are erased |
| `CREATE TABLE IF NOT EXISTS` tables (the review queue and review decisions, the inference log, the metric history, the promotion log, `RESULTS.AE_IMAGE_*` for 04a, the tables for 07, and others) | Not recreated; their contents are kept |

| Situation | What to do |
|---|---|
| You want to match the recreated result tables | Run the modules from 02 onward again, in order |
| You want to reset everything and start over | Delete the environment with `setup/99_teardown.sql` first, then run the setup |
| Learners are already using the environment | Add `--skip-data --no-prune` |
| You do not want to recreate the data | Add `--skip-data` |

### Step 2: Initial setup by an administrator

Open a SQL file or worksheet in Snowsight and run `setup/01_admin_setup.sql` from top to bottom with `ACCOUNTADMIN`. In a personal account, the same person can serve as both administrator and participant.

> [!NOTE]
> The conflict check in this SQL requires a Warehouse. Before running it, select a usable Warehouse, such as `COMPUTE_WH`. `DETECTION_ML_WH` does not exist yet at this point.

For a local run, use the following.

```bash
SNOWFLAKE_WAREHOUSE=<warehouse> uv run python scripts/run_sql.py setup/01_admin_setup.sql
```

The main names it creates are as follows.

| Name | Purpose |
|---|---|
| `DETECTION_ML_ROLE` | Dedicated role for participants |
| `DETECTION_ML_STUDY` | Database for the hands-on. It includes `RAW`, `FEATURES`, `MODELS`, `RESULTS`, `REVIEW`, `MONITORING`, and `PIPELINES`. |
| `DETECTION_ML_WH` | XSMALL Warehouse for SQL, Snowpark, and inference. `AUTO_SUSPEND = 60`. |
| `DETECTION_ML_POOL` | CPU Compute Pool for notebooks and ML Jobs. It uses the `CPU_X64_M` instance family, has one to three nodes, and `AUTO_SUSPEND_SECS = 600`. |
| `DETECTION_ML_STUDY.MODELS.JOB_STAGE` | Stage for ML Job code and artifacts |

Only when packages must be obtained from PyPI, the administrator also runs `setup/01a_admin_pypi_access.sql`. This step is normally unnecessary when the packages preinstalled in Container Runtime are sufficient. EAI cannot be created in trial accounts.

### Step 3: Prepare a Workspace as a participant

This manual path is the alternative to `scripts/setup_environment.py` above.

1. Switch to the `DETECTION_ML_ROLE` role.
2. Create a personal Workspace (for the difference from a shared Workspace, see [notebooks/en/README.md](notebooks/en/README.md#which-workspace-to-use)).
3. Upload the following while preserving the directory structure.
   - `README.md`, `README.en.md`
   - `docs/` (including `docs/ja/` and `docs/en/`)
   - `notebooks/` (including `notebooks/ja/` and `notebooks/en/` and the `README.md` guide in each)
   - `common/`, `jobs/`, `data/`, `setup/`, `pipelines/`, `monitoring/`, `review_app/`
   - `requirements.txt` (only if you may need to add packages; place it at the same level. The commented-out `!pip install -q -r ../../requirements.txt` in the Japanese and English notebooks refers to it)
4. Open a notebook in `notebooks/en/` (English) or `notebooks/ja/` (Japanese), then select Container Runtime, Compute Pool `DETECTION_ML_POOL`, and Warehouse `DETECTION_ML_WH`.
5. Set a short idle timeout for the Notebook service. The default is 24 hours, during which charges continue.

An administrator can also place the files in a shared Workspace.

```bash
uv run python scripts/sync_workspace.py --workspace <DB>.<SCHEMA>.<WORKSPACE>
```

- Add `--prune` to remove files left from an older layout from the Workspace.
- The default Workspace is `DETECTION_ML_STUDY.PUBLIC.DETECTION_ML_JA`.
- The Workspace is owned by the role that runs the script, so run it with `SNOWFLAKE_ROLE=DETECTION_ML_ROLE`. A different role prints a warning; participants then need `GRANT READ/WRITE ON WORKSPACE ...`.

> [!NOTE]
> A Workspace can also be created from Git, but that requires an API Integration. Snowsight labels can change, so also review the [official Workspace Notebook documentation](https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-compute-setup).

### Step 4: Run the notebooks in order

Start with `notebooks/en/00_setup_data.ipynb` (English; the Japanese notebooks are in `notebooks/ja/`) and follow the dependencies in [Modules and Execution Order](#modules-and-execution-order).

- Run each notebook from top to bottom.
- Data is generated using random seed 42, and no external dataset is used.

### Step 5: Run locally (optional, for developers)

Local Jupyter execution is an optional path when a Workspace cannot be used. It does not replace the Workspace primary path.

- Packages are managed with [uv](https://docs.astral.sh/uv/). Dependencies are declared in `pyproject.toml`, and the versions that were verified are recorded in `uv.lock`, so `uv sync` reproduces the same environment (Python 3.11 only, specified by `.python-version`).
- `xgboost` 3.2.0 and `plotly` 7.1.0 are pinned in `pyproject.toml` and `requirements.txt`, and `torch` 2.15.0 is pinned in `pyproject.toml`. `requirements.txt` leaves `torch` unpinned so that it does not replace the `torch` in Container Runtime.
- Configure key-pair authentication as described in [Authentication](#authentication), then open the notebooks under `notebooks/en/` or `notebooks/ja/` in a local Jupyter environment that uses `.venv` and run them from top to bottom.

```bash
uv sync                      # creates .venv and installs the versions in uv.lock
export SNOWFLAKE_CONNECTION_NAME=<your_connection>
export SNOWFLAKE_PRIVATE_KEY_FILE=<path_to_private_key>
export SNOWFLAKE_ROLE=DETECTION_ML_ROLE
```

Replace `<your_connection>` with a connection name defined in `connections.toml` (account and user are read from it), and `<path_to_private_key>` with your private-key path. Authentication uses a JWT key pair (see Authentication below).

## Authentication

When you connect to Snowflake from your own machine (the one-command setup, `scripts/run_sql.py`, `scripts/sync_workspace.py`, and local Jupyter), use **key-pair authentication (JWT)** instead of a password or browser SSO. The OS keychain is not used either.

> [!NOTE]
> If you only run the notebooks in Snowsight Workspaces, you do not need this section.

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

- If you do not set the variables, the defaults are the connection name `DETECTION_ML` and the private key `~/.snowflake/rsa_key.p8`.
- If you do not set `SNOWFLAKE_ROLE`, the role defined in the connection (or the user's default role) is used.
- Before the administrator has created `DETECTION_ML_ROLE` (before [Step 2](#step-2-initial-setup-by-an-administrator)), test the connection without setting `SNOWFLAKE_ROLE`.
- If you see `Private key not found`, check the path in `SNOWFLAKE_PRIVATE_KEY_FILE`.

## Main Objects Created

```mermaid
flowchart TD
  ACC["Account level"] --> ROLE["DETECTION_ML_ROLE"]
  ACC --> WH["DETECTION_ML_WH"]
  ACC --> POOL["DETECTION_ML_POOL"]
  ACC --> DB["DETECTION_ML_STUDY (database)"]
  DB --> RAW["RAW: source data"]
  DB --> FEAT["FEATURES: features"]
  DB --> MOD["MODELS: models, experiments, JOB_STAGE"]
  DB --> RES["RESULTS: detection results"]
  DB --> REV["REVIEW: review"]
  DB --> MON["MONITORING: monitoring"]
  DB --> PIPE["PIPELINES: Task graph"]
```

In addition to the names created by the SQL in Step 2, the modules create the following main objects.

| Module | Objects created |
|---|---|
| 04a | `RAW.INSPECTION_IMAGES`, `RESULTS.AE_IMAGE_SCORES`, `RESULTS.AE_IMAGE_RECON_SAMPLES`, and the Model Registry model `INSPECTION_AE` |
| 07 | `RAW.INQUIRIES_NEW(_EN)`, `RESULTS.LLM_JUDGEMENTS(_EN)`, and `REVIEW.LLM_REVIEW_QUEUE(_EN)` |
| 07 (AI functions, datasets) | AI functions `MODELS.JUDGE_INQUIRY_V1` / `_V2` / `_PROD` and Datasets `INQUIRY_DEV_DS` / `INQUIRY_HOLDOUT_DS` (suffix `_EN` in English for both) |
| 07 (UDF, experiments) | UDF `LLMOPS_BUSINESS_SCORE(_EN)` and Experiments `LLMOPS_EVAL_*` / `LLMOPS_OPT_*` |

## Billing and Cleanup

### Resources to watch for charges

- An idle Notebook service, Compute Pool, ML Jobs, and Warehouse.
- Cortex AI functions, Task, Alert, Model Monitor, and Streamlit.
- Module 07 is billed through two meters, serverless Experiments and Cortex tokens.

To keep costs down, use `LIGHT` mode, choose a short idle timeout, and stop Compute Pools and periodic execution that are no longer needed.

### Cleanup steps

`setup/99_teardown.sql` has three blocks.

| Block | Purpose |
|---|---|
| [1 Stop / 停止] | Pause the work |
| [2 Check / 確認] | Verify that only targets beginning with `DETECTION_ML_` are selected |
| [3 Delete / 削除] | Run only when you want to remove the environment completely. **Deletion is irreversible** |

> [!IMPORTANT]
> Section [3 Delete / 削除] drops the database `DETECTION_ML_STUDY`, which also deletes the shared Workspaces inside it. Therefore, run `setup/99_teardown.sql` from a SQL file in **My Workspace**, not from a file in a shared Workspace (copy `setup/99_teardown.sql` to My Workspace with **Copy to**, or create a new SQL file and paste the contents).

> [!WARNING]
> **Before you run [3 Delete / 削除], select a Warehouse other than `DETECTION_ML_WH` in the worksheet (for example `COMPUTE_WH` or any other existing Warehouse you can use).** The block uses a Warehouse to read the results of `SHOW`, and `DETECTION_ML_WH` itself is dropped at the end of the same block.

How to run the blocks, and what the delete block does:

- With a role that can use `ACCOUNTADMIN`, select each block and run it with **Run selected** (Cmd+Return / Ctrl+Enter). Each block starts with `USE ROLE ACCOUNTADMIN`, so a block can also be run on its own.
- The delete block first checks the mark of every target and stops without deleting anything if one of them lacks it.
- When the check passes, it deletes the database, the Compute Pool, the EAI, the role, and the Warehouse, in that order.

## Verification Scope and Constraints

The notebooks run both from local Jupyter (Python 3.11) and as Workspace Notebooks in Snowsight (Container Runtime).

However, the Container Runtime and the local environment use different versions of libraries such as `snowflake-ml-python` and `xgboost`, so figures can differ slightly. The saved outputs can be checked in the notebooks.

Behavior in Standard Edition and trial accounts has not been verified (see "Intended Audience and Prerequisites").

### How to Verify Behavior in Snowsight

You can verify behavior in a Snowsight Workspace Notebook with the following steps. Share any differences you notice, for example as an issue.

1. Switch to `DETECTION_ML_ROLE` and open the shared Workspace `DETECTION_ML_EN` (steps 1-3 of [notebooks/en/README.md](notebooks/en/README.md)).
2. Run `notebooks/en/00_setup_data.ipynb` from top to bottom with Container Runtime, Compute Pool `DETECTION_ML_POOL`, and Warehouse `DETECTION_ML_WH`.
3. Continue from 00 through 07 and confirm that the checkpoint cells pass, that the Plotly charts and tables render correctly, and that the review app (05) and the Task graph, Model Monitor, and Alert screens (06) open.
4. Repeat the steps for the Japanese notebooks in `DETECTION_ML_JA`.
5. After verifying, suspend the services you created and the Tasks, Alerts, and Model Monitor (see "Billing and Cleanup").

## Documentation

Each document below links to its English version. See the Japanese README for the corresponding Japanese documents.

| Document | Contents |
|---|---|
| [Method selection](docs/en/concepts/method_selection.md) | Selecting a method from labels, data format, and business requirements |
| [Metrics and threshold selection](docs/en/concepts/metrics_and_thresholds.md) | Confusion matrix, PR-AUC, expected cost, and review capacity |
| [Human-in-the-Loop design](docs/en/concepts/hitl_design.md) | Bands, double checks, and review labels |
| [Production operations checklist](docs/en/concepts/mlops_checklist.md) | Promotion, monitoring, retraining, and rollback |
| [Responsible use](docs/en/concepts/responsible_use.md) | False positives, fairness, personal information, and LLM limitations |
| [Troubleshooting](docs/en/troubleshooting.md) | Common errors and remediation |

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
├── docs/                  # Concepts and troubleshooting (see README.md)
│   ├── ja/                # Japanese documents
│   └── en/                # English documents
└── scripts/               # Environment setup, Workspace sync, SQL execution
```

## License

This hands-on is subject to the [Apache License 2.0](../../LICENSE).

The licenses of the main libraries used are listed below. The list reflects the package metadata of the versions recorded in `uv.lock` (the Python 3.11 environment). Streamlit is not in `uv.lock`, so it was checked in the metadata of the latest PyPI release (1.67.0).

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

## References

These are entry points into the official Snowflake documentation (docs.snowflake.com) for the features this hands-on uses. The numbers in parentheses are the modules that use the feature. Specifications and availability change, so check the latest content.

### Notebooks and runtime

- [Snowflake Notebooks in Workspaces](https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-overview): Overview of Workspace Notebooks
- [Compute setup for Snowflake Notebooks in Workspaces](https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-compute-setup): Creating the Compute Pool and the Container Runtime service, and setting the idle timeout
- [Editing and running Notebooks in Workspaces](https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-edit-run): Choosing the role and warehouse, and running cells
- [Managing packages and runtime](https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-packages-runtime): Adding packages and choosing the runtime
- [Notebooks in Workspaces limitations](https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-limitations): Limitations of Workspace Notebooks
- [Notebooks on Container Runtime](https://docs.snowflake.com/en/developer-guide/snowflake-ml/notebooks-on-spcs): Notebooks that run on Container Runtime
- [Snowflake ML Jobs](https://docs.snowflake.com/en/developer-guide/snowflake-ml/ml-jobs/overview): Submitting ML Jobs and checking their status (01, 04a, 05, 06)
- [Snowpark Container Services: Working with compute pools](https://docs.snowflake.com/en/developer-guide/snowpark-container-services/working-with-compute-pool): Creating, stopping, and auto-suspending Compute Pools

### ML and MLOps

- [Snowflake Model Registry](https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/overview): Registering models, versions, aliases, and inference (02, 04a, 05, 06)
- [ML Observability: Monitoring model behavior over time](https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/model-observability): Monitoring drift and performance with Model Monitor (06)
- [CREATE MODEL MONITOR](https://docs.snowflake.com/en/sql-reference/sql/create-model-monitor): Options and privileges for creating a Model Monitor (06)
- [Snowflake Feature Store](https://docs.snowflake.com/en/developer-guide/snowflake-ml/feature-store/overview): Entities and Feature Views (06)
- [Run an experiment to compare and select models](https://docs.snowflake.com/en/developer-guide/snowflake-ml/experiments): Comparing runs with Experiment Tracking (06)
- [ML Lineage: Trace ML data flow](https://docs.snowflake.com/en/developer-guide/snowflake-ml/ml-lineage): Tracing the lineage of data and models (06)
- [Snowflake Datasets](https://docs.snowflake.com/en/developer-guide/snowflake-ml/dataset): Versioned datasets (07)

### Anomaly detection and Cortex AI

- [Anomaly Detection (Snowflake ML Functions)](https://docs.snowflake.com/en/user-guide/ml-functions/anomaly-detection): `SNOWFLAKE.ML.ANOMALY_DETECTION` (01)
- [AI_FILTER](https://docs.snowflake.com/en/sql-reference/functions/ai_filter): Filtering text with a natural-language condition (04b)
- [AI_CLASSIFY](https://docs.snowflake.com/en/sql-reference/functions/ai_classify): Classifying text (04b, 07)
- [AI_COMPLETE](https://docs.snowflake.com/en/sql-reference/functions/ai_complete): Generation with an LLM, used for judgement rationales (04b, 05, 07)
- [AI_COUNT_TOKENS](https://docs.snowflake.com/en/sql-reference/functions/ai_count_tokens): Estimating the number of input tokens (04b, 07)
- [Cortex AI Function Evaluation and Optimization](https://docs.snowflake.com/en/user-guide/snowflake-cortex/ai-function-studio): Overview of evaluating and optimizing AI functions (07)
- [Evaluate an AI function (AI_FUNCTION_EVALUATION)](https://docs.snowflake.com/en/sql-reference/functions/ai_function_evaluation): Evaluating an AI function (07)
- [Optimize an AI function (AI_FUNCTION_OPTIMIZATION)](https://docs.snowflake.com/en/sql-reference/functions/ai_function_optimization): Optimizing an AI function (07)
- [Cost considerations for Cortex AI Functions](https://docs.snowflake.com/en/user-guide/snowflake-cortex/aisql-cost): How Cortex AI functions are billed
- [Cross-region inference](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cross-region-inference): The `CORTEX_ENABLED_CROSS_REGION` setting
- [Models and regional availability for Cortex AI Functions](https://docs.snowflake.com/en/user-guide/snowflake-cortex/aisql-regional-availability): Models and regions available to AI functions
- [Model access control](https://docs.snowflake.com/en/user-guide/snowflake-cortex/governance-and-availability/model-access-control): Access control per model (Model RBAC)

### HITL and operations

- [About Streamlit in Snowflake](https://docs.snowflake.com/en/developer-guide/streamlit/about-streamlit): Overview of the review app (Streamlit in Snowflake) (05)
- [Limitations and library changes](https://docs.snowflake.com/en/developer-guide/streamlit/limitations): Limitations of Streamlit in Snowflake (05)
- [Migrating between runtime environments](https://docs.snowflake.com/en/developer-guide/streamlit/migrations-and-upgrades/runtime-migration): Differences between the warehouse runtime and the container runtime (05)
- [Introduction to tasks](https://docs.snowflake.com/en/user-guide/tasks-intro): Overview of tasks (06)
- [Create a sequence of tasks with a task graph](https://docs.snowflake.com/en/user-guide/tasks-graphs): Creating and running task graphs (06)
- [Setting up alerts based on data in Snowflake](https://docs.snowflake.com/en/user-guide/alerts): Creating alerts (06)

### Authentication and security

- [Manage packages in notebooks on Container Runtime](https://docs.snowflake.com/en/developer-guide/snowflake-ml/container-runtime-package-management): Installing packages from an Artifact Repository
- [CREATE ARTIFACT REPOSITORY](https://docs.snowflake.com/en/sql-reference/sql/create-artifact-repository): Creating an Artifact Repository
- [Creating and using an external access integration](https://docs.snowflake.com/en/developer-guide/external-network-access/creating-using-external-network-access): Creating and using an External Access Integration (EAI)
- [Key-pair authentication and key-pair rotation](https://docs.snowflake.com/en/user-guide/key-pair-auth): Setting up key-pair authentication
- [Overview of Access Control](https://docs.snowflake.com/en/user-guide/security-access-control-overview): Roles and access control
- [Access control privileges](https://docs.snowflake.com/en/user-guide/security-access-control-privileges): The list of privileges
