# Production Operations Checklist

[日本語](../../ja/concepts/mlops_checklist.md)

## What You Will Learn

- Checklist items for operating a detection model from development through monitoring, retraining, and rollback.
- Why promotion should include approval, auditing, cost, and explainability rather than model performance alone.
- Why to combine drift metrics with performance monitoring based on confirmed labels.

## Related Modules

| Module | Related content |
|---|---|
| [02 Supervised fraud detection](../../../notebooks/en/02_fraud_detection.ipynb) | Training, Model Registry, batch inference, feature importance |
| [03 Metrics and thresholds](../../../notebooks/en/03_metrics_and_threshold.ipynb) | Thresholds, expected cost, Precision@K |
| [05 Human-in-the-Loop](../../../notebooks/en/05_human_in_the_loop.ipynb) | Review labels and retraining |
| [06 MLOps](../../../notebooks/en/06_mlops.ipynb) | Feature Store, Experiment Tracking, Registry, Tasks, monitoring, promotion, rollback |
| [07 LLMOps](../../../notebooks/en/07_llmops.ipynb) | Versioned AI functions and Datasets, Evaluate / Optimize, promotion gates, and rollback |

## Operating Loop

```mermaid
flowchart LR
  A["Development: features and evaluation"] --> B["Registration: model versions and experiment records"]
  B --> C["Promotion: approved alias change"]
  C --> D["Scheduled scoring"]
  D --> E["Monitoring: performance, drift, cost"]
  E --> F["Accumulate reviewed labels"]
  F --> G["Retrain and evaluate candidate model"]
  G --> H{"Does it meet the promotion gate?"}
  H -->|"Yes"| C
  H -->|"No"| I["Keep the current version and investigate"]
  I --> E
  C --> J["Rollback when necessary"]
  J --> E
```

In this hands-on, [06 MLOps](../../../notebooks/en/06_mlops.ipynb) covers Feature Store, Experiment Tracking, Model Registry versions, aliases, and metrics, a Task graph, Model Monitor, Alert, and ML Lineage. Availability, applicable editions, and supported regions for these features can change, so **check the official documentation as of November 2026**.

## 1. Development: Data, Features, and Evaluation

- [ ] Document the detection target, intended use, decision authority, and impact on users.
- [ ] Confirm what training labels represent and their delay, missingness, and bias.
- [ ] Separate training, validation, and evaluation by time, confirming future information is excluded.
- [ ] Confirm that features are available at prediction time and that aggregation windows contain no future information.
- [ ] Record random seed, code version, dependent-library versions, and input-data version.
- [ ] Check a confusion matrix, Precision, Recall, F1 or F-beta, and PR-AUC rather than relying on Accuracy alone.
- [ ] Check FP, FN, alert volume, and expected cost by threshold.
- [ ] Check for performance degradation or unfair disparity in important segments.

Even when using Feature Store, do not omit validating feature definitions and point-in-time alignment. Reproducible features are important during retraining and incident investigation.

## 2. Registration: Experiments and Model Versions

- [ ] Record the data period, features, training conditions, evaluation conditions, and main metrics for each experiment.
- [ ] Assign candidates a unique version and associate artifacts with evaluation results.
- [ ] Record evaluation metrics and usage constraints in Model Registry metadata.
- [ ] Version-control the code and configuration used for training and inference.
- [ ] Confirm that input data, features, and score results can be traced from each model version.
- [ ] When using ML Lineage, confirm its usage conditions and what it can trace in official documentation.

Experiment Tracking and Model Registry are places to keep records. Safety comes not merely from recording, but from identical comparison conditions and later reproducibility.

## 3. Promotion: Gate, Approval, and Audit

`CHALLENGER` can be an alias for a candidate under evaluation, while `PRODUCTION` can represent the version currently in operation. Moving an alias is a substantive operational change.

- [ ] Compare Champion and Challenger using the same evaluation period, labels, and threshold-selection rule.
- [ ] Confirm that PR-AUC does not decline from the current version.
- [ ] Confirm that Recall improves while meeting required Precision.
- [ ] Confirm that expected cost, including FN and FP unit costs, improves.
- [ ] Confirm no material Recall drop in segments with sufficient positive examples.
- [ ] Confirm that label delay or missingness does not make the evaluation overly optimistic.
- [ ] Retain approver, approval time, comparison results, adoption decision rationale, and before-and-after versions in an audit log.
- [ ] Restrict promotion permissions to the minimum necessary set of people.

Set promotion criteria before viewing the evaluation result. Relaxing criteria after seeing the result compromises fair comparison and auditability.

## 4. Scheduled Scoring: Safety and Cost

- [ ] Confirm the Task graph execution order, failure behavior, and how to rerun it.
- [ ] Store target timestamp, model version, score, threshold, and decision time with scoring results.
- [ ] Decide what happens if the review-queue volume exceeds processing capacity.
- [ ] Provide monitoring for scoring failures, missing inputs, and abnormal volume.
- [ ] Confirm the procedure to `SUSPEND` Tasks during periods when scheduled execution is unnecessary.
- [ ] For Compute Pool processing, check idle state and how to stop it.
- [ ] Before LLM processing, estimate record count and input volume.

