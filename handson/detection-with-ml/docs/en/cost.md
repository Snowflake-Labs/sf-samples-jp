# Cost and Duration Estimates

[日本語](../ja/cost.md)

## 1. Sources of Cost

| Resource | When it is used | What to check |
|---|---|---|
| Notebook service and Compute Pool | All Workspace Notebooks run in Container Runtime on a Compute Pool. ML Jobs also use Compute Pool nodes. | The Notebook service default idle timeout is 24 hours. Choose a shorter timeout and stop the service after use. |
| ML Jobs | `FULL` runs for 01, 04a, and 05 submit ML Jobs. | Cold starts and node waits can increase duration. `LIGHT` runs the same script in the Notebook process. |
| Warehouse | Data preparation, SQL aggregation, inference, Tasks, Alerts, and Model Monitor processing use `DETECTION_ML_WH`. | Setup creates an XSMALL warehouse with `AUTO_SUSPEND = 60`. |
| Cortex AI functions | 04b and 07 call AI functions. | 04b processes 300 records in FULL and 60 in LIGHT, and estimates inputs with `AI_COUNT_TOKENS`. |
| Serverless Experiments | 07 runs Evaluate and Optimize. | Experiment compute and Cortex inference tokens are separate meters. History can lag. |
| Tasks, Alerts, Model Monitor, Streamlit | 05 and 06 create or execute these services. | Use `SUSPEND` or teardown when they are not needed. |

