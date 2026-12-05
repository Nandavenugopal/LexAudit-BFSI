# Untimely Response Prediction — Corrected Evaluation

## Target

- Positive class: No (untimely response).
- Negative class: Yes (timely response).
- This is a response-outcome prediction, not legal violation detection.

## Dataset and date split

- Records: 667,140
- Distinct dates: 31
- Date coverage: 2026-08-01 to 2026-08-31
- Train rows: 467,274
- Validation rows: 103,969
- Test rows: 95,897
- Untimely test examples: 84

## Test performance

| Metric | Majority baseline | LightGBM default | LightGBM selected |
|---|---:|---:|---:|
| accuracy | 0.9991 | 0.9152 | 0.1863 |
| balanced_accuracy | 0.5000 | 0.5532 | 0.2479 |
| untimely_precision | N/A | 0.0020 | 0.0003 |
| untimely_recall | 0.0000 | 0.1905 | 0.3095 |
| untimely_f1 | N/A | 0.0039 | 0.0007 |
| roc_auc_untimely | N/A | 0.2749 | 0.2749 |
| pr_auc_untimely | N/A | 0.0044 | 0.0044 |

## Confusion matrix

Rows = actual class; columns = predicted class. Class 0 = timely, class 1 = untimely.

[[17842, 77971], [58, 26]]

## Threshold

- Validation-selected threshold: 0.01
- Threshold was selected on validation data, not test data.

## Limitations

- The dataset covers only the date range shown above.
- The untimely class is rare; test support must be considered.
- A larger multi-month dataset is needed for stronger temporal validation.
- Company identity may cause memorization.
- Predictions do not establish regulatory violations.