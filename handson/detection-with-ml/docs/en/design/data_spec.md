# Data Specification

[日本語](../../ja/design/data_spec.md)

All data used by this hands-on is **synthetic**. Generation scripts are in `data/generate/*.py` (numpy / pandas), and loading is performed by `common/data_load.py` (called from the module 00 notebook). The random seed is fixed at `42`, so rerunning in the same environment produces the same data. No external datasets are used.

## RAW.WH_DAILY_CREDITS (Module 01)
| Column | Type | Description |
|---|---|---|
| USAGE_DATE | DATE | 2024-11-01 through 2026-10-31 |
| WAREHOUSE_NAME | VARCHAR | ETL_WH, BI_WH, DS_WH, ADHOC_WH, APP_WH, DEV_WH (fictional names) |
| CREDITS | FLOAT | Baseline x weekday (weekday 1.0 / weekend 0.3; ETL is 0.8 on weekends) x month-end factor (1.5 for the last 3 business days; BI and ETL only) x trend (+20% annually) x noise (log-normal sigma=0.1) |
| QUERY_COUNT | NUMBER | Proportional to credits plus noise |
| IS_INJECTED | BOOLEAN | Whether an anomaly was injected (**evaluation label**, unavailable in practice) |
| ANOMALY_TYPE | VARCHAR | SPIKE (x3-6, 1 day), RUNAWAY (x2.5, 3-5 consecutive days), DROP (x0.05), LEVEL_SHIFT (DEV_WH x1.8 from 2026-08) |

Injected anomalies: 13-17 days in the final 6 months for each warehouse (5 SPIKE days, two RUNAWAY incidents lasting 3-5 consecutive days, and 2 DROP days; approximately 2% of the full period). Separately, DEV_WH has a LEVEL_SHIFT from 2026-08. The table has 4,380 rows.

