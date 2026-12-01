# Choosing a Detection Method

[日本語](../../ja/concepts/method_selection.md)

## What You Will Learn

- How to choose a detection method based on labels, data format, and business objectives.
- The situations and limitations best suited to unsupervised learning, supervised learning, deep learning, and LLMs.
- How to connect detection results to human review and continuous improvement.

## Related Modules

| Module | Related content |
|---|---|
| [01 Unsupervised anomaly detection](../../../notebooks/en/01_anomaly_detection.ipynb) | Time series, Z-scores, Isolation Forest, LOF, `SNOWFLAKE.ML.ANOMALY_DETECTION` |
| [02 Supervised fraud detection](../../../notebooks/en/02_fraud_detection.ipynb) | Logistic regression, XGBoost, time-based splitting |
| [04a AutoEncoder](../../../notebooks/en/04a_autoencoder.ipynb) | Image reconstruction error and error maps |
| [04b LLM compliance detection](../../../notebooks/en/04b_llm_compliance.ipynb) | Text assessment with Cortex AI functions |
| [05 Human-in-the-Loop](../../../notebooks/en/05_human_in_the_loop.ipynb) | Labeling review outcomes |

## Decide These Things First

Do not start by choosing a method name. Answer these questions first:

- Is the target an unusual behavior, or known fraud or a known violation?
- Do you have confirmed historical labels, and are their quantity and quality sufficient for learning?
- Is the input time-series data, tabular structured data, or text?
- Which and how many false negatives and false positives can you tolerate?
- How many detected candidates can people review after detection?

Here, a label is a confirmed outcome attached to a past case, such as “fraud” or “normal,” or “violation” or “no issue.” Observed labels can arrive late or be missing, so merely having labels does not guarantee their quality.

## Decision Flow

```mermaid
flowchart TD
  A["Define the business detection target"] --> B{"Are sufficient confirmed labels available?"}
  B -->|"No, or too few"| C{"What is the primary data type?"}
  B -->|"Yes"| D{"Can features use only information available at the prediction time?"}
  C -->|"Time series"| E["Compare Z-scores and time-series anomaly detection"]
  C -->|"Multivariate tabular"| F["Start with Isolation Forest or LOF"]
  C -->|"Text"| G["Validate Cortex AI functions on a small scale against rules"]
  D -->|"Yes"| H["Compare XGBoost against logistic regression as a baseline"]
  D -->|"No"| I["Remove leakage and redesign with time-based splitting"]
  E --> J["Accumulate review outcomes as labels"]
  F --> J
  G --> J
  H --> K["Also use unsupervised detection to cover unknown patterns"]
  J --> H
  K --> L["Choose thresholds based on business cost and review capacity"]
```

This flow helps with the initial choice. Check performance, explainability, execution cost, and available permissions, then revisit the choice using an evaluation close to the real data.

## Treat Anomalies and Fraud Separately

An anomaly is an observation or behavior that differs from normal. Fraud and violations are events judged problematic from a business or policy perspective.

Even an anomaly may have a legitimate cause, such as increased month-end processing, spending while traveling abroad, or the launch of a new product. Therefore, **anomaly != fraud**. Treat unsupervised results as investigation candidates; do not use them directly for adverse decisions.

## Comparing Approaches

| Approach | Best suited to | Representative methods | Strengths | Primary considerations |
|---|---|---|---|---|
| Unsupervised learning | No labels; searching for unknown change | Z-score, Isolation Forest, LOF | Can start without initial labels | The business meaning of an anomaly must be verified separately |
| Supervised learning | Confirmed labels exist; detecting known patterns | Logistic regression, XGBoost | Easier to optimize for the objective | Vulnerable to delayed or missing labels and changing patterns |
| Deep learning | Nonlinear, high-dimensional structure | AutoEncoder | Can handle complex combinations of features | Adds training and operational complexity, and is harder to explain |
| Large language models (LLMs) | Text context, paraphrases, and comparison against policy | Cortex AI functions | Can handle expressions that are difficult to encode as rules | Validate output variability, hallucinations, and cost |

## When Labels Are Unavailable

When labels are unavailable, begin with unsupervised learning. Establishing a baseline with a statistical method that is easy to explain to the business makes later methods easier to compare.

### Time Series: Z-Scores and Time-Series Models

For time-series data such as daily usage, a Z-score can serve as a baseline. It divides the difference from the mean by the standard deviation to show how far a value is from the normal range.