Leaving Tasks or a Compute Pool running can cause unintended execution or ongoing cost. Include post-run stop confirmation in operational procedures and teardown.

## 5. Monitoring: Drift, Performance, and Business Cost

Population Stability Index (PSI) is an indicator of distribution change compared with a baseline period. This hands-on uses baseline-distribution quantiles as bins and treats 0.1 or greater as a caution threshold and 0.25 or greater as a material change guideline. These are general guidelines; validate them for each business context.

- [ ] Compare input-feature and score-distribution changes with a baseline period.
- [ ] Record the baseline period, bins, and missing-value handling used in PSI.
- [ ] Recalculate Recall, Precision, PR-AUC, and expected cost for periods where confirmed labels are available.
- [ ] Monitor alert volume, review queue time, number of pending cases, and response time.
- [ ] Check performance by segment and the impact of false positives.
- [ ] Define Alert conditions, notification destinations, initial responders, and stop conditions.
- [ ] When using Model Monitor, check input-data requirements and limitations in official documentation.

Recall can decline while PSI stays stable. A new pattern can emerge without materially changing the distribution of existing features, so score-distribution drift alone may not detect performance loss. Do not trust drift metrics alone; monitor performance and business cost after labels are confirmed.

## 6. Retraining: Evidence and Quality

- [ ] Define retraining triggers in advance, for example worsening PSI, a certain number of finalized review labels, or performance degradation.
- [ ] Check the quality, duplicates, pending status, and disagreement of new review labels.
- [ ] Compare the candidate model with the old model under the same evaluation conditions.
- [ ] Check improvements and degradations by new pattern, period, and important segment.
- [ ] Record retraining input data, code version, configuration, and results.
- [ ] Do not promote candidates that fail the gate; retain the current version.

Retraining is not an operation that automatically replaces a model. Even when automated, keep the promotion gate and human approval separate.

## 7. Explainability and Audit

- [ ] For each candidate, confirm that you can inspect score, model version, primary evidence, and review outcome.
- [ ] Review feature importance as an entry point to understanding model behavior.
- [ ] Where needed, consider explanation methods such as SHAP and communicate their limitations to users.
- [ ] State that explanations do not prove causation or the legitimacy of a decision.
- [ ] Record model changes, threshold changes, and review-rule changes in an audit log.
- [ ] Align retention periods, access permissions, and handling of personal information with organizational policy.

Feature importance and SHAP help explain which information a model used. They do not automatically guarantee the legitimacy of an individual decision.

## 8. Rollback: Practice in Advance

- [ ] Confirm the model version currently targeted by the `PRODUCTION` alias.
- [ ] Record the immediately preceding stable version and its evaluation results and configuration.
- [ ] Confirm permission and approval paths for performing a rollback.
- [ ] Confirm the procedure to stop scoring or automated processing when impact is significant.
- [ ] Move `PRODUCTION` back to the stable version and confirm inference uses the restored version.
- [ ] Retain rollback rationale, time, owner, target version, and scope of impact in an audit log.
- [ ] Afterwards, check input data, labels, thresholds, implementation changes, and cost.

Rollback should not be considered only after an incident. Practice under non-production conditions during normal operations, and decide what to restore and how to verify it.

## LLMOps: Evaluating and Improving AI Functions

Module 07 operates on AI-function bodies and dataset versions rather than only model versions. Do not replace a function from Evaluate / Optimize output alone; check the following.

- [ ] Record development and holdout datasets as separate versions; do not pass holdout to Optimize.
- [ ] Add reviewed new arrivals to a new development version. Add separately reserved new arrivals to a new holdout version, and never pass any holdout version to Optimize.
- [ ] Compare a built-in baseline such as `AI_CLASSIFY` under the same holdout and business metric.
- [ ] Gate on a business metric that weights misses and false positives, not category agreement alone.
- [ ] Besides the overall gain, check in the gate that the new-arrival slice that triggered the degradation did not get worse (in 07, it must not drop more than 0.05 below production).
- [ ] Check evaluation repeats and candidate variance; do not promote from one score.
- [ ] Review both billing meters, serverless Experiments and Cortex AI functions, plus call counts and history lag.
- [ ] Record before/after function bodies, run, metrics, and rationale; confirm rollback from the prior `function_impl`.

## Final Checks

- [ ] `SUSPEND` the Task graph.
- [ ] `SUSPEND` the Alert.
- [ ] Confirm Model Monitor state and `SUSPEND` it when no longer needed.
- [ ] Confirm the Compute Pool state and stop it when no longer needed.
- [ ] Preserve execution history, audit logs, and evaluation results.
- [ ] Remove unneeded test resources using an approved teardown procedure.

## Read Next

For designing queues that people review, see [Human-in-the-Loop Design](./hitl_design.md). For constraints when using detection results for decisions that can disadvantage people, see [Responsible Use](./responsible_use.md).
