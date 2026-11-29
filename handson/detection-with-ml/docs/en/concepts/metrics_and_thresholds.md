# Metrics and Threshold Selection

[日本語](../../ja/concepts/metrics_and_thresholds.md)

## What You Will Learn

- Why Accuracy alone cannot be used for imbalanced data, and how to interpret a confusion matrix.
- The uses of Precision, Recall, F1, F-beta, PR-AUC, and ROC-AUC.
- How to set thresholds using business cost, available review capacity, and label quality.

## Related Modules

| Module | Related content |
|---|---|
| [01 Unsupervised anomaly detection](../../../notebooks/en/01_anomaly_detection.ipynb) | Comparing anomaly detection methods using partial labels |
| [02 Supervised fraud detection](../../../notebooks/en/02_fraud_detection.ipynb) | Time-based splitting, PR curve, confusion matrix |
| [03 Metrics and thresholds](../../../notebooks/en/03_metrics_and_threshold.ipynb) | Cost by threshold, Precision@K, visualization |
| [04a AutoEncoder](../../../notebooks/en/04a_autoencoder.ipynb) | Reconstruction-error threshold and alert volume |
| [05 Human-in-the-Loop](../../../notebooks/en/05_human_in_the_loop.ipynb) | Designing bands that match review capacity |

## Begin Evaluation with Business Failures

A detection model cannot be operated by returning scores alone. The score at which candidates enter review changes the number of missed cases and false positives.

First, define with business stakeholders which failures are problematic. A false negative (FN) means failing to detect a real issue. A false positive (FP) means identifying a candidate when no issue exists.

## Separate Results with a Confusion Matrix

A confusion matrix separates predictions and true outcomes into four categories.

| Actual / decision | Detected | Not detected |
|---|---|---|
| Issue present | True positive (TP) | False negative (FN) |
| No issue | False positive (FP) | True negative (TN) |

| Value | Business meaning | Question to ask |
|---|---|---|
| TP | Found a candidate that should be prioritized | Which patterns did it capture? |
| FP | Created an unnecessary investigation or impact on a user | Who incurred what burden? |
| FN | Missed an issue | What are the loss, harm, or policy impact? |
| TN | Did not unnecessarily block normal activity | A large count alone is not reassurance |

## Why You Should Not Trust Accuracy

Accuracy is the proportion of correct decisions over all records. When fraud or violations are rare, predicting “no issue” for every record can still look strong.

For illustration, suppose 10 of 1,000 records contain an issue and all records are predicted normal. Accuracy is 99%, but TP is 0 and Recall is 0. The necessary detection has not found a single case.

Therefore, do not use Accuracy as the sole acceptance criterion for imbalanced data. Always show the confusion matrix, Precision, Recall, PR-AUC, and alert volume together.

## Interpreting Core Metrics

| Metric | Meaning | Decision it supports |
|---|---|---|
| Precision | Proportion of detected candidates that are actually problematic | Limiting review load and the impact of false positives |
| Recall | Proportion of actual issues that were detected | Limiting missed cases |
| F1 | Balances Precision and Recall | Comparisons that weight both similarly |
| F-beta | Adjusts the weighting between Precision and Recall | Use a larger beta when missed cases matter more |
| Precision@K | Precision among the top K records by score | A fixed number of records can be reviewed |

F1 and F-beta help comparisons, but they do not replace business cost or available review capacity. For example, where the loss from a missed case is very high, the threshold with the best F1 may not be appropriate.

## PR-AUC and ROC-AUC

A precision-recall (PR) curve shows combinations of Precision and Recall as the threshold changes. PR-AUC evaluates score ranking using that curve.

A receiver operating characteristic (ROC) curve compares Recall with the false-positive rate. ROC-AUC indicates the degree to which records with an issue are ranked above those without one.

| Metric | Use with imbalanced data | Consideration |
|---|---|---|
| PR-AUC | Use as the primary comparison metric | Directly shows issue-detection quality and candidate purity |
| ROC-AUC | Use as a supporting check | Can look good despite many FPs when normal records are extremely numerous |
| Accuracy | Keep as a reference value | Can look high simply because there are many TNs |

Even with high ROC-AUC, a model is unsuitable for review operations if Precision is low for the number of top records that can actually be reviewed. Do not rely on Accuracy and ROC-AUC alone; review PR-AUC and the confusion matrix at the operational threshold.

## Set Thresholds from Business Cost

A threshold is the boundary above which model scores become detection candidates. A threshold of 0.5 is merely a common starting value, not a default correct answer.