However, simple Z-scores can falsely flag normal periodic variation in data with day-of-week, month-end, seasonal, or growth trends. [01 Unsupervised anomaly detection](../../../notebooks/en/01_anomaly_detection.ipynb) compares Z-scores with `SNOWFLAKE.ML.ANOMALY_DETECTION` to examine time-series detection using prediction intervals.

A persistent level shift differs from a one-time spike. Define the business requirement in advance: is the target only a sudden increase, or does it include a change in the usual level?

### Tabular Data: Isolation Forest and LOF

Isolation Forest treats points that are isolated quickly when the data is randomly partitioned as outlier candidates. It is an option when you want to consider multiple numerical features together.

Local Outlier Factor (LOF) searches for points that are isolated relative to the density of their neighbors. It can identify points that look ordinary globally but unusual among similar groups of transactions.

Neither method automatically establishes why something is anomalous. Record the input features, anomaly score, and target count, and verify appropriateness through human review.

## When Labels Are Available

If sufficient confirmed labels are available and you can create features using only information available at training time, consider supervised learning.

### Use Logistic Regression as a Baseline

Logistic regression is a model that makes the relationship between features and detection probability relatively easy to explain. Using it as a baseline before a complex model lets you verify that additional complexity creates real value.

### Compare XGBoost

XGBoost combines decision trees to learn nonlinear relationships and feature interactions. It is well suited to relationships such as combinations of transaction amount, time of day, a new device, and recent transaction count. However, be careful about overfitting and leakage.

[02 Supervised fraud detection](../../../notebooks/en/02_fraud_detection.ipynb) separates training and evaluation periods by time and compares logistic regression and XGBoost using common metrics.

## Combine Supervised and Unsupervised Learning

Supervised models are well suited to identifying patterns confirmed in the past with high accuracy. However, new fraud patterns and business changes are not included in the training data.

For that reason, combine supervised and unsupervised methods to prepare for unknown patterns. For example, send high supervised-model scores to a priority review queue, while use unsupervised anomaly scores for a queue that explores unknown patterns.

Even when combining them, compare the additional candidates and false positives that each score finds before simply adding the two scores together.

## When to Choose an AutoEncoder

An AutoEncoder is a neural network that compresses and then reconstructs its input. It learns to reconstruct normal data well, and treats records with high reconstruction error as anomaly candidates.

For images, train the model to reconstruct normal appearance and use high reconstruction-error regions as candidates. A small scratch can be diluted in mean squared error (MSE) over the interior, so also inspect top-k pixel error and an error map. A normal lighting change can still have high error, so **anomaly != defect**. An AutoEncoder is also an option for multivariate tabular data when it can reconstruct normal nonlinear combinations.

[04a AutoEncoder](../../../notebooks/en/04a_autoencoder.ipynb) processes product images through ML Jobs and a lightweight path, placing input, reconstruction, and error map side by side. If defective images enter training, the model can learn to reconstruct them and lose detection effectiveness. The outer two pixels are masked to avoid an edge artifact, so defects in that region are out of scope.

## When to Choose an LLM

Consider an LLM when working with textual context, such as inquiry text or application justifications. It may be able to assess paraphrases that fixed keywords miss and expressions that depend on surrounding context.

[04b LLM compliance detection](../../../notebooks/en/04b_llm_compliance.ipynb) first uses keyword rules as a baseline, then compares outputs from `AI_FILTER`, `AI_CLASSIFY`, and `AI_COMPLETE`. An LLM’s explanation is supporting information for review, not the sole evidence.

English inquiry data is available in `RAW.INQUIRIES_EN`, with the same category and violation label as `RAW.INQUIRIES` for every `INQUIRY_ID`. English Notebooks are also available; 04b selects data and prompts according to `LANG`. English results are written to `RESULTS.INQUIRY_JUDGEMENTS_EN`.

Do not immediately send every record to an LLM. First estimate the target count and input volume with `AI_COUNT_TOKENS` or similar tooling, and check variability and cost on a small evaluation dataset.

## Checks After Selection

- Is the evaluation period later than the training data, without information leakage from training time?
- Are you reviewing Precision, Recall, PR-AUC, and alert volume, rather than Accuracy alone?
- Is the threshold based on the business cost of false negatives and false positives rather than fixed at 0.5?
- Does the candidate count fit human review capacity?
- Can you later trace detection evidence, model version, input timestamp, and review outcome?
- Do you have a path to re-evaluate and retrain for new patterns and business changes?

## Read Next

After choosing a method, read [Metrics and Threshold Selection](./metrics_and_thresholds.md) to learn how to evaluate candidates and decide when to alert. For operations with human confirmation, see [Human-in-the-Loop Design](./hitl_design.md).
