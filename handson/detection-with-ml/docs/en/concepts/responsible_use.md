# Responsible Use

[日本語](../../ja/concepts/responsible_use.md)

## What You Will Learn

- Why a detection result must not be the sole basis for a decision that disadvantages a person.
- Considerations for incorporating false positives, fairness, personal information, and LLM limitations into operational design.
- The hands-on’s synthetic data and checks required before applying this work in practice.

## Related Modules

| Module | Related content |
|---|---|
| [01 Unsupervised anomaly detection](../../../notebooks/en/01_anomaly_detection.ipynb) | Do not equate an anomaly with fraud |
| [02 Supervised fraud detection](../../../notebooks/en/02_fraud_detection.ipynb) | Missing and delayed observed labels, feature importance |
| [03 Metrics and thresholds](../../../notebooks/en/03_metrics_and_threshold.ipynb) | Cost of FP and FN, threshold impact |
| [04b LLM compliance detection](../../../notebooks/en/04b_llm_compliance.ipynb) | LLM variability, explanations, and cost |
| [05 Human-in-the-Loop](../../../notebooks/en/05_human_in_the_loop.ipynb) | Human final confirmation and review quality |
| [06 MLOps](../../../notebooks/en/06_mlops.ipynb) | Monitoring, auditing, promotion, and rollback |

## Core Principles

Detection results are **candidates**. Do not use a model score, anomaly flag, or LLM decision as the sole basis for a decision that disadvantages a person.

Before making decisions such as transaction blocks, use restrictions, employment actions, reports, dispositions, and similar actions, people should verify evidence in proportion to the impact and decide according to organizational policy. Also consider paths for affected people to request an explanation, appeal, and correct an error.

## Anomalies Are Not Fraud

An anomaly identified by unsupervised learning is a candidate that differs from normal. An anomalous event can still have a legitimate business reason.

For example, seasonal factors, overseas travel, a new business procedure, or a legitimate high-value purchase can lie outside the typical distribution. Do not use an anomaly flag to confirm fraud or a policy violation; check context and additional evidence.

[01 Unsupervised anomaly detection](../../../notebooks/en/01_anomaly_detection.ipynb) covers this distinction and the need for human interpretation.

## Reflect False-Positive Impact in Thresholds

A false positive (FP) is not merely a metric error. It can create delays for users, unnecessary investigations, loss of trust, and additional workload.

A false negative (FN) can also have consequences, including loss, continuing harm, and missed policy violations. The relative importance of these outcomes should not be decided by model owners alone; agree on it with stakeholders in business, legal, risk management, and user protection.

| Consideration | Example |
|---|---|
| FP impact | Harm caused by a hold, additional verification, or access restriction |
| FN impact | Loss, expanded harm, safety or regulatory risk |
| Reversibility | Whether an incorrect decision can be quickly reversed later |
| Decision urgency | Whether human review can wait or urgent protective action is required |
| Remedy path | Whether there is a channel for explanation, correction, or appeal |

[03 Metrics and thresholds](../../../notebooks/en/03_metrics_and_threshold.ipynb) compares thresholds by assuming FN and FP unit costs. These unit costs are illustrative assumptions; revisit them in practice so impact is not underestimated.

## Check Fairness

Models and operating rules can create different false-positive or missed-case rates across attributes. Whether to use attributes such as age group, country of residence, region, or access channel in analysis is itself subject to law, contracts, and organizational policy. Confirm necessity and permitted scope.

Where possible, and with sufficient volume and appropriate permissions, compare:

- Precision, Recall, FP, and FN by attribute or legitimate business segment.
- The proportion entering each HIGH, MID, and LOW band and review wait time.
- Human review outcomes, hold rate, and the proportion of overturned decisions.
- Whether similarly situated subjects receive unfavorable treatment solely because of attribute differences.
- Whether differences worsen with new data or a new model version.

When you find a difference, do not make uniform metrics the goal by itself. Investigate whether missing labels, bias in prior operations, features, thresholds, or review procedures caused it, and decide a response with legal and risk stakeholders.

