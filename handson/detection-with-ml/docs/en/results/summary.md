# Execution Results Summary

[日本語](../../ja/results/summary.md)

This document separates figures that can vary by execution from stable design conclusions. The random seed is 42, but values can vary slightly based on runtime library versions, LLM output, and the ML Job environment. Reproducing trends is important: for example, FP/FN move in opposite directions as the threshold changes, and Recall can decline even when PSI remains stable.

Unless otherwise noted, the figures are from executed notebooks with matching names under `notebooks/en/`, run locally in `FULL` mode on 2026-12-01 in a fresh environment. Modules 04b and 07 cite the Japanese and English outputs separately.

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

Source: `00_setup_data.ipynb`, 2026-12-01, local FULL.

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

Source: `01_anomaly_detection.ipynb`, 2026-12-01, local FULL.

## 02 Supervised Fraud Detection

The minimum-cost threshold selected in the `TEST` period was 0.20. Under the notebook assumption of JPY 50,000 per FN and JPY 1,000 per FP, it produced 1,160 alerts, Recall of 0.971, and an expected cost of 124.4 ten-thousand JPY. The expected cost at threshold 0.50 was 138.8 ten-thousand JPY.

| Period | PR-AUC | Precision | Recall | F1 | FP | FN | Expected cost (10,000 JPY) |
|---|---:|---:|---:|---:|---:|---:|---:|
| TEST | 0.655 | 0.143 | 0.971 | 0.249 | 994 | 5 | 124.4 |
| PROD_1 | 0.583 | 0.239 | 0.683 | 0.354 | 1,068 | 156 | 886.8 |
| PROD_2_DRIFT | 0.503 | 0.221 | 0.625 | 0.327 | 2,021 | 345 | 1,927.1 |

The design conclusion is to split by time and not judge a model by Accuracy alone. `NIGHT_EC` Recall was not applicable in TEST, 0.373 in `PROD_1`, and 0.359 in `PROD_2_DRIFT`; it declined for a fraud pattern absent from training. In the 2026-12-01 re-run, module 02 registered `FRAUD_XGB` V1 newly in the local environment (xgboost 3.2.0). In the 2026-11-19 run, V1 was first registered in the Workspace runtime and then reused by local runs, so its stored score could differ in the third decimal from the local in-notebook training score. The specific contribution of xgboost version versus thread count was not isolated.

Source: `02_fraud_detection.ipynb`, 2026-12-01, local FULL.

## 03 Evaluation Metrics and Thresholds

| Selection method | Threshold | Alerts | Precision | Recall | FP | FN | Cost (10,000 JPY) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Minimum expected cost | 0.20 | 1,160 | 0.143 | 0.971 | 994 | 5 | 124.4 |
| Maximum Precision with Recall >= 0.8 | 0.80 | 415 | 0.340 | 0.825 | 274 | 30 | 177.4 |
| Maximum Recall with at most 1,240 alerts | 0.20 | 1,160 | 0.143 | 0.971 | 994 | 5 | 124.4 |

TEST PR-AUC was 0.655, ROC-AUC was 0.993, and the fraud rate was 0.0066. At threshold 0.5, Precision was 0.209, Recall 0.906, F1 0.339, FP 588, and FN 16.

The design conclusion is not to treat 0.5 as the default correct threshold. Select it by explicitly considering FN/FP costs, a lower Recall bound, and review capacity. In this run, the cost-minimum threshold and the threshold that maximized Recall within the alert cap (1,240 alerts) were the same, 0.20 (1,160 alerts), because the lowest candidate within the cap was also the cost-minimum candidate. The two need not coincide; if they do not, they give different thresholds.

Source: `03_metrics_and_threshold.ipynb`, 2026-12-01, local FULL.

## 04a Image AutoEncoder

In the 2026-12-01 FULL TEST run on `CPU_X64_M` (k=16, outer two pixels masked), top-k reconstruction error was more effective than mean MSE over the interior. The local environment used `snowflake-ml-python` 2.7.0 from `uv.lock`. The FULL training ran in the ML Job container (Container Runtime) with `torch` 2.13.0+cpu, as shown in the notebook's job log (`uv.lock` pins `torch` 2.15.0 locally, but it was not used for the training).

| Metric | MSE | Top-k |
|---|---:|---:|
| PR-AUC | 0.835 | 0.943 |
| Precision | 0.771 | 0.797 |
| Recall | 0.840 | 0.940 |
| F1 | 0.804 | 0.862 |
| Threshold | 0.00041 | 0.00262 |

Top-k Recall by defect type was 1.00 for SCRATCH, 0.90 for SPOT, 1.00 for CRACK, and 0.85 for MISSING. The normal LIGHTING false-alarm rate was 0.38 for MSE and 0.32 for top-k. Bounding-box hit rate (bbox hit) was 0.93 across all defects and 0.968 among flagged defects, against 0.155 by chance. At the VAL threshold there were 118 alerts (TP 94 / FP 24 / FN 6; JPY 132,000); capacity of 100 alerts cost JPY 266,500; the cost-minimum 0.9x threshold produced 206 alerts at JPY 114,500. The cost minimum is a TEST what-if and exceeds review capacity.

