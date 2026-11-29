# Execution Results Summary

[日本語](../../ja/results/summary.md)

This document separates figures that can vary by execution from stable design conclusions. The random seed is 42, but values can vary slightly based on runtime library versions, LLM output, and the ML Job environment. Reproducing trends is important: for example, FP/FN move in opposite directions as the threshold changes, and Recall can decline even when PSI remains stable.

Unless otherwise noted, the figures are from executed notebooks with matching names under `notebooks/en/`, run locally in `FULL` mode on 2026-11-19. Module 04a and 07 cite their reviewed 2026-11-19 outputs separately.

## 00 Data Preparation

| Item | Result |
|---|---:|
| Daily usage rows | 4,380 |
| Injected anomalies | 184 |
| Customers | 5,000 |
| Payment transactions | 306,826 |
| Inquiries | 300 |
| True fraud cases in `PROD_2_DRIFT` | 920 |
| Observed fraud cases in `PROD_2_DRIFT` | 296 |
| True fraud rate in `PROD_2_DRIFT` | 1.78% |

By design, training uses observed labels in `IS_FRAUD`; evaluation uses the true labels in `TRUE_FRAUD`, which are available only because this is synthetic data. Observed labels include omissions and delay.

Source: `00_setup_data.ipynb`, 2026-11-19, local FULL.

## 01 Unsupervised Anomaly Detection

The evaluation set excluding level shifts contains 1,016 days, with 96 injected anomalies as ground truth.

| Method | Precision | Recall | F1 | PR-AUC | Alerts |
|---|---:|---:|---:|---:|---:|
| Z-score | 0.838 | 0.646 | 0.729 | 0.789 | 74 |
| `ANOMALY_DETECTION` (both directions) | 0.275 | 0.948 | 0.426 | 0.873 | 331 |
| `ANOMALY_DETECTION` (upward only) | 0.603 | 0.823 | 0.696 | 0.837 | 131 |
| Isolation Forest | 0.339 | 0.969 | 0.503 | 0.507 | 274 |
| LOF (ML Jobs) | 0.427 | 1.000 | 0.598 | 0.999 | 225 |

The design conclusion is that an anomaly is not confirmed fraud. When only cost increases are relevant, `ANOMALY_DETECTION` Precision improved from 0.275 to 0.603. However, Recall for downward anomalies declines, so define the business requirement before setting conditions and thresholds.

Source: `01_anomaly_detection.ipynb`, 2026-11-19, local FULL.

## 02 Supervised Fraud Detection

The minimum-cost threshold selected in the `TEST` period was 0.30. Under the notebook assumption of JPY 50,000 per FN and JPY 1,000 per FP, it produced 962 alerts, Recall of 0.953, and an expected cost of 119.9 ten-thousand JPY. The expected cost at threshold 0.50 was 136.0 ten-thousand JPY.

| Period | PR-AUC | Precision | Recall | F1 | FP | FN | Expected cost (10,000 JPY) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| TEST | 0.658 | 0.169 | 0.953 | 0.288 | 799 | 8 | 119.9 |
| PROD_1 | 0.590 | 0.273 | 0.667 | 0.388 | 872 | 164 | 907.2 |
| PROD_2_DRIFT | 0.505 | 0.255 | 0.613 | 0.360 | 1,645 | 356 | 1,944.5 |

The design conclusion is to split by time and not judge a model by Accuracy alone. `NIGHT_EC` Recall was not applicable in TEST, 0.352 in `PROD_1`, and 0.355 in `PROD_2_DRIFT`; it declined for a fraud pattern absent from training. The registered `FRAUD_XGB` V1 was first trained in the Workspace runtime, then reused by local runs; its stored score can therefore differ in the third decimal from the local in-notebook training score. The specific contribution of xgboost version versus thread count was not isolated.

Source: `02_fraud_detection.ipynb`, 2026-11-19, local FULL.

## 03 Evaluation Metrics and Thresholds

| Selection method | Threshold | Alerts | Precision | Recall | FP | FN | Cost (10,000 JPY) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Minimum expected cost | 0.30 | 962 | 0.169 | 0.953 | 799 | 8 | 119.9 |
| Maximum Precision with Recall >= 0.8 | 0.85 | 355 | 0.386 | 0.801 | 218 | 34 | 191.8 |
| Maximum Recall with at most 1,240 alerts | 0.20 | 1,113 | 0.147 | 0.959 | 949 | 7 | 129.9 |

TEST PR-AUC was 0.658, ROC-AUC was 0.993, and the fraud rate was 0.0066. At threshold 0.5, Precision was 0.217, Recall 0.906, F1 0.350, FP 560, and FN 16.

The design conclusion is not to treat 0.5 as the default correct threshold. Select it by explicitly considering FN/FP costs, a lower Recall bound, and review capacity. The cost-minimum threshold (0.30) differed from the threshold that maximized Recall within the alert cap (0.20).

Source: `03_metrics_and_threshold.ipynb`, 2026-11-19, local FULL.

## 04a Image AutoEncoder

