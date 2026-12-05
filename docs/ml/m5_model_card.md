# LexAudit-BFSI — M5 LightGBM Model Card

## Intended use
Historical risk stratification of CFPB complaint response timeliness.
This model does not determine legal violations or regulatory non-compliance.

## Target
`timely_response = No` is the positive class (untimely response).

## Data and chronological evaluation
- Training sample rows: 498,772 (2011–2023)
- Validation sample rows: 136,636 (2024)
- Test sample rows: 272,587 (2025)
- 2026 was not used.

## Features
product, sub_product, issue, sub_issue, company, state, submitted_via, received_year, received_month

## Selected parameters
```json
{
  "num_leaves": 31,
  "learning_rate": 0.05,
  "max_depth": -1
}
```

## Test metrics
| Metric | Result |
|---|---:|
| records | 272587 |
| untimely_records | 1315 |
| untimely_rate_percent | 0.48241478867297416 |
| threshold | 0.08 |
| precision | 0.0860655737704918 |
| recall | 0.01596958174904943 |
| f1 | 0.026940346375881975 |
| pr_auc | 0.06750780210941021 |
| roc_auc | 0.9610501917063418 |
| brier_score | 0.004679820847077402 |
| raw_probability_brier | 0.03125342647735746 |
| calibrated | True |

## Calibration
- Raw validation Brier score: 0.03457514
- Calibrated validation Brier score: 0.00235071
- Sigmoid calibration used: True

## Threshold
- Validation-selected threshold: 0.08000000
- Threshold was selected using validation data only.

## Limitations and responsible use
- Predicts historical CFPB response timeliness, not legal violations.
- CFPB complaints are observational and not representative of all consumers.
- The training sample is class-enriched; probability calibration is assessed on validation data.
- Company identity may contribute to memorization and temporal drift.
- Validation and test represent later time periods than training.
- The 2026 period was not used in this milestone.
- Predictions should support human review, not replace it.
- Subgroup metrics are descriptive and may be unstable for small groups.

## Reproducibility
- Random seed: 42
- Model and preprocessing are stored together in the inference bundle.
- Metadata and tuning trials are saved under artifacts/ml and artifacts/models.