Masking the outer two pixels means this detector does not cover defects in that region. Per-type counts are 20-50 images, so Recall differences of one or two images should not be generalized.

Source: `04a_autoencoder.ipynb`, 2026-12-01, FULL.

## 04b LLM Compliance Assessment

Assessed 300 inquiries (90 violations and 210 normal cases).

| Method | TP | FP | FN | TN | Precision | Recall | F1 | Accuracy |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Keyword rules | 18 | 7 | 72 | 203 | 0.720 | 0.200 | 0.313 | 0.737 |
| `AI_FILTER` | 82 | 0 | 8 | 210 | 1.000 | 0.911 | 0.953 | 0.973 |
| `AI_CLASSIFY` | 85 | 0 | 5 | 210 | 1.000 | 0.944 | 0.971 | 0.983 |

This table is the Japanese FULL execution on 2026-12-01. For 90 violations, `AI_CLASSIFY` category agreement was 0.922. By design, an LLM's rationale supports human review of the source text and is not the only basis for the final decision. LLM output can change between executions.

The setup also creates English inquiries in `RAW.INQUIRIES_EN`; its templates correspond one-to-one with the Japanese templates and retain identical `CHANNEL`, category, and violation labels for every `INQUIRY_ID`. English notebooks select data and prompts through `LANG` and write results to `RESULTS.INQUIRY_JUDGEMENTS_EN`.

The Japanese and English notebooks were run locally in FULL mode on 2026-12-01 with the following results. The keyword rule gives the same result in both languages (the English keywords are translations of the Japanese ones). The LLM results vary slightly by language and by run.

| Method | Japanese TP / FN | Japanese Recall | English TP / FN | English Recall |
|---|---:|---:|---:|---:|
| Keyword rules | 18 / 72 | 0.200 | 18 / 72 | 0.200 |
| `AI_FILTER` | 82 / 8 | 0.911 | 77 / 13 | 0.856 |
| `AI_CLASSIFY` | 85 / 5 | 0.944 | 87 / 3 | 0.967 |

`AI_FILTER` and `AI_CLASSIFY` had 0 FPs in both languages. The `AI_CLASSIFY` category agreement was 0.922 for both Japanese and English. The `AI_COUNT_TOKENS` estimate of `AI_CLASSIFY` input tokens was 121,422 for Japanese and 103,247 for English.

Source: `04b_llm_compliance.ipynb`, 2026-12-01, local FULL.

## 05 Human-in-the-Loop

| Item | V2 (with review labels) | V2_NOHITL (without review labels) |
|---|---:|---:|
| TEST PR-AUC | 0.671 | 0.645 |
| PROD_2_DRIFT PR-AUC | 0.601 | 0.490 |
| PROD_2_DRIFT Precision | 0.316 | 0.295 |
| PROD_2_DRIFT Recall | 0.692 | 0.585 |
| PROD_2_DRIFT F1 | 0.434 | 0.392 |
| PROD_2_DRIFT FP | 1,376 | 1,286 |
| PROD_2_DRIFT FN | 283 | 382 |

Synthetic review outcomes produced 1,310 confirmed labels with Accuracy 0.941. V2 used these labels and had TEST PR-AUC 0.671334; V2_NOHITL had 0.644793. To capture 90% of `PROD_2_DRIFT` fraud, V1 required 5,890 reviews, V2_NOHITL 5,062, and V2 3,885.

The design conclusion is to retain quality-managed review outcomes as confirmed labels and compare retrained models under identical evaluation conditions. Review outcomes here are synthetic scenarios.

Source: `05_human_in_the_loop.ipynb`, 2026-12-01, local FULL.

## 06 MLOps

In V1 `PROD_2_DRIFT`, PSI was 0.0015, within the stable guideline of less than 0.1, while Recall declined from 0.906 in TEST to 0.570.

| Model | PR-AUC | Recall@P0.5 | Recall@th0.5 | Expected cost (10,000 JPY) | Promotion decision |
|---|---:|---:|---:|---:|---|
| V1 | 0.503 | 0.490 | 0.570 | 2,100.7 | Current version |
| V2 | 0.601 | 0.570 | 0.692 | 1,552.6 | Passed |
| V2_NOHITL | 0.490 | 0.459 | 0.585 | 2,038.6 | Failed |

V2 met promotion criteria for PR-AUC, Recall at Precision 0.5, expected cost, and no segment degradation, so it was promoted to `PRODUCTION`. A rollback was then executed, leaving `PRODUCTION = V1` and `CHALLENGER = V2`. All Task graph Tasks were confirmed `suspended` after execution.

The design conclusion is to combine performance from confirmed labels, business cost, promotion gates, audit logs, and rollback rather than relying only on distribution metrics such as PSI.

Source: `06_mlops.ipynb`, 2026-12-01, local FULL.

## 07 LLMOps