Costs vary by account configuration, region, edition, runtime, data volume, and model selection. This document does not list credit prices or monetary amounts. See the [Snowflake pricing page](https://www.snowflake.com/pricing/) for current pricing.

## 2. Existing Modules 00-06 Measurements (2026-11-10)

The following values were measured from local Jupyter connected to Snowflake on 2026-11-10. The warehouse was XSMALL and the Compute Pool was `CPU_X64_S`. Module 04a here is the earlier tabular AutoEncoder, not the current image AutoEncoder. Module 00 was measured before the image and new-arrival generation was added and does not include its current generation time. ML Job cold starts are included; values can vary by tens of seconds between environments and runs.

| Module | FULL | LIGHT | Main compute |
|---|---:|---:|---|
| 00 Data preparation | 36 s | 39 s | XSMALL warehouse, Notebook service |
| 01 Unsupervised anomaly detection | 237 s | 95 s | XSMALL warehouse, Notebook service, ML Job in FULL |
| 02 Supervised fraud detection | 77 s | 96 s | XSMALL warehouse, Notebook service |
| 03 Metrics and thresholds | 9 s | 7 s | XSMALL warehouse, Notebook service |
| 04a AutoEncoder (earlier tabular version) | 129 s | 39 s | Notebook service, ML Job in FULL |
| 04b LLM compliance classification | 55 s | 64 s | XSMALL warehouse, Notebook service, Cortex AI functions |
| 05 Human-in-the-Loop | 259 s | 124 s | XSMALL warehouse, Notebook service, ML Job in FULL, Streamlit deployment |
| 06 MLOps | 309 s | 287 s | XSMALL warehouse, Notebook service, Tasks, Model Monitor, Alert |

`FULL` runs the complete processing. `LIGHT` avoids submitting ML Jobs by running the same script in the Notebook and reduces LLM record counts. `RUN_MODE` exists in 01, 04a, 04b, 05, and 07. Modules 00, 02, 03, and 06 have no `RUN_MODE`; each column is a separate timing of the same processing.

## 3. Environment Rebuild and Measurements

### 3.1 Local FULL (2026-12-01)

On 2026-12-01, the Japanese and English notebooks were run separately as follows.

1. Remove the `DETECTION_ML_*` objects with `setup/99_teardown.sql`.
2. Set up the admin SQL and the data with `scripts/setup_environment.py --skip-app --skip-workspaces` (`validate` was 27/27 OK in both runs). The Workspaces were not synced in this run.
3. Run 00 through 07 from top to bottom as `DETECTION_ML_ROLE` with `FULL` from local Jupyter.

The following are the whole-notebook durations in seconds in the fresh `CPU_X64_M` environment. The historical 2026-11-10 `CPU_X64_S` table remains in section 2.

| Module | Japanese local FULL | English local FULL |
|---|---:|---:|
| 00 | 56 s | 57 s |
| 01 | 258 s | 248 s |
| 02 | 80 s | 94 s |
| 03 | 7 s | 7 s |
| 04a | 125 s | 124 s |
| 04b | 59 s | 48 s |
| 05 | 262 s | 183 s |
| 06 | 355 s | 290 s |
| 07 | 393 s | 354 s |

Local execution used Python 3.11.6, `snowflake-ml-python` 2.7.0, and `xgboost` 3.2.0. The duration of 07 varies with the result of the Optimize search (how many candidates there are and whether they succeed). The English 07 figure (354 s) is from a re-run; in another English run on 2026-12-01, two Optimize candidates (ITER_2 and ITER_3) ended as FAILED and the gate was held, which took 210 s. Optimize results vary from run to run, and candidates can end as FAILED. LIGHT was not remeasured in this re-run, so section 2 and saved-output LIGHT values are not compared directly with this latest FULL run.

### 3.2 Workspace headless execution (2026-11-19)

The 2026-11-19 Workspace headless verification used only `DETECTION_ML_ROLE` with `CREATE/EXECUTE NOTEBOOK PROJECT`, `RUNTIME 'V3-CPU-PY3.12'`, Compute Pool `DETECTION_ML_POOL`, and Warehouse `DETECTION_ML_WH`. It includes container start and used Python 3.12.16, `snowflake-ml-python` 2.5.0, and `xgboost` 3.3.0.

| Module | Japanese Workspace FULL | English Workspace FULL |
|---|---:|---:|
| 00 | 235 s | Not run |
| 01 | 352 s | Not run |
| 02 | 205 s | Not run |
| 03 | 107 s | Not run |
| 04a | 214 s | 225 s |
| 04b | 143 s | 138 s |
| 05 | 306 s | Not run |
| 06 | 432 s | Not run |
| 07 | 480 s | 505 s |

`EXECUTE NOTEBOOK PROJECT` does not make cell outputs retrievable through SQL, so the Workspace runs verify completion but not output-value equality. Notebook Project objects are now called Code Bundles; this syntax is an optional CI-style headless verification route. The normal learner path remains interactive Snowsight Workspace Notebooks.

### 3.3 Cost of 07

In the 2026-12-01 re-run, the serverless Experiment history had reflected 0 of 6 Experiments in the Japanese run (reflection takes tens of minutes to hours), so no credits appear in its output. In the English re-run, all 6 of 6 Experiments were reflected, for 0.0836 serverless credits in total (0.0150, 0.0191, 0.0127, 0.0142, 0.0123, and 0.0103). The Japanese serverless value below is therefore the 2026-11-19 value. The inference-token history was "0.0253 for this language's functions + 1.0176 that cannot be split by language" credits in Japanese and "0.0195 + 0.7654" in English (including the `AI_CLASSIFY` evaluations and Optimize; other calls of the same role in the same range can be included). The notebook counts about 2,713 calls in both languages.

In the 07 FULL runs reviewed earlier, on 2026-11-19, in Japanese and English, all six Experiments were reflected in history; serverless Experiment credits were 0.2143 (Japanese) and 0.2079 (English). Inference-token history was about 1.1 credits per language run, but only 0.0619 Japanese and 0.0492 English credits can be directly attributed to that language's functions; the remainder comes from `AI_CLASSIFY` evaluations and Optimize and cannot be split reliably by language. The notebook counts about 2,713 calls before the uncountable Optimize calls. The saved LIGHT header remains a measured range of 0.06-0.12 serverless and 0.15-0.2 inference-token credits, with about 370 countable calls. Token figures include `AI_COMPLETE` and `AI_CLASSIFY`; histories are attributed by role and hour, so other same-role activity can affect estimates.

In the 2026-12-01 re-run, the displayed input-token estimate put `AI_CLASSIFY` at about 9.8x V2 per 1,000 judgements in Japanese (V2 is `ITER_7`; about 27.6x V1) and about 9.9x in English (V2 is `ITER_2`; about 30.2x V1). The following 2026-11-19 values were not remeasured. The displayed input-token estimate puts `AI_CLASSIFY` at about 7.7x V2 per 1,000 judgements in both languages. The initial Optimize cost breaks even at about 850-1,100 judgements per language. The final V2 candidates cost 2.76x (Japanese) and 2.87x (English) the seed (on 2026-12-01: 1.90x in Japanese and 2.02x in English). Improving a function is billed through serverless Experiments and judging text through Cortex AI functions, so use both meters.

This setup does not grant access to `SNOWFLAKE.ACCOUNT_USAGE`. When that permission or usage history is unavailable, the 07 cost cell prints guidance and continues. Only when cost reporting is needed, an administrator can grant the learner role either the `SNOWFLAKE.USAGE_VIEWER` database role or `IMPORTED PRIVILEGES` on database `SNOWFLAKE`, following the [ACCOUNT_USAGE documentation](https://docs.snowflake.com/en/sql-reference/account-usage). After history arrives, rerun the 07 cost cell rather than the entire notebook.

## 4. Reducing Cost

- Start with `RUN_MODE = "LIGHT"` while checking prerequisites.
- In 07, retain the single `llama3.1-8b` candidate in LIGHT; do not add models or budget until the baseline is understood.
- Use `AI_COUNT_TOKENS` before large LLM workloads.
- Select a short Notebook-service idle timeout and stop it when finished.
- Suspend Tasks, Alerts, Model Monitor, and the Compute Pool after use.
- Before deleting the environment, use the check block in `setup/99_teardown.sql` to confirm targets, then run the delete block.

## 5. Estimating Usage

04b uses `AI_COUNT_TOKENS` before classification. FULL evaluates 300 inquiries and LIGHT a stratified sample of 60. Module 07 reports both billing meters and call counts, but `ACCOUNT_USAGE` can lag and its estimate is empty in a new environment until history arrives. Check consumption after a run in Snowsight under **Admin > Cost Management** and compare the relevant Warehouse, Compute Pool, Cortex AI functions, and serverless services.