In the 2026-11-19 FULL TEST run on `CPU_X64_M` (k=16, outer two pixels masked), top-k reconstruction error was more effective than mean MSE over the interior. The local environment used `snowflake-ml-python` 2.7.0 and `torch` 2.15.0 from `uv.lock`.

| Metric | MSE | Top-k |
|---|---:|---:|
| PR-AUC | 0.835 | 0.943 |
| Precision | 0.771 | 0.797 |
| Recall | 0.840 | 0.940 |
| F1 | 0.804 | 0.862 |
| Threshold | 0.00041 | 0.00262 |

Top-k Recall by defect type was 1.00 for SCRATCH, 0.90 for SPOT, 1.00 for CRACK, and 0.85 for MISSING. The normal LIGHTING false-alarm rate was 0.38 for MSE and 0.32 for top-k. Bounding-box hit rate (bbox hit) was 0.93 across all defects and 0.968 among flagged defects, against 0.155 by chance. At the VAL threshold there were 118 alerts (TP 94 / FP 24 / FN 6; JPY 132,000); capacity of 100 alerts cost JPY 266,500; the cost-minimum 0.9x threshold produced 206 alerts at JPY 114,500. The cost minimum is a TEST what-if and exceeds review capacity.

Masking the outer two pixels means this detector does not cover defects in that region. Per-type counts are 20-50 images, so Recall differences of one or two images should not be generalized.

Source: `04a_autoencoder.ipynb`, 2026-11-19, FULL.

## 04b LLM Compliance Assessment

Assessed 300 inquiries (90 violations and 210 normal cases).

| Method | TP | FP | FN | TN | Precision | Recall | F1 | Accuracy |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Keyword rules | 21 | 4 | 69 | 206 | 0.840 | 0.233 | 0.365 | 0.757 |
| `AI_FILTER` | 80 | 0 | 10 | 210 | 1.000 | 0.889 | 0.941 | 0.967 |
| `AI_CLASSIFY` | 84 | 0 | 6 | 210 | 1.000 | 0.933 | 0.966 | 0.980 |

This table is the Japanese FULL execution on 2026-11-19. For 90 violations, `AI_CLASSIFY` category agreement was 0.867. By design, an LLM's rationale supports human review of the source text and is not the only basis for the final decision. LLM output can change between executions.

The setup also creates English inquiries in `RAW.INQUIRIES_EN`; its templates correspond one-to-one with the Japanese templates and retain identical `CHANNEL`, category, and violation labels for every `INQUIRY_ID`. English notebooks select data and prompts through `LANG` and write results to `RESULTS.INQUIRY_JUDGEMENTS_EN`.

The Japanese and English notebooks were run locally in FULL mode on 2026-11-19 with the following results. The keyword rule gives the same result in both languages (the English keywords are translations of the Japanese ones). The LLM results vary slightly by language and by run.

| Method | Japanese TP / FN | Japanese Recall | English TP / FN | English Recall |
|---|---:|---:|---:|---:|
| Keyword rules | 21 / 69 | 0.233 | 21 / 69 | 0.233 |
| `AI_FILTER` | 80 / 10 | 0.889 | 76 / 14 | 0.844 |
| `AI_CLASSIFY` | 84 / 6 | 0.933 | 86 / 4 | 0.956 |

There were 0 FPs in both languages. The `AI_CLASSIFY` category agreement was 0.867 for Japanese and 0.911 for English. The `AI_COUNT_TOKENS` estimate of `AI_CLASSIFY` input tokens was 121,334 for Japanese and 103,190 for English.

Source: `04b_llm_compliance.ipynb`, 2026-11-19, local FULL.

## 05 Human-in-the-Loop

| Item | V2 (with review labels) | V2_NOHITL (without review labels) |
|---|---:|---:|
| TEST PR-AUC | 0.690 | 0.645 |
| PROD_2_DRIFT PR-AUC | 0.604 | 0.490 |
| PROD_2_DRIFT Precision | 0.315 | 0.295 |
| PROD_2_DRIFT Recall | 0.692 | 0.585 |
| PROD_2_DRIFT F1 | 0.433 | 0.392 |
| PROD_2_DRIFT FP | 1,387 | 1,286 |
| PROD_2_DRIFT FN | 283 | 382 |

Synthetic review outcomes produced 1,331 confirmed labels with Accuracy 0.935. V2 used these labels and had TEST PR-AUC 0.689686; V2_NOHITL had 0.644793. To capture 90% of `PROD_2_DRIFT` fraud, V1 required 6,382 reviews, V2_NOHITL 5,062, and V2 3,995.

The design conclusion is to retain quality-managed review outcomes as confirmed labels and compare retrained models under identical evaluation conditions. Review outcomes here are synthetic scenarios.

Source: `05_human_in_the_loop.ipynb`, 2026-11-19, local FULL.

## 06 MLOps

In V1 `PROD_2_DRIFT`, PSI was 0.0019, within the stable guideline of less than 0.1, while Recall declined from 0.906 in TEST to 0.577.