In the 2026-12-01 FULL runs (Japanese and English, each in a separate fresh environment), both languages passed the custom-function gate on holdout v2 and promoted V2: production is `V2:ITER_7` in Japanese and `V2:ITER_2` in English. The English figures below are from the re-run whose output is saved in the notebook. `AI_CLASSIFY` was more accurate than V2 by 0.073 in Japanese; in English the custom V2 was on par with it (gap +0.001, tolerance 0.02). The custom-function gate is a separate decision: it compares V2 with V1, requiring a gain of at least 0.02, a seed-relative cost no more than 5x, and a new-arrival-only business score that does not drop by more than 0.05 from V1. Optimize results vary from run to run and candidates can end as FAILED: in another English run on 2026-12-01, two candidates (`ITER_2` and `ITER_3`) were FAILED, the gate was held (gain -0.002), and production stayed on V1.

| Metric | Japanese | English |
|---|---:|---:|
| Holdout v1: `AI_CLASSIFY` / V1 | 0.980 / 0.864 | 0.982 / 0.953 |
| Holdout v2: V1 | 0.823 | 0.936 |
| Holdout v2: `AI_CLASSIFY` (three runs) | 0.982 | 0.975 |
| Holdout v2: V2 | 0.909 (`ITER_7`) | 0.973 (`ITER_2`) |
| V1-to-V2 gate: gain / seed-relative cost / new-arrival slice change | +0.086 / 1.90x / +0.150 | +0.037 / 2.02x / +0.057 |
| V1-to-V2: fixed / broken, all 190 rows | 21 / 4 | 11 / 2 |
| V1-to-V2: fixed / broken, 40 new arrivals | 6 / 0 | 4 / 1 |

In both languages the new-arrival gap is not closed: V2 improves the 40 new arrivals by a net six rows in Japanese (V1 wrong 13 -> V2 wrong 7) and by a net three rows in English (V1 wrong 7 -> V2 wrong 4), less than half of V1's errors in each case, so the next loop is still required. The V1 new-arrival versus original-row gap was 0.192 in Japanese (0.675 versus 0.867) and 0.091 in English (0.862 versus 0.953). The displayed per-1,000-judgement estimate makes `AI_CLASSIFY` about 9.8x V2 in Japanese (about 27.6x V1) and about 9.9x in English (about 30.2x V1). The rollback to V1 and the roll-forward to V2 were confirmed in both languages. In the 2026-11-19 run, the break-even point for the initial Optimize cost was about 850-1,100 judgements per language, and the final V2 candidates cost 2.76x (Japanese) and 2.87x (English) the seed; these break-even values were not remeasured in the 2026-12-01 re-run.

Optimize is variable on identical LIGHT data. In four earlier LIGHT runs (the 2026-11-19 record, not remeasured on 2026-12-01), V2 scored 0.911-0.983 in Japanese (four of four gate passes) and 0.908-0.983 in English (two of four passes). The spread is roughly five of 71 rows, wider than the 0.02 gate, so do not promote from one run alone. Rollback and roll-forward were also confirmed in both languages and modes on 2026-11-19.

Source: `07_llmops.ipynb`, 2026-12-01, FULL (break-even, LIGHT variance, and the 2026-11-19 rollback confirmation are earlier records).

## FULL and LIGHT Differences

For 04a, LIGHT trains for 20 epochs and FULL for 30, so the scores differ by design. In the 2026-12-01 re-run, V1 was newly registered in the local environment by module 02, so the numbers from 02 onward differ from the 2026-11-19 run (where V1 was first registered in the Workspace runtime). The contribution of xgboost version versus thread count was not isolated.

| Module | Item | 2026-12-01 local FULL | Earlier LIGHT (not remeasured) |
|---|---|---:|---:|
| 04a | Image AutoEncoder TEST PR-AUC (MSE / top-k) | 0.835 / 0.943 | 0.677 / 0.900 |
| 05 | V2 TEST PR-AUC (`pr_auc_test`) | 0.6713 | 0.6685 |
| 05 | V2_NOHITL TEST PR-AUC (`pr_auc_test`) | 0.6448 | 0.6532 |
| 05 | `PROD_2_DRIFT` PR-AUC (V2 / V2_NOHITL) | 0.601 / 0.490 | 0.597 / 0.487 |
| 05 | Reviews needed to capture 90% of fraud in `PROD_2_DRIFT` (V2 / V2_NOHITL) | 3,885 / 5,062 | 3,984 / 5,290 |

The LIGHT values are earlier saved outputs and were not measured in the 2026-12-01 re-run. 04b LIGHT assesses only a stratified sample of 60 records, so its metrics cannot be compared with FULL, which assesses 300.

In the fresh 2026-12-01 environment, local FULL runs of both Japanese and English completed modules 00 through 07. Modules 02, 03, 05, and 06 share the effect of the changed V1 registration, because they use the same `FRAUD_XGB` V1 and `RESULTS.FRAUD_SCORES`. LLM outputs in 04b and 07 can vary by language and execution (Optimize results also vary from run to run).

Source: executed 2026-12-01 local FULL notebooks and earlier, not-remeasured LIGHT outputs.
