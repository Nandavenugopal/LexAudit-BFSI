# Milestone 4 — Machine Learning Baseline Evaluation

## 1. Objective

Milestone 4 establishes a reproducible machine-learning baseline for identifying CFPB complaints associated with historically untimely company responses.

The target is the CFPB `timely_response` field. This is a prediction of a historical response outcome, not a determination of regulatory non-compliance or a legal violation.

## 2. Dataset and target definition

The source dataset contains 19,495,305 complaint records, with 19,495,305 unique complaint IDs and no duplicate IDs in the verified dataset.

Target mapping:

- `Yes` = 0: Timely response.
- `No` = 1: Untimely response.

The positive class is therefore untimely response.

The prediction framing uses fields intended to represent information available at complaint receipt. This is a retrospective early-stage risk-stratification experiment, not proof of what a particular company knew at submission time.

## 3. Chronological split

| Split | Period | Full records | Sample records |
|---|---|---:|---:|
| Training | 2011–2023 | 4,505,142 | 498,772 |
| Validation | 2024 | 2,734,251 | 136,636 |
| Test | 2025 | 5,442,923 | 272,587 |
| Held back | 2026 | Not used | Not used |

The training sample retains all untimely records and 10% of timely records. Validation and test use deterministic 5% samples of both classes.

The training sample therefore does not preserve the natural class prevalence. The Dummy baseline uses inverse sampling weights: 10 for timely records and 1 for untimely records.

## 4. Feature preparation and leakage controls

Features:

- product
- sub_product
- issue
- sub_issue
- company
- state
- submitted_via
- received_year
- received_month

The date field is used to derive year and month and to establish chronological splits.

Excluded fields include:

- timely_response — target
- date_sent_to_company — post-intake information
- company_response_to_consumer — outcome-related information
- company_public_response — response-related information
- complaint_id — identifier
- zip_code — excluded from this baseline
- tags — timing and provenance are not sufficiently established

Categorical features use imputation and one-hot encoding. Numeric date-derived features use median imputation and standard scaling.

## 5. Models implemented

### 5.1 Dummy baseline

A prior-based DummyClassifier provides a simple reference point. Inverse sampling weights correct the inflated positive-class prevalence caused by the training sampling strategy.

### 5.2 Logistic Regression

A Logistic Regression pipeline uses the shared preprocessing pipeline, `class_weight="balanced"`, the SAGA solver, and a fixed random seed.

The current classification threshold is 0.5. Because of class weighting and the sampled training distribution, its predicted probabilities should not yet be treated as calibrated population probabilities.

## 6. Validation results

| Metric | Dummy | Logistic Regression |
|---|---:|---:|
| Records | 136,636 | 136,636 |
| Untimely records | 363 | 363 |
| Precision | 0.0000 | 0.0452 |
| Recall | 0.0000 | 0.7741 |
| F1-score | 0.0000 | 0.0854 |
| PR-AUC | 0.002657 | 0.198432 |
| ROC-AUC | 0.5000 | 0.971409 |
| Brier score | 0.002743 | 0.024224 |

Logistic Regression confusion matrix:

| | Predicted timely | Predicted untimely |
|---|---:|---:|
| Actual timely | 130,337 | 5,936 |
| Actual untimely | 82 | 281 |

## 7. Test results

| Metric | Dummy | Logistic Regression |
|---|---:|---:|
| Records | 272,587 | 272,587 |
| Untimely records | 1,315 | 1,315 |
| Precision | 0.0000 | 0.07699 |
| Recall | 0.0000 | 0.54753 |
| F1-score | 0.0000 | 0.13500 |
| PR-AUC | 0.004824 | 0.083441 |
| ROC-AUC | 0.5000 | 0.946047 |
| Brier score | 0.004857 | 0.018476 |

Logistic Regression confusion matrix:

| | Predicted timely | Predicted untimely |
|---|---:|---:|
| Actual timely | 262,640 | 8,632 |
| Actual untimely | 595 | 720 |

At the 0.5 threshold, Logistic Regression identifies 720 of the 1,315 untimely cases in the test sample. It also incorrectly flags 8,632 timely cases.

## 8. Interpretation

Logistic Regression substantially outperforms the Dummy baseline in ranking performance. Its test PR-AUC is approximately 0.08344 compared with 0.00482 for the Dummy baseline. Its test ROC-AUC is approximately 0.94605 compared with 0.5.

The model detects approximately 54.75% of untimely cases at the current threshold, but precision is approximately 7.70%. This indicates a considerable false-positive burden and means predictions should be treated as review prioritization signals rather than definitive outcomes.

Validation PR-AUC is approximately 0.19843, compared with test PR-AUC of approximately 0.08344. The decline suggests a temporal generalization gap that requires further investigation.

The Brier scores are not a fair direct comparison of probability quality between the two models. Logistic Regression uses balanced class weights and has not yet undergone probability calibration.

## 9. Limitations and safeguards

- The dataset is observational and does not represent every consumer experience.
- The target describes historical company response timeliness, not legal violations.
- The model does not establish causation or regulatory liability.
- The training sample uses class-dependent sampling.
- Company identity may contribute to memorization and temporal distribution shifts.
- The current model produces a high number of false positives.
- The validation and test periods have different untimely-response prevalence.
- The model's probabilities are not yet calibrated.
- The current structured CFPB export does not contain complaint narratives, so this baseline does not perform narrative analysis.
- Predictions require appropriate human review and must not be presented as legal conclusions.

## 10. Artifacts

Models:

- `artifacts/models/dummy_baseline.joblib`
- `artifacts/models/logistic_regression.joblib`

Metrics and evaluation outputs:

- `artifacts/ml/dummy_baseline_validation_metrics.json`
- `artifacts/ml/dummy_baseline_test_metrics.json`
- `artifacts/ml/logistic_regression_validation_metrics.json`
- `artifacts/ml/logistic_regression_test_metrics.json`
- `artifacts/ml/m4_baseline_comparison.json`

Confusion matrix images are saved in `artifacts/ml/`.

Automated tests:

- `tests/test_ml_baseline.py`

## 11. Milestone conclusion

The M4 baseline implementation has been trained and evaluated using chronological training, validation, and test periods. The Dummy baseline and Logistic Regression models have been saved, evaluation metrics and confusion matrices have been generated, and all five baseline tests passed.

Logistic Regression demonstrates substantially stronger ranking performance than the Dummy baseline. However, its false-positive burden, probability calibration, and temporal generalization require further work.

Milestone 5 will investigate LightGBM, validation-based hyperparameter tuning, calibration, subgroup evaluation where supported by the data, and reproducible model inference. The 2025 test set must remain untouched during model selection and calibration.