## Personal and Confidential Information

Before providing production data to a model or LLM, check the organization’s policies and data-handling conditions for classification, purpose of use, access, retention, deletion, and cross-border processing.

- Use only required data and minimize personal information.
- Separate development, validation, and production, and apply least-privilege access.
- Confirm whether confidential information can remain in inputs, outputs, logs, or review comments.
- Define retention periods, deletion procedures, audit logs, and conditions for third-party disclosure.
- If text or prompts sent to an LLM include personal or confidential information, verify organizational approval and terms of use.
- Do not export development data or send it to unapproved external services.

All data used in this hands-on is synthetic. It contains no real people, customers, contact information, or transactions. Successful execution with synthetic data does not mean production-data use is authorized or that production performance is adequate.

## LLM Limitations and Safe Use

LLMs may handle paraphrases absent from keywords and context. However, assume that they can vary for the same input, produce plausible but incorrect explanations, and require careful review of input handling and execution cost.

| Risk | What can happen | Mitigation |
|---|---|---|
| Variability | Decisions change based on execution time or conditions | Check repeatedly with an evaluation set and record settings and model |
| Hallucination | Generates evidence absent from the text or an incorrect explanation | Have people verify the source document and business policy; do not treat explanations as evidence |
| Influence from instructions | Commands or unnecessary context in the input distort the decision | Limit input format, validate outputs, and separate it from permission operations |
| Excessive automation | Uses LLM output directly for adverse actions | Provide human review and an appeal path |
| Cost | Cost grows with target volume and input size | Limit volume and estimate token use before execution |

[04b LLM compliance detection](../../../notebooks/en/04b_llm_compliance.ipynb) uses keyword rules as a baseline and compares them with AI-function decisions and explanations. Use LLM outputs to support review prioritization and evidence validation.

English inquiry data is available in `RAW.INQUIRIES_EN`, with the same category and violation label as `RAW.INQUIRIES` for every `INQUIRY_ID`. English Notebooks are also available; 04b selects data and prompts according to `LANG`, and writes English results to `RESULTS.INQUIRY_JUDGEMENTS_EN`.

## The Role of Human Review

Human-in-the-Loop (HITL) does not replace people with a model. It prioritizes large volumes of candidates so people can assess context, policy, exceptions, and impact.

- Do not automatically finalize even HIGH candidates; add human confirmation appropriate to the impact.
- For MID candidates, consider an independent double check or a manager decision.
- Audit some LOW candidates to identify missed cases and bias.
- Retain review outcomes, evidence, model version, and decision time.
- Before using review outcomes for retraining, check their quality and bias.

See [Human-in-the-Loop Design](./hitl_design.md) for detailed operational design.

## Continuous Monitoring and Change Management

Responsible use does not end with the initial evaluation. As data, business operations, users, and patterns change, false positives, missed cases, fairness, and cost can change as well.

- Record changes to model version, features, thresholds, and review rules.
- Re-evaluate performance overall and in important segments once confirmed labels are available.
- Assume performance can decline even while drift metrics remain stable.
- Ensure that scoring can be stopped, thresholds changed, or a stable version restored when a problem is found.
- Define responsibility boundaries among operations, business, risk, and legal stakeholders.

See the [Production Operations Checklist](./mlops_checklist.md) for detailed actions.

## Checks Before Adoption

- [ ] The design does not finalize adverse decisions using detection results alone.
- [ ] The impact of FP and FN on affected people and the business is included in threshold decisions.
- [ ] The population, metrics, and owner for fairness checks are defined.
- [ ] Purpose, access, retention, and deletion for personal and confidential information have been confirmed.
- [ ] When using an LLM, organizational policy and data-handling conditions have been confirmed.
- [ ] Paths exist for human review, correction, appeal, and rollback.
- [ ] Owners and frequency for periodic re-evaluation and audit have been set.

## Read Next

For practical evaluation and threshold design, see [Metrics and Threshold Selection](./metrics_and_thresholds.md). For monitoring and rollback, see the [Production Operations Checklist](./mlops_checklist.md).