First, assume unit costs for FN and FP. Unit costs include not only monetary loss, but also investigation time, user impact, regulatory-violation risk, and staff fatigue.

| Error | Examples included in unit cost |
|---|---|
| FN | Loss amount, unrecoverable amount, impact of a policy violation, cost of follow-up response |
| FP | Review time, opportunity loss from a hold, inquiry handling, impact on user experience |

For illustration, if an FN costs 50,000 yen and an FP costs 1,000 yen, compare `FN count x 50,000 yen + FP count x 1,000 yen` across thresholds. This is sensitivity analysis using assumptions; agree on and update real unit costs with business stakeholders.

[03 Metrics and thresholds](../../../notebooks/en/03_metrics_and_threshold.ipynb) compares TP, FP, FN, TN, Precision, Recall, F1, alert volume, and expected cost at each threshold in the same table.

## Other Ways to Set a Threshold

A threshold does not need to optimize only one objective. Combine the following constraints and state the selection criteria explicitly.

| Approach | Example | Best suited to |
|---|---|---|
| Minimum Recall | Highest Precision among thresholds whose Recall meets a target | Strong need to avoid missed cases |
| Maximum alert volume | No more than the number of records that can be reviewed each day | Fixed staffing or processing time |
| Precision@K | Compare Precision among the top K records | Queues that review only the top records |
| Minimum expected cost | Compare from FN and FP unit costs | Business processes where costs can be monetized |
| Operations by band | Process HIGH, MID, and LOW separately | Combining automation with human review |

When constraints conflict, first set the tolerable level of missed cases. For example: “Meet the minimum Recall, fit within the daily alert limit, then minimize expected cost.”

## Precision@K and Available Review Capacity

If people can review 100 records per day, Precision among the top 100 records matters. Precision@K is the proportion of problematic records among the top K records ranked by score.

Set K based not on what is convenient for the model, but on operational capacity including review time, double checks, holidays, and capacity reserved for urgent cases. A model that produces more candidates than capacity cannot be operated even if its overall metrics are good.

## Evaluating Unsupervised Detection

Unsupervised learning normally does not have complete ground-truth labels. That does not justify skipping evaluation.

- Collect even partial verified labels and check candidate Precision and detection rate.
- Review the top K candidates regularly and accumulate reviewed candidates as evaluation data.
- Set a daily or weekly alert limit and confirm that operations are feasible.
- Separate candidates by anomaly type, seasonality, and business event, then check that normal change is not being falsely flagged.

[01 Unsupervised anomaly detection](../../../notebooks/en/01_anomaly_detection.ipynb) includes synthetic labels solely for evaluation. In practice, equivalent labels may not always be available, so an operation that continually uses review outcomes is necessary.

## Time-Based Splitting and Information Leakage

For transactions and logs, train on past periods and evaluate on newer periods. Random splitting mixes future patterns into training data and causes information leakage that makes performance look better than it will in reality.

Leakage is not only a splitting problem. Feature creation must also avoid information learned after the decision time. For example, later-confirmed outcomes, future transaction counts, and information obtained after an investigation is complete cannot be inputs because they are unavailable in production.

[02 Supervised fraud detection](../../../notebooks/en/02_fraud_detection.ipynb) separates periods by time. Its feature aggregation windows exclude the current transaction and use only information available then.

## Observed Labels and True Labels

An observed label is confirmed information available in practice. For example, it may be a chargeback that arrives later and can be delayed or missing.

A true label is the ideal ground truth that cannot always be observed directly. Because this hands-on uses synthetic data, it can provide true labels solely for evaluation, but that may not be possible in practice.

When models are trained and monitored with observed labels, newer fraud methods can remain unconfirmed and drop out of evaluation. Record label arrival timing, missingness, and differences from review outcomes, then re-evaluate performance for periods with complete confirmed labels.

## Evaluation Sequence

1. Confirm that inputs use only information available at prediction time.
2. Split training, validation, and evaluation periods by time.
3. Check the confusion matrix and PR-AUC.
4. Compare FP, FN, alert volume, and expected cost by threshold.
5. Confirm that the Recall floor and review capacity are met.
6. Account for label delay and re-check performance after outcomes are confirmed.
7. Record the adopted threshold, rationale, assumed unit costs, and model version.

## Read Next

To put thresholds into operations, see [Human-in-the-Loop Design](./hitl_design.md). For periodic monitoring and change management of thresholds and model versions, see the [Production Operations Checklist](./mlops_checklist.md).