## RAW.CUSTOMERS (Modules 02-06)
CUSTOMER_ID, HOME_COUNTRY (JP is 90%), SIGNUP_DATE, AGE_BAND, SEGMENT (standard / gold / platinum), and AVG_AMOUNT (each customer's typical spending amount). 5,000 customers.

## RAW.TRANSACTIONS (Modules 02-06)
Approximately 307,000 (306,826) payment transactions.

| Column | Description |
|---|---|
| TX_ID, CUSTOMER_ID, TX_TS | 2025-11-01 through 2026-10-31. A Poisson process per customer (average 5 transactions per month), plus normal consecutive purchases |
| AMOUNT | Log-normal distribution centered on the customer's AVG_AMOUNT |
| MERCHANT_CATEGORY | grocery, restaurant, travel, electronics, ec_digital, fuel, luxury, other |
| CHANNEL | pos / ec |
| TX_COUNTRY | Normally HOME_COUNTRY |
| DEVICE_NEW | BOOLEAN |
| IS_FRAUD | **Observed label** (confirmed by chargebacks). Training uses only this label |
| TRUE_FRAUD | **True fraud** (approximately 1%). Evaluation only (known because the data is synthetic; unavailable in practice) |
| FRAUD_PATTERN | Listed below. NULL for normal transactions |
| PERIOD | TRAIN (through 2026-06), TEST (2026-07), PROD_1 (2026-08), PROD_2_DRIFT (2026-09 through 10) |

**True fraud rate by period (`TRUE_FRAUD`; checked on 2026-12-01 by aggregating `RAW.TRANSACTIONS`)**

| Period | Transactions | True fraud | Fraud rate |
|---|---:|---:|---:|
| TRAIN | 202,777 | 1,422 | 0.70% |
| TEST | 26,018 | 171 | 0.66% |
| PROD_1 | 26,289 | 492 | 1.87% |
| PROD_2_DRIFT | 51,742 | 920 | 1.78% |

In the production periods (PROD_1 onward), the fraud rate is about 2.7 times that of TRAIN (the new pattern `NIGHT_EC` appears from 2026-08). Even with the same threshold, Precision and the alert count change by period, so account for this difference in the rate when you compare across periods.

**Normal transactions that resemble fraud (overlap):** If normal and fraudulent transactions were perfectly separable, threshold adjustment, review-target selection, and the effect of human review would not be visible. The data intentionally includes overlap.
- Overseas travel: approximately 1.2% of normal transactions. International, amount x1.5-15, travel/luxury/electronics/restaurant; 20% use a new device.
- High-value domestic purchases: approximately 0.6%. Amount x4-20, electronics/luxury; 15% use a new device.
- Late-night low-value e-commerce (such as game purchases): approximately 1.5%. 00:00-05:00, ec_digital.
- Consecutive low-value e-commerce purchases: approximately 1% of normal transactions added in bundles of 3-6 (100-1,500 JPY within one hour).

**Fraud patterns**
- CARD_TESTING: 1-8 transactions of 100-1,500 JPY within a short time (40% have only 1-2 transactions), e-commerce; 50% use a new device.
- TAKEOVER: amount x1.5-20 (log-uniform), electronics/luxury/travel/other; 70% international (30% domestic); 70% use a new device.
- NIGHT_EC (for drift; from 2026-08 only): 1-3 late-night transactions between 01:00 and 05:00, amount x1.5-5, mainly ec_digital, domestic; 60% use a new device. This pattern is absent from TRAIN, so a model trained on TRAIN misses many cases (concept drift).

**Missing and delayed labels (difference between IS_FRAUD and TRUE_FRAUD)**
- Across all periods, 4% of fraud never receives a chargeback.
- In PROD_1 and PROD_2_DRIFT, chargebacks have not yet arrived. For patterns other than NIGHT_EC, 70% are observed; for NIGHT_EC (a new pattern that is harder to notice), only 5% are observed.
- No errors label normal transactions as fraud (`IS_FRAUD` is a subset of `TRUE_FRAUD`).
- Human review (module 05) can find fraud before chargebacks and make it available as a label, improving retraining.

## RAW.INQUIRIES (Module 04b)
INQUIRY_ID, CHANNEL (mail / chat / phone_memo), BODY (60-250 Japanese characters), TRUE_CATEGORY (PII_EXPOSURE / HARASSMENT / IMPROPER_REQUEST / MISLEADING_SOLICITATION / NONE), and IS_VIOLATION. There are 300 records, with approximately 30% violations. The records are generated from templates and paraphrases, including expressions without keywords. All personal information is fictional (for example, 090-0000-xxxx and fictional addresses).

The setup process also creates `RAW.INQUIRIES_EN`, an English dataset with 300 records. Its English templates correspond one-to-one with the Japanese templates and use the same placeholders and random-number consumption. For every `INQUIRY_ID`, `CHANNEL`, category, and violation label are identical to `RAW.INQUIRIES`. The English `BODY` length is limited to 120-600 characters by the generator; the generated texts are 163-333 characters. Japanese and English notebooks are available; 04b selects its dataset and prompts by `LANG`, writing English results to `RESULTS.INQUIRY_JUDGEMENTS_EN`.

## RAW.INQUIRIES_NEW / RAW.INQUIRIES_NEW_EN (Module 07)
Each language has 100 synthetic new-arrival inquiries that use new phrasings of existing categories. There are 40 violations. Japanese and English retain matching `CHANNEL`, category, and violation labels per `INQUIRY_ID`. Only `REVIEW_POOL` rows that actually reach review are added, with synthetic reviewed labels, to development dataset v1 (150 rows) to make v2 (FULL: 29 Japanese rows and 33 English rows are added, so v2 has 179 Japanese rows and 183 English rows in total). A separately reserved 40-record `HOLDOUT_POOL` is added only to holdout v2 for promotion decisions, making it 190 rows. No holdout version is ever passed to Optimize.

## RAW.INSPECTION_IMAGES (Module 04a)
Synthetic 32x32 grayscale product-surface images. Columns are `IMAGE_ID`, `SPLIT`, `PIXELS` (1,024 integers from 0 to 255), `IS_DEFECT`, `DEFECT_TYPE`, `BBOX_X`, `BBOX_Y`, `BBOX_W`, and `BBOX_H`. Seed 42 and language independent. TRAIN has 2,000 images (1% defects), VAL 500 (10% defects, no `LIGHTING`), and TEST 1,000 (10% defects plus 50 normal `LIGHTING` images). Defects are `SCRATCH`, `SPOT`, `CRACK`, and `MISSING`; `LIGHTING` is a visually different but normal condition.

04a calculates error over the 28x28 interior, masking the outer two pixels to avoid a convolutional-decoder edge artifact. A defect within the masked outer two pixels is outside this detector's coverage.

## FEATURES.TX_FEATURES
Features created from `RAW.TRANSACTIONS` and `RAW.CUSTOMERS` by SQL in `setup/03_features.sql`. They include log amount, the ratio to the customer's usual amount, time of day, international/new-device/e-commerce indicators, merchant-category one-hot features, transaction counts and total amounts in the previous 1 hour and 24 hours, and days since sign-up. Window functions **exclude the current transaction** (up to `1 second PRECEDING`) to avoid information leakage.

## REVIEW schema (Module 05)
- `QUEUE(TX_ID, SCORE, BAND[HIGH/MID/LOW], MODEL_VERSION, REASON, STATUS[OPEN/IN_REVIEW/ESCALATED/DONE], CREATED_AT, PRIORITY)`
- `DECISIONS(TX_ID, REVIEWER, DECISION[FRAUD/LEGIT/HOLD], REVIEW_ROUND[1/2], COMMENT, DECIDED_AT)`
- `MANAGERS(USER_NAME)`: the users allowed to make the third, final (manager) decision. An empty table counts as not configured: the screen shows a warning and anybody can record it (for learning)
- `LABELS` (view): among the confirmed decisions (FRAUD / LEGIT), the latest one of the latest round. HOLD is a state, not a decision, so it is removed before the latest row is chosen (a HOLD recorded after a decision does not erase the confirmed label) -> used for retraining
- The reviewer (`REVIEWER`) is the `st.user` user name of the person using the screen (in an app that runs with owner's rights, `CURRENT_USER()` is the same for everybody).
- The hands-on **simulates** reviewer decisions (`common/hitl_scenario.py`). Each reviewer agrees with the true label with probability 0.87; the final label accuracy after double-checking and manager decisions is approximately 94%. In practice, decisions entered by people in the application are used.

## RESULTS / MONITORING
- The DDL of the result, review, and monitoring tables is consolidated in `setup/02_tables.sql` (including the `SCORED_AT` column of `RESULTS.INFERENCE_LOG` and `MONITORING.BAND_CONFIG`; `pipelines/fraud_dag.sql` does not define them). Only `RESULTS.FRAUD_SCORES`, `RESULTS.INQUIRY_JUDGEMENTS(_EN)`, and the view `REVIEW.LABELS` use `CREATE OR REPLACE`; the others use `CREATE TABLE IF NOT EXISTS`.
- `RESULTS.WH_ANOMALIES`, `RESULTS.WH_LOF_SCORES` (01), `RESULTS.EVAL_SCORES` (03), `RESULTS.FRAUD_SCORES` (02), `RESULTS.INQUIRY_JUDGEMENTS(_EN)` (04b), `RESULTS.INFERENCE_LOG` (06), and `RESULTS.LLM_JUDGEMENTS(_EN)` (07).
- `RESULTS.AE_IMAGE_SCORES` (04a): `IMAGE_ID`, `SPLIT`, `IS_DEFECT`, `DEFECT_TYPE`, `RECON_ERROR`, `TOPK_ERROR`, `IS_ANOMALY`, `BBOX_HIT`, `MODEL_VERSION`, and `SCORED_AT`. Mean squared error over the top k=16 pixels in the interior is the primary score.
- `RESULTS.AE_IMAGE_RECON_SAMPLES` (04a): up to two test samples each for TP/FN/FP/TN with arrays for the input, reconstruction, and error map, plus defect-box data. A missing type is omitted.
- `REVIEW.LLM_REVIEW_QUEUE(_EN)` (07) retains new-arrival judgements, review selection, and the synthetic confirmed label. `RESULTS.LLM_JUDGEMENTS(_EN)` records the AI-function version used for every judgement.
- `MODELS.INQUIRY_DEV_DS` / `INQUIRY_HOLDOUT_DS` (suffix `_EN` in English): versioned `SNOWFLAKE.ML.DATASET` objects for Evaluate / Optimize. v1 splits the original 300 rows into alternating, category-specific `INQUIRY_ID` development and holdout sets of 150 rows each, and the two sets do not share inquiry templates (at generation time, development rows are built from the first half of each template pool and holdout rows from the second half; this is fixed by random seed 42, `TRUE_CATEGORY` and `CHANNEL` do not change, and it is the same in Japanese and English). v2 adds reviewed rows that reach the development queue (FULL: 29 Japanese rows, 33 English rows) and separately reserved 40 new arrivals to holdout. `MODELS.LLMOPS_BUSINESS_SCORE(_EN)` is a business metric: 1.0 correct; 0.5 correct violation with wrong category; 0.3 false positive; 0.0 missed violation. `MODELS.LLMOPS_EVAL_*` / `LLMOPS_OPT_*` retain experiments.
- `MONITORING.METRIC_HISTORY` and `MONITORING.PROMOTION_LOG` retain evaluation, promotion, and rollback evidence for 06 and 07. Module 07 deletes only rows for `JUDGE_INQUIRY_PROD(_EN)`.
