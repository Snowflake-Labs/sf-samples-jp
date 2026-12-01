# Troubleshooting

[日本語](../ja/troubleshooting.md)

This guide summarizes common errors and resolutions in the hands-on. Search by symptom.

## Prerequisites and Environment

### `PrerequisiteError: Prerequisites are not met`

The Notebook preparation cell detected that results from a module that must run first are missing and stopped. The message identifies the missing table and the module to run first. See the dependency diagram in the [README](../../README.en.md#modules-and-execution-order).

### `DETECTION_ML_STUDY was not created by this hands-on's administrator setup`

A database with the same name already exists and its comment does not contain the `DETECTION_ML_HANDSON` marker. The setup stops here to avoid damaging existing data.

- If the existing database is no longer needed, remove it (or rename it), then run `setup/01_admin_setup.sql`.
- The administrator setup in `setup/01_admin_setup.sql` also stops without creating anything when an existing object with the same name (Warehouse, Compute Pool, or role) lacks the marker.

### `ModuleNotFoundError: No module named 'common'`

Notebooks load `common/` from the project root. Both the Japanese notebooks (`notebooks/ja/`) and the English notebooks (`notebooks/en/`) use `sys.path.append(os.path.abspath("../.."))`.

- Upload the complete folder and file structure to the Workspace: `README.md`, `README.en.md`, `docs/`, `notebooks/`, `common/`, `jobs/`, `data/`, `setup/`, `pipelines/`, `monitoring/`, `review_app/`, and `requirements.txt`. A Notebook uploaded by itself cannot find the modules.
- Restart the kernel after editing a file under `common/`; imported modules are not automatically refreshed.

### Permission errors (`Insufficient privileges`, `does not exist or not authorized`)

- Confirm that the Notebook session role is `DETECTION_ML_ROLE` (`SELECT CURRENT_ROLE()`). If you run as another role such as `ACCOUNTADMIN`, the tables, views, models and so on that you create are owned by that role and `DETECTION_ML_ROLE` cannot see them. This is why the review app (Streamlit, which runs with the privileges of `DETECTION_ML_ROLE`) and ML functions that cannot use secondary roles fail with `Object '...' does not exist or not authorized`. Check the owners with `SELECT table_schema, table_name, table_owner FROM DETECTION_ML_STUDY.INFORMATION_SCHEMA.TABLES WHERE table_owner <> 'DETECTION_ML_ROLE' AND table_schema <> 'INFORMATION_SCHEMA'`. To fix it, the administrator runs `setup/01_admin_setup.sql` again (it moves the owner of the existing tables, views, functions, models, Experiments, Datasets, Model Monitors, Alerts and Tasks to `DETECTION_ML_ROLE`; no data is deleted). From then on, run as `DETECTION_ML_ROLE`.
- Confirm that the administrator setup completed. `SHOW GRANTS TO ROLE DETECTION_ML_ROLE` should show database OWNERSHIP and USAGE on the Warehouse and Compute Pool. See [privileges.md](design/privileges.md) for the permission design.
- In a shared Workspace, a Notebook cannot run if the account session policy prohibits secondary roles. Use a personal Workspace (see [Which Workspace to use](../../notebooks/en/README.md#which-workspace-to-use)).

### `pip install` fails

The External Access Integration (EAI) may be missing or not configured for the Notebook execution environment. In most cases, required packages are already installed and `pip install` is unnecessary. Only when needed, an administrator runs `setup/01a_admin_pypi_access.sql` and enables the `DETECTION_ML_PYPI_ACCESS` EAI in the Notebook service settings. Trial accounts cannot create an EAI.

### `snowflake-ml-python` API or argument errors in a Workspace notebook

The Workspace runtime was verified on 2026-11-19 with Python 3.12.16, `snowflake-ml-python` 2.5.0, and `xgboost` 3.3.0; the local FULL runs used Python 3.11.6, `snowflake-ml-python` 2.7.0, and `xgboost` 3.2.0. Module 02 V1 was first registered in the Workspace runtime, then reused locally, which changed downstream scored results. The specific contribution of xgboost version versus thread count was not isolated. In the 2026-12-01 re-run, module 02 registered V1 newly in the local environment.
- Check the version with `from snowflake.ml import version; print(version.VERSION)`.
- Use the supported runtime or validate a dependency change before relying on the saved figures.
- See [requirements](design/requirements.md) for the exact Workspace verification scope; it does not verify interactive browser operation.

### Saved outputs are not shown in Snowsight

Notebook outputs are stored per user. Outputs saved by another user's run do not appear on your screen. Run the cells to produce outputs, or view the notebook on GitHub (it includes saved outputs).

### Duplicate notebooks remain at `notebooks/*.ipynb` after an update
After updating a shared Workspace, you may see both the old-layout notebooks at `notebooks/*.ipynb` and the notebooks in `notebooks/ja/` and `notebooks/en/`. By default, `sync_workspace.py` only uploads and does not delete old files (`scripts/setup_environment.py` syncs with `--prune`, so re-running it also removes them; note that the data stage stops when data already exists, so add `--skip-data`, or `--confirm-reset` only when recreating is fine). Re-sync with `uv run python scripts/sync_workspace.py --workspace <DB>.<SCHEMA>.<WORKSPACE> --prune`, or delete the old files in Snowsight. Add `--dry-run` first to see only what would be uploaded and removed.

## ML Jobs (modules 01, 04a, and 05; 06 only when `RETRAIN_JOB = True`)

### A Job remains `PENDING`

- The Compute Pool is starting. Container preparation can take one to two minutes on the first run. `jobs.wait()` displays state changes.
- The Compute Pool lacks sufficient nodes. The Notebook service uses one node and a Job uses another (module 05 submits two Jobs concurrently). Check `active_nodes` and `max_nodes` with `SHOW COMPUTE POOLS LIKE 'DETECTION_ML_POOL'`. The limit is `MAX_NODES` in `setup/01_admin_setup.sql` (default: 3).
- Set `RUN_MODE = "LIGHT"` to run in the Notebook without submitting Jobs.

### A Job becomes `FAILED`

Review logs with `job.get_logs()` or `jobs.show_logs(job)`, noting that only the last 999 lines are available. If a package such as `torch` or `xgboost` is missing, enable EAI and add it through `pip_requirements`, or use `RUN_MODE = "LIGHT"`.

### Local execution reports `OpenSSL.SSL.WantReadError`

When executing from local Jupyter against Snowflake, a temporary network error occasionally caused Model Registry registration to fail. Re-running the same cell succeeded.

## By Module

### 02: Re-running with `REPLACE = True` stops during V1 registration

The first execution assigns the `PRODUCTION` alias to `V1` of `FRAUD_XGB`. For safety, a version carrying `PRODUCTION` is not replaced. With the default `REPLACE = False`, the Notebook reuses registered `V1` and proceeds. To register a retrained model, use a new version name or rebuild the environment with `setup/99_teardown.sql`.

### 04b: AI function errors (model unavailable or permission denied)

- The preparation cell calls `AI_COMPLETE` for one record to check availability. If it fails, it displays likely causes and resolutions.
- `LLM_MODEL` in the parameter cell specifies the model. Availability depends on the account region and cross-region inference configuration. Use `SHOW CORTEX BASE MODELS` to see available models. Use `SHOW PARAMETERS LIKE 'CORTEX_ENABLED_CROSS_REGION' IN ACCOUNT` to check cross-region configuration. Consult an administrator before changing it because it affects where data is processed.
- `setup/01_admin_setup.sql` grants `USE AI FUNCTIONS` and `SNOWFLAKE.CORTEX_USER`.
- See [requirements.md](design/requirements.md) for details.
- English data is available in `RAW.INQUIRIES_EN`, with the same categories for each `INQUIRY_ID`; English Notebooks use `LANG` to select data and prompts, writing results to `RESULTS.INQUIRY_JUDGEMENTS_EN`.

### 05: The review queue was recreated after re-running (do decisions entered in the application remain?)

The queue cell of module 05 deletes all rows of `REVIEW.QUEUE` and rebuilds it (`TRUNCATE`). `REVIEW.DECISIONS`, which includes the decisions entered in the review application, is not deleted by default; it is deleted only when the parameter `RESET_DECISIONS = True`. Decisions entered in the application are used for the confirmed labels together with the scenario decisions. To reproduce only the scenario, set `RESET_DECISIONS = True` and run again from that cell (decisions entered in the application are also deleted).

### 05: In the review application, a second review is refused as the "same reviewer", or everybody is recorded under the same name

The review application runs with owner's rights, so SQL `CURRENT_USER()` returns the app owner no matter who is using it. The application therefore records the reviewer by the Streamlit `st.user` user name (or the email address if there is no user name). Only when no name can be read from `st.user` (for example in a local run) does it fall back to `CURRENT_USER()` and show a warning that everybody gets the same name. In that state a second review is refused. To try the double check and the manager decision, sign in as different users.

### 05: The manager's final decision cannot be recorded, or anybody can record it

The third, final decision can be recorded only by users registered in the table `REVIEW.MANAGERS` (column `USER_NAME`); other users are refused. While the table is empty, the allow-list counts as not configured, so anybody can record the decision and the screen shows a warning (for trying it alone while learning). Register the same string that the screen shows as the reviewer name, for example `INSERT INTO DETECTION_ML_STUDY.REVIEW.MANAGERS VALUES ('<user_name>');`.

### 05: Use `?streamlit-lang=en` to switch the review application to English (`?lang=en` does not work)

Streamlit in Snowflake prefixes query-parameter keys with `streamlit-`. Append `?streamlit-lang=en` to the app URL (the app code still sees the key `lang`). Alternatively, select `English` in the sidebar language selector.

### 05: The review application does not open

- The Streamlit application can take several minutes to start initially. Open `DETECTION_ML_REVIEW_APP` from **Projects > Streamlit** in Snowsight.
- The application runs on `SYSTEM_COMPUTE_POOL_CPU`. Confirm that `setup/01_admin_setup.sql` grants its USAGE privilege.
- The application runs with the owner (`DETECTION_ML_ROLE`) privileges. Sharing it with users in another role requires USAGE on the application.
- If the application does not start (the error screen stays), read the logs of the app container. The container is created when the app is opened for the first time.

  ```sql
  SHOW SERVICES IN SCHEMA DETECTION_ML_STUDY.REVIEW;  -- use the name of the row whose managing_object_name is DETECTION_ML_REVIEW_APP
  SELECT SYSTEM$GET_SERVICE_LOGS('DETECTION_ML_STUDY.REVIEW.<name>', 0, '<name in lower case>', 200);
  ```

  If the log says `Could not find a pyproject.toml or requirements.txt`, `pyproject.toml` is missing from the stage `@DETECTION_ML_STUDY.REVIEW.STREAMLIT_STAGE/app/` (check with `LIST`). Recreate the app with `uv run python scripts/setup_environment.py --skip-admin --skip-data --skip-workspaces` (it uploads `review_app/pyproject.toml` and attaches the artifact repository).
- If package installation fails, check that `artifact_repositories` in `SHOW STREAMLITS` is not empty and that `DETECTION_ML_ROLE` has `SNOWFLAKE.PYPI_REPOSITORY_USER` (granted if the administrator ran `setup/01_admin_setup.sql`).
- Check the owner of the old app before recreating it. If you ran notebook 05 as `ACCOUNTADMIN`, the app is owned by `ACCOUNTADMIN` and `DETECTION_ML_ROLE` cannot recreate it. In that case the administrator runs `DROP STREAMLIT DETECTION_ML_STUDY.REVIEW.DETECTION_ML_REVIEW_APP;` and the app is then recreated as `DETECTION_ML_ROLE`.

### 06: Task, Alert, or Model Monitor errors

- Running Tasks and Alerts requires account `EXECUTE TASK` and `EXECUTE ALERT` privileges (`EXECUTE ALERT` can only be granted by ACCOUNTADMIN). The administrator setup includes these grants.
- If Model Monitor does not show metrics, check the monitoring target period. It displays aggregates for recent periods. Synthetic data may not appear when its period is too old; see the Notebook explanation. The returned period changes with the run date: the 2026-12-01 run returned daily metrics for 29 days, 2026-10-03 to 2026-10-31.
- ML Lineage (`SNOWFLAKE.CORE.GET_LINEAGE`) requires Enterprise Edition or higher. Where unavailable, the lineage cell displays “Could not retrieve lineage” and continues.
- At completion, confirm that Tasks, Alerts, and Model Monitor are `SUSPEND`ed. The `state` shown by `SHOW TASKS IN DATABASE DETECTION_ML_STUDY` should be `suspended`.

### 04a: Image or result tables are absent in an existing environment
For an environment created before 2026-11-19, run 00 first. Only when 00 cannot be rerun, run `from common import data_load; data_load.load_images(session)`, run `USE DATABASE DETECTION_ML_STUDY;`, and then execute only the `RESULTS.AE_IMAGE_SCORES` and `RESULTS.AE_IMAGE_RECON_SAMPLES` table definitions in `setup/02_tables.sql` (they are in the middle of the file). Earlier `FRAUD_AE`, `RESULTS.AE_SCORES`, and `AE_RECON_SAMPLES` objects can remain in upgraded environments; teardown removes them.

### 07: Evaluate / Optimize does not complete, or cost is missing
- Optimize is asynchronous. Rerun the status cell and do not run the following cells until it reports completion (`COMPLETED`).
- `EXECUTE EXPERIMENT` can run only once. Recreate it with `CREATE OR REPLACE EXPERIMENT` to retry. Dataset `ADD VERSION` also has no `IF NOT EXISTS`, so follow the notebook rerun procedure.
- In this account on 2026-11-18/19, documented `test_score` and `is_frontier` were not returned, so the notebook uses `pareto_frontier_runs` from `DESCRIBE EXPERIMENT`.
- `SERVERLESS_EXPERIMENT_HISTORY` and Cortex usage history lag. If history is incomplete, rerun only the cost cell later. Platform-record timestamps use US Pacific time (PST, UTC-8); measurement dates use JST.
- Optimize candidates vary under identical conditions, so use the holdout and business-metric gate for promotion.
- OpenAI models can be unavailable under a cross-region configuration. Module 07 does not require them.

### 07: New-arrival or result tables are absent in an existing environment
Follow the 07 prerequisite message: run 00 first. Only when 00 cannot be rerun, run `from common import data_load; data_load.load_inquiries_new(session)`, then execute the module 07 definitions at the end of `setup/02_tables.sql` (`LLM_JUDGEMENTS` and `LLM_REVIEW_QUEUE`).

## Cost

### Charges continue when nothing is being used

- A Workspace Notebook service continues to run until its default 24-hour idle timeout even without interaction, and the Compute Pool accrues charges during that time. Stop the service after use. You can choose a shorter timeout when creating a service.
- Check for running Tasks or Alerts with `SHOW TASKS` and `SHOW ALERTS`.
- When finished, run [1 Stop / 停止] in `setup/99_teardown.sql`. To remove the environment completely, run through [3 Delete / 削除].

### Cleanup: choose a Warehouse other than `DETECTION_ML_WH` before [3 Delete / 削除]
Block [3 Delete / 削除] of `setup/99_teardown.sql` first checks the mark (`DETECTION_ML_HANDSON` in the comment) of every target (database, Compute Pool, EAI, role, and Warehouse) and stops without deleting anything if one of them lacks it. When the check passes, it deletes the database, the Compute Pool, the EAI, the role, and finally the Warehouse `DETECTION_ML_WH`. The block reads the results of `SHOW` with `RESULT_SCAN`, so it needs a Warehouse. Before you run it, select a Warehouse other than `DETECTION_ML_WH` in the Snowsight worksheet (for example `COMPUTE_WH` or any other existing Warehouse you can use). If `DETECTION_ML_WH` stays selected, that Warehouse is dropped inside the same block. If it stops because a mark is missing, check the targets with the `SHOW` statements in [2 Check / 確認].
