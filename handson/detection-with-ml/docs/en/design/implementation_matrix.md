# Implementation Approach Record

[日本語](../../ja/design/implementation_matrix.md)

The implementation approach for each method was selected in the following priority order.

1. **Built-in Snowflake capabilities** (SQL ML functions and Cortex AI functions)
2. **`snowflake.ml` APIs** (Model Registry, Feature Store, Experiment Tracking, Jobs, and others)
3. **Custom Python implementations run as ML Jobs** (methods not provided by `snowflake.ml`)

Training, inference, and aggregation run on Snowflake compute (warehouses, Container Runtime notebooks, and Compute Pools). `to_pandas()` is used only for small aggregated results used for visualizations and evaluation.

| Module | Method | Implementation approach | Execution environment | Rationale |
|---|---|---|---|---|
| 01 | Z-score | SQL (window functions) | Warehouse | Easy to explain and needed as a baseline |
| 01 | Time-series anomaly detection | `SNOWFLAKE.ML.ANOMALY_DETECTION` (SQL) | Warehouse | Built-in capability that can handle multiple series in one model |
| 01 | Isolation Forest | scikit-learn (inside the notebook) | Container Runtime notebook | The data is small (a few thousand rows), so ML Job cold-start time would exceed training time |
| 01 | LOF | scikit-learn (`jobs/lof.py`) | ML Job (inside the notebook in LIGHT mode) | An example for experiencing the ML Jobs workflow of submission, status, and logs using a custom script. `snowflake.ml.modeling` also provides `LocalOutlierFactor` / `IsolationForest` wrappers, but this example uses scikit-learn directly |
| 02 | Logistic regression, XGBoost | scikit-learn / xgboost (`common/fraud_train.py`) -> registered in Model Registry | Container Runtime notebook | Uses the published scikit-learn-compatible API and enables SQL inference after registration |
| 02 | Batch inference | Model Registry `run()` / SQL `MODEL(...)!PREDICT_PROBA` | Warehouse | Performs inference without moving data outside Snowflake |
| 03 | Evaluation metrics and thresholds | `common/metrics.py` (pandas) and SQL aggregation | Notebook, warehouse | Demonstrates that metrics such as the confusion matrix can also be calculated with SQL |
| 04a | Image AutoEncoder | PyTorch (`jobs/train_image_autoencoder.py`) -> Model Registry | ML Job (inside the notebook in LIGHT mode) | A convolutional AutoEncoder is not provided by `snowflake.ml.modeling`, so PyTorch runs through ML Jobs. It compares mean MSE over the interior with top-k error to show how averaging can hide small defects. |
| 04b | LLM compliance assessment | `AI_FILTER` / `AI_CLASSIFY` / `AI_COMPLETE` / `AI_COUNT_TOKENS` | Warehouse (Cortex AI functions) | Built-in capabilities that provide one-line SQL classification and advance cost estimation |
| 05 | Review queue and routing | SQL | Warehouse | Manages routing thresholds in SQL so Tasks can use them as well |
| 05 | Review application | Streamlit in Snowflake (`review_app/`) | Streamlit (container runtime) | Keeps the interface for human decisions in the same account. Reviewers are identified with `st.user` (`CURRENT_USER()` is the same for everybody under owner's rights), and managers are restricted by the `REVIEW.MANAGERS` allow-list |
| 05 | Retraining | xgboost (`jobs/retrain.py`) -> registered in Model Registry | ML Job (inside the notebook in LIGHT mode) | Incorporates review outcomes as labels for retraining |
| 06 | Feature management | Feature Store (`snowflake.ml.feature_store`) | Warehouse | Reuses features and keeps training and inference consistent |
| 06 | Experiment comparison | Experiment Tracking (`snowflake.ml.experiment`) | Notebook | Compares metrics across training configurations |
| 06 | Version management and promotion | Model Registry versions and aliases (`PRODUCTION` / `CHALLENGER`) | Warehouse | Promotes and rolls back by reassigning aliases |
| 06 | Scheduled processing | Task graph (`pipelines/fraud_dag.sql`) | Warehouse | Runs scoring -> queue -> metrics -> drift checks. The DDL of `RESULTS.INFERENCE_LOG` and `MONITORING.BAND_CONFIG` is kept in `setup/02_tables.sql`; the Task graph does not define them |
| 06 | Monitoring | Model Monitor (`monitoring/monitor.sql`), Alert (`monitoring/alert.sql`), PSI (`common/mlops.py`) | Warehouse | Monitors performance and drift and raises alerts |
| 06 | Lineage | ML Lineage | Warehouse | Traces from data through the model |
| 07 | LLMOps | `CREATE AI FUNCTION`, Datasets, `AI_FUNCTION_EVALUATION` / `AI_FUNCTION_OPTIMIZATION` | Serverless Experiments, warehouse | Built-in Evaluate / Optimize and versioned AI functions demonstrate evaluation, quality/cost selection, holdout gating, promotion, and rollback. `AI_CLASSIFY` is a built-in baseline; Optimize targets a custom AI function or function body that calls `AI_COMPLETE` exactly once. The promotion gate requires all three: a gain of at least 0.02 in the holdout business score, a cost of at most 5x the seed, and a drop of at most 0.05 on the new-arrival slice. The tolerance epsilon for the comparison with the built-in function is also 0.02 (the same value as the gate's gain). |

## RUN_MODE (FULL / LIGHT)

- In modules that use ML Jobs (01, 04a, 05), `FULL` submits work to a Compute Pool through `jobs.submit`; `LIGHT` runs the same script in the notebook process through `jobs.run_local`. Scripts implement `main(argv, session)`, so both paths create the same result tables and model versions. Module 06 has no `RUN_MODE`; it submits `jobs/retrain.py` as an ML Job only when `RETRAIN_JOB = True` (the default is `False`, using V2 registered by module 05).
- In 04b, `FULL` evaluates all 300 records with the LLM and `LIGHT` evaluates a stratified sample of 60.
- In 07, `FULL` uses `llama3.1-8b` and `claude-haiku-4-5` as candidates; `LIGHT` uses only `llama3.1-8b`. Both use `claude-sonnet-4-6` as the model that produces improvement proposals (reflection model), `balanced` strategy, and `ultra-light` budget. Evaluate repeats three times in FULL and once in LIGHT.

## Feature availability

Feature availability (GA / Preview), required editions, regions, and privileges can change. The findings and their verification date are recorded in [`requirements.md`](requirements.md).
