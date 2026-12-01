# Human-in-the-Loop Design

[日本語](../../ja/concepts/hitl_design.md)

## What You Will Learn

- How to safely route detection scores into queues that people can review.
- The roles of three bands, HIGH, MID, and LOW, and of double checks.
- How to accumulate review outcomes as quality labels and return them to retraining.

## Related Modules

| Module | Related content |
|---|---|
| [02 Supervised fraud detection](../../../notebooks/en/02_fraud_detection.ipynb) | Fraud risk scores that become review-queue inputs |
| [03 Metrics and thresholds](../../../notebooks/en/03_metrics_and_threshold.ipynb) | Comparing alert volume and thresholds |
| [04b LLM compliance detection](../../../notebooks/en/04b_llm_compliance.ipynb) | Using LLM explanations as supporting information |
| [05 Human-in-the-Loop](../../../notebooks/en/05_human_in_the_loop.ipynb) | Three bands, review, prioritization (triage), retraining |
| [06 MLOps](../../../notebooks/en/06_mlops.ipynb) | Retraining and promotion using reviewed labels |

## What Is Human-in-the-Loop?

Human-in-the-Loop (HITL) is an operating model in which people review the candidates produced by a model and use the outcomes to drive the next improvement. The model supports prioritization, while people retain final responsibility for business decisions.

This is especially important for fraud, violation, and anomaly detection, where false positives can harm users or create unnecessary investigations. Do not use a detection result alone to finalize a transaction block, disciplinary action, report, or other adverse decision. Design an appropriate human review path based on impact.

## Three Bands: HIGH, MID, and LOW

Rather than making a single threshold decision to “detect” or “not detect,” divide scores into three bands.

| Band | Purpose | Basic handling | Design check |
|---|---|---|---|
| HIGH | Priority review | Send for high-priority review | Are Precision and urgency sufficient? |
| MID | Double check | Request an independent review after the first reviewer decides | Can uncertain candidates be handled without being missed? |
| LOW | Audit sample | Normally take no action, but sample a portion for review | Can you detect overconfidence or bias in the model? |

HIGH does not mean “an issue is confirmed”; it means “review priority is high.” MID handles candidates near the boundary or with high impact. LOW audit samples remain necessary to understand missed cases and model bias.

## Set Thresholds from Review Capacity

When designing a review queue, confirm human operating capacity before looking at model scores.

- Measure review time per case.
- Include capacity required for reviewer count, working days, double checks, and manager decisions.
- Confirm that HIGH plus MID can be handled during peak periods, not only under normal conditions.
- Set targets for age of unprocessed cases and response time for urgent candidates.

As an illustration, if first review takes 10 minutes and second review takes 5 minutes, use available daily time to work backward to maximum HIGH and MID counts. Set model thresholds to meet those limits together with Recall, Precision, and the impact of false positives.

[05 Human-in-the-Loop](../../../notebooks/en/05_human_in_the_loop.ipynb) determines the HIGH boundary from a Precision condition on top-ranked candidates and the lower MID boundary from the volume eligible for review. Replace these with measured review capacity in practice.

## Double Checks and Manager Decisions

For candidates with high importance or likely disagreement, request review by an independent second reviewer. Showing the same screen or the earlier decision in advance can anchor the second reviewer to the first decision.

| State | Recommended handling |
|---|---|
| First decision is clear | Finalize while retaining evidence |
| First decision is uncertain | Send as MID for secondary review |
| Both reviewers agree | Finalize according to predefined rules |
| Reviewers disagree | Have a manager or subject-matter expert decide |
| Information is insufficient | Set to HOLD and request required information |

Document whether double checks apply, their conditions, the final decision maker, and hold deadlines. Check review consistency regularly; do not ignore variation in decisions for the same type of case.

The review application in this hands-on (`review_app/`) implements this as follows.

- **Identifying the reviewer:** The person using the screen is recorded by the Streamlit `st.user` user name (or the email address if there is no user name). In an app that runs with owner's rights, `CURRENT_USER()` returns the same value (the app owner) for everybody, so it is not used. Only when no name can be read from `st.user` (for example in a local run) does the app fall back to `CURRENT_USER()` and show a warning that everybody gets the same name. In that case a second review is refused as coming from the same reviewer.
- **Manager allow-list:** The third, final (manager) decision can be recorded only by users registered in the table `REVIEW.MANAGERS` (column `USER_NAME`). When the table is empty, the allow-list counts as not configured: any third reviewer can record the decision, and the screen shows a warning (a setting for trying it alone while learning; always register managers in practice). Register the same string that the screen shows as the reviewer name. Example: `INSERT INTO DETECTION_ML_STUDY.REVIEW.MANAGERS VALUES ('<user_name>');`

