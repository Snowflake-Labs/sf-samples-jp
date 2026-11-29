[日本語](../ja/README.md) | [Folder guide](../README.md) | [Main README](../../README.en.md)

# Running the Hands-on in Snowsight

This guide explains how participants run the notebooks in Snowsight **after** an administrator has completed `scripts/setup_environment.py` or setup steps 2-3 in the main README. For the estimated time for each module, see the [execution-order table in the main README](../../README.en.md#modules-and-execution-order). UI labels below are English labels as of November 2026.

| Who | Responsibility |
|---|---|
| Administrator | Prepares the environment, shared Workspaces, role, data, and review app; performs cleanup when needed. |
| Participant | Opens the Workspace with `DETECTION_ML_ROLE` and runs the notebooks in order. |

> [!IMPORTANT]
> **Use one environment per participant.** Participants share `DETECTION_ML_STUDY`, so people running notebooks at the same time overwrite each other's results. Give each learner a separate account/environment, or have learners take turns.

To enable another user to participate (when taking turns), the administrator grants this role. The shared Workspaces are owned by `DETECTION_ML_ROLE`.

```sql
GRANT ROLE DETECTION_ML_ROLE TO USER <user>;
```

## 1. Sign in and switch role

1. Sign in at `https://app.snowflake.com/<org>/<account>`.
2. In the lower-left corner, select your name, then select **Switch role** and choose `DETECTION_ML_ROLE`.
3. The current role determines which Workspaces appear. The role picker inside a notebook does not change the Workspaces you can see. See the official [Workspaces documentation](https://docs.snowflake.com/en/user-guide/ui-snowsight/workspaces).

## 2. Open the Workspace

1. Open **Projects » Workspaces**.
2. Open the **Workspaces** menu and select **Shared**.
3. Select `DETECTION_ML_JA` for Japanese or `DETECTION_ML_EN` for English. `setup_environment.py` creates these Workspaces.
4. If you uploaded the files to a personal Workspace by following step 3 in the main README, open that Workspace instead.
5. Confirm that folders such as `notebooks/ja/`, `notebooks/en/`, `common/`, and `jobs/` exist.

The Workspace URL printed at the end of `setup_environment.py` is best effort (the URL format is not documented). If it does not open, open the Workspace as described above and use **Share » Copy URL** on a file to get its URL. Anyone with access to the Workspace can open that link. See the official [shared Workspace documentation](https://docs.snowflake.com/en/user-guide/ui-snowsight/workspaces-shared).

> [!WARNING]
> **Everyone with `DETECTION_ML_ROLE` can edit and publish the files in a shared Workspace.** Changing a parameter (such as `RUN_MODE`) in a shared Workspace notebook creates a draft. **Do not select Publish**, because that changes the files for other participants. To keep your own edits, copy the whole tree (all folders) to your own **My Workspace** with **Copy to** and work there. The secondary-roles limitation (see troubleshooting below) applies only to shared Workspaces.
> When an administrator re-runs `setup_environment.py`, the shared Workspaces are re-synced (prune and COMMIT). Files under the synced folders can be overwritten or removed.

## 3. Create a notebook service

1. Open `notebooks/en/00_setup_data.ipynb`.
2. When prompted to run, connect to a notebook service and create a service.
3. Choose these settings.

| Setting | Value |
|---|---|
| **Runtime version** | Keep the default, **Latest (3.0)** (recommended). |
| Compute pool | `DETECTION_ML_POOL` |
| **Idle timeout** | Choose a short value, for example 60 minutes. The default is 24 hours and continues to incur charges while idle. |
| **External access integrations** | Select one only if the administrator created `DETECTION_ML_PYPI_ACCESS` and extra packages are required. |

Each service belongs to one user and consumes one Compute Pool node. For setup details, see [Notebook compute setup](https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-compute-setup).

4. At the upper left of the notebook editor, select `DETECTION_ML_ROLE` as the role and `DETECTION_ML_WH` as the warehouse.

> [!NOTE]
> P7-Z1 completed Japanese 00-07 in Workspace headless execution using `RUNTIME 'V3-CPU-PY3.12'` (Python 3.12.16, `snowflake-ml-python` 2.5.0, and `xgboost` 3.3.0). Local FULL used Python 3.11.6, `snowflake-ml-python` 2.7.0, and `xgboost` 3.2.0. The runtime difference was observed to change module 02's registered V1 and downstream figures. English 00-03, 05, and 06, interactive browser operation in Snowsight, and human operation of the Streamlit review screen remain unverified. If an API error occurs, see [troubleshooting](../../docs/en/troubleshooting.md). Installing 2.7.0 with `!pip install` requires the PyPI EAI. See the official [runtime package documentation](https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-packages-runtime).

## 4. Run a notebook

1. Use **Run all** to execute top to bottom, or run cells with **Shift+Return**. The **Run all** shortcut is Cmd/Ctrl+Shift+Return.
2. To stop execution, select **Stop** at the top of the notebook.
3. After editing a file in `common/`, select **Connected » Restart kernel**. Imported modules are not normally refreshed automatically.
4. In the parameter cell, set `RUN_MODE` to `FULL` or `LIGHT` where it exists. Keep `LANG` as `"en"` in English notebooks.
5. Checkpoint cells use `assert` statements to check prerequisites and print the cause and fix when they stop. Run the earlier module named in the message.

Notebook outputs are shown per user who executed the notebook. The documentation does not state whether saved outputs in uploaded `.ipynb` files appear in Snowsight. If you do not see them, run the cells or view the files on GitHub. For execution, stopping, and kernel restart, see [running notebooks](https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-edit-run).

## 5. Run modules in order and inspect results

Run 00 first. `setup_environment.py` has already loaded the data, and running 00 is still safe: it recreates the same data (seed 42). However, it empties the `RAW`, `FEATURES`, and `CREATE OR REPLACE` tables in `RESULTS`, `REVIEW`, and `MONITORING`. If results from other modules already exist, it needs `CONFIRM_RESET = True` (the guard stops it otherwise), so run 00 at the very start. Modules 01, 04a, 04b, and 07 can run independently after 00; 07 is recommended after 04b. Module 03 requires 02; 05 requires 02; and 06 requires both 02 and 05.

| Module | Where to inspect the result |
|---|---|
| 00 | Creates `RAW.*`, including `RAW.INQUIRIES_EN`, `RAW.INQUIRIES_NEW(_EN)`, and `RAW.INSPECTION_IMAGES`. |
| 01 | The ML Job may appear in **Monitoring » Services & jobs**. This is an inference and is not verified. |
| 02 | Open `FRAUD_XGB` under **AI & ML » Models**. |
| 03 | Use scores from 02 and inspect metrics and thresholds in the notebook. |
| 04a | Open `INSPECTION_AE` under **AI & ML » Models**. In the notebook, compare the input image, reconstruction, and error map. |
| 04b | `LANG` selects the data, prompts, and result table. Inspect the result table in the notebook. |
| 05 | Open `DETECTION_ML_REVIEW_APP` under **Projects » Streamlit**. Choose English in the sidebar, or append `?streamlit-lang=en` to the app URL. |
| 06 | Inspect **AI & ML » Features**, **AI & ML » Experiments**, **AI & ML » Models → FRAUD_XGB → Monitors**, **Transformation » Tasks → Task Graphs**, **Monitoring » Alerts**, and **Catalog » Explorer → Lineage**. Alerts created with SQL are expected to appear under **Monitoring » Alerts**, but this is not verified. Lineage requires Enterprise Edition and the `VIEW LINEAGE` privilege. |
| 07 | In the notebook, inspect AI functions, Evaluate / Optimize experiments, the holdout gate, and `PROMOTION_LOG`. Requires `SNOWFLAKE.CORTEX_USER`, `USE AI FUNCTIONS`, and access to `llama3.1-8b`, `claude-haiku-4-5`, and `claude-sonnet-4-6` when Model RBAC applies; confirm cross-region availability. Optimize is asynchronous: rerun the status cell and continue after it completes. P7-Z1 English FULL took 505 seconds in Workspace headless execution and 361 seconds locally. The earlier reviewed LIGHT duration was 301 seconds and was not remeasured in P7-Z1. Both modes bill Cortex and serverless Experiment meters; rerun only the cost cell after `ACCOUNT_USAGE` history arrives. |

Streamlit in Snowflake requires the `streamlit-` prefix for URL query parameters. Use `?streamlit-lang=en`, not `?lang=en`. See [Streamlit limitations](https://docs.snowflake.com/en/developer-guide/streamlit/limitations). For Model Registry and Model Monitor screens, see the [Models UI](https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/snowsight-ui) and [Model Observability](https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/model-observability).

> [!NOTE]
> If an environment created before 2026-11-19 lacks the image or image-result tables for 04a, run 00 first. Only when 00 cannot be rerun, run `from common import data_load; data_load.load_images(session)`, then execute the `AE_IMAGE_*` table definitions at the end of `setup/02_tables.sql`.
>
> If an environment created before 2026-11-19 fails 07's prerequisite check because the new-arrival or result tables are missing, run 00 first. Only when 00 cannot be rerun, follow the notebook message: run `from common import data_load; data_load.load_inquiries_new(session)`, then execute only the module 07 table definitions at the end of `setup/02_tables.sql` (`LLM_JUDGEMENTS` and `LLM_REVIEW_QUEUE`).

## 6. Suspend services and clean up

1. When you finish with a notebook, open **Connected**, hover over the service name, and select **Suspend**.
2. To remove a service, open **Connected » Manage service**, then in **Services & jobs** select **Drop** from the target service menu.
3. At the end, module 06 returns the Task graph, Alert, and Model Monitor to `SUSPEND`. Check its output.
4. The Compute Pool auto-suspends after 600 seconds and the warehouse after 60 seconds. Suspend the notebook service first.

Only an administrator should delete the entire environment. Block `[3 Delete / 削除]` of `setup/99_teardown.sql` drops the database `DETECTION_ML_STUDY`, which also deletes the shared Workspaces inside it. Therefore, do not run it from a file in a shared Workspace. Run it from a SQL file in **My Workspace** as follows:

1. Copy `setup/99_teardown.sql` to My Workspace with **Copy to**, or create a new SQL file in My Workspace and paste the contents.
2. Switch to a role that can use `ACCOUNTADMIN` (each block starts with `USE ROLE ACCOUNTADMIN`).
3. Select each block and run it with **Run selected** (Cmd+Return / Ctrl+Enter), in this order. Running the whole file from top to bottom also works.
   - `[1 Stop / 停止]`
   - `[2 Check / 確認]`
   - `[3 Delete / 削除]` (irreversible)

## 7. Common problems

| Symptom | Action |
|---|---|
| Workspace is not visible | Switch to `DETECTION_ML_ROLE` and confirm the administrator granted you the role. |
| A notebook cannot run in a shared Workspace | If the account session policy blocks secondary roles, notebooks cannot run in shared Workspaces. Upload the files to a personal Workspace and run them there. |
| A prerequisite check stops | Run the earlier module named in the error. |
| An AI function errors | Check privileges, model availability, and region. See the 04b messages and troubleshooting. |
| A package or API version errors | Review the Container Runtime version note above; use the PyPI EAI only when needed. |
| An idle service continues billing | Suspend the service from **Connected**. |

For details, see [troubleshooting](../../docs/en/troubleshooting.md) and [cost and runtime](../../docs/en/cost.md).