| Model | PR-AUC | Recall@P0.5 | Recall@th0.5 | Expected cost (10,000 JPY) | Promotion decision |
|---|---:|---:|---:|---:|---|
| V1 | 0.505 | 0.483 | 0.577 | 2,062.7 | Current version |
| V2 | 0.604 | 0.567 | 0.692 | 1,553.7 | Passed |
| V2_NOHITL | 0.490 | 0.459 | 0.585 | 2,038.6 | Failed |

V2 met promotion criteria for PR-AUC, Recall at Precision 0.5, expected cost, and no segment degradation, so it was promoted to `PRODUCTION`. A rollback was then executed, leaving `PRODUCTION = V1` and `CHALLENGER = V2`. All Task graph Tasks were confirmed `suspended` after execution.

The design conclusion is to combine performance from confirmed labels, business cost, promotion gates, audit logs, and rollback rather than relying only on distribution metrics such as PSI.

Source: `06_mlops.ipynb`, 2026-11-19, local FULL.

## 07 LLMOps

The final 2026-11-19 JST FULL run promoted custom V2 after its holdout-v2 gate, leaving production on `V2:ITER_7` in Japanese and `V2:ITER_6` in English. `AI_CLASSIFY` remained more accurate: its margin over V2 was 0.087 in Japanese and 0.012 in English. The custom-function gate is a separate decision: it compares V2 with V1, requiring gain of at least 0.02 and seed-relative cost no more than 5x.

| Metric | Japanese | English |
|---|---:|---:|
| Holdout v1: `AI_CLASSIFY` / V1 | 0.967 / 0.867 | 0.984 / 0.944 |
| Holdout v2: V1 | 0.826 | 0.931 |
| Holdout v2: `AI_CLASSIFY` (three runs) | 0.971 | 0.976 |
| Holdout v2: V2 | 0.884 (`ITER_7`) | 0.964 (`ITER_6`) |
| V1-to-V2 gate: gain / seed-relative cost | +0.058 / 2.76x | +0.033 / 2.87x |
| V1-to-V2: fixed / broken, all 190 rows | 19 / 8 | 13 / 6 |
| V1-to-V2: fixed / broken, 40 new arrivals | 3 / 1 | 5 / 1 |

The new-arrival gap is closed in English: V2 improves the 40 arrivals by a net four rows (V1 wrong 7 -> V2 wrong 3). It is not closed in Japanese: V2 improves them by a net two rows (V1 wrong 13 -> V2 wrong 11), less than half of the original error count. The V1 new-arrival versus original-row gap was 0.192 in Japanese; this is why the next loop is still required. The displayed per-1,000-judgement estimate makes `AI_CLASSIFY` about 7.7x V2 in both languages. The break-even point for the initial Optimize cost is about 850-1,100 judgements per language.

Optimize is variable on identical LIGHT data. Across four runs, V2 scored 0.911-0.983 in Japanese (four of four gate passes) and 0.908-0.983 in English (two of four passes). The spread is roughly five of 71 rows, wider than the 0.02 gate, so do not promote from one run alone. Rollback and roll-forward completed in both languages and modes.

Source: `07_llmops.ipynb`, 2026-11-19 JST, FULL / LIGHT.

## FULL and LIGHT Differences

For 04a, LIGHT trains for 20 epochs and FULL for 30, so the scores differ by design. The 2026-11-19 FULL run of 05 reused V1 first registered in the Workspace runtime, so its values differ from an earlier local FULL. The contribution of xgboost version versus thread count was not isolated.

| Module | Item | 2026-11-19 local FULL | Earlier LIGHT (not remeasured) |
|---|---|---:|---:|
| 04a | Image AutoEncoder TEST PR-AUC (MSE / top-k) | 0.835 / 0.943 | 0.677 / 0.900 |
| 05 | V2 TEST PR-AUC (`pr_auc_test`) | 0.6897 | 0.6685 |
| 05 | V2_NOHITL TEST PR-AUC (`pr_auc_test`) | 0.6448 | 0.6532 |
| 05 | `PROD_2_DRIFT` PR-AUC (V2 / V2_NOHITL) | 0.604 / 0.490 | 0.597 / 0.487 |
| 05 | Reviews needed to capture 90% of fraud in `PROD_2_DRIFT` (V2 / V2_NOHITL) | 3,995 / 5,062 | 3,984 / 5,290 |

The LIGHT values are earlier saved outputs and were not remeasured on 2026-11-19. 04b LIGHT assesses only a stratified sample of 60 records, so its metrics cannot be compared with FULL, which assesses 300.

In the fresh 2026-11-19 environment, local FULL runs of both Japanese and English completed modules 00 through 07. Modules 01 through 03, 05, and 06 share the numerical change caused by V1 first being registered in the Workspace runtime, because they use the same `FRAUD_XGB` V1 and `RESULTS.FRAUD_SCORES`. LLM outputs in 04b can vary by language and execution.

Source: executed 2026-11-19 local FULL notebooks and earlier, not-remeasured LIGHT outputs.