## Information to Display in the Review Application

Show reviewers the minimum evidence required for a decision. Do not display unnecessary personal information or information that steers the outcome.

- Target-record identifier and occurrence time
- Score, band, model version, and creation time
- Evidence from important features or matching rules
- For LLM usage, its explanation and source material to inspect
- First and secondary decisions, comments, and finalization status

An LLM explanation is supporting information that can reduce oversights. Do not regard its wording as valid evidence itself; return to the original data and business rules to verify it.

## Prioritization (Triage) and Active Learning

There are two ideas with different goals for deciding which candidates people check first.

- **Prioritization (triage):** Review in the order that is least likely to miss fraud within a limited review capacity. The `PRIORITY` of module 05 is this. It is "a value that grows as the score gets closer to the HIGH boundary (`τ_h`) x 0.8 + the percentile of the transaction amount x 0.2". In MID this is effectively the order of higher score first, with a small bonus for the amount. It is not the degree to which the model is unsure (uncertainty).
- **Active Learning:** Have people label first the candidates that help the next training the most. This hands-on does not demonstrate it. What module 05 compares is only how much fraud can be found within the review capacity; it does not measure whether the chosen labels improve the model.

Examples of candidates to prioritize when you introduce Active Learning in practice follow. It does not mean viewing only high-score cases.

| Candidate to prioritize | Goal |
|---|---|
| Unreviewed HIGH candidate | Process high-impact candidates quickly |
| Candidate near the MID boundary | Add training data in areas where the model is uncertain |
| Candidate that resembles a new pattern | Capture change the existing model has not learned |
| LOW audit sample | Discover missed cases and bias |
| Candidate where reviewers disagreed | Improve decision criteria and label definitions |

Set priority using not only score, but also occurrence time, expected loss, time unprocessed, concentration of similar candidates, and model uncertainty.

## Accumulate Review Outcomes as Labels

Review outcomes are valuable data that can support retraining. However, simply storing “fraud” or “normal” is insufficient.

| Field to retain | Why it is needed later |
|---|---|
| Target identifier and target time | To join to the original features |
| Decision and finalization status | To distinguish labels eligible for training |
| Reviewer and review round | To check quality and disagreement |
| Comment and decision rationale | To improve rules and features |
| Model version, score, and band | To trace which model produced the candidate |
| Decision timestamp | To account for label delay |

Do not use pending decisions before finalization, or a single reviewer’s provisional decision, directly as ground-truth labels for learning. Define label meaning, quality criteria, exclusion conditions, and permitted use during retraining.

## Feedback Flow

```mermaid
flowchart LR
  A["Model score"] --> B["Route into HIGH, MID, and LOW"]
  B --> C["Prioritize HIGH review"]
  B --> D["Double-check MID"]
  B --> E["Sample LOW for audit"]
  C --> F["Store finalized decisions and evidence"]
  D --> F
  E --> F
  F --> G["Check label quality"]
  G --> H["Retrain and evaluate"]
  H --> I["Confirm whether promotion criteria are met"]
  I --> A
```

[06 MLOps](../../../notebooks/en/06_mlops.ipynb) compares a candidate model that uses labels finalized through review with the existing model under the same evaluation conditions. More review outcomes do not justify replacing the production model without evaluation.

## Common Failures

| Failure | What goes wrong | Improvement |
|---|---|---|
| Assume people can review every record | The queue backs up and urgent candidates are delayed | Set thresholds and priorities from review capacity |
| Discard review outcomes | Human decisions cannot improve the next model | Retain labels with quality information |
| Fixate on one reviewer | Individual habits and bias are difficult to detect | Add double checks and analyze disagreements |
| Automatically finalize HIGH | Harm from false positives increases | Retain human final confirmation appropriate to impact |
| Treat an LLM explanation as evidence | Plausible but incorrect reasoning can mislead reviewers | Verify original data and policy |
| Retrain too quickly | Provisional or biased labels degrade performance | Check label quality and evaluation periods |

## Checks Before Operations Begin

- Have you defined the purposes and processing deadlines for HIGH, MID, and LOW?
- Have you measured the number of reviews possible in normal and peak periods?
- Have you set the conditions for double checks and manager decisions?
- Do you retain LOW audit samples?
- Can you trace review outcomes and model versions and assess label quality?
- Do people affected by false positives have paths for explanation, appeal, and remedy?

## Read Next

For how to connect review outcomes to continuous model improvement, see the [Production Operations Checklist](./mlops_checklist.md). For responsibilities in use, including false positives and fairness, see [Responsible Use](./responsible_use.md).
