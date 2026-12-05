# LexAudit-BFSI — M5 V2 LightGBM Model Card

## Intended use
Historical risk stratification of CFPB complaint response timeliness.
This model does not determine legal violations or regulatory non-compliance.

## Target
`timely_response = No` is the positive class (untimely response).

## Chronological evaluation
- Training sample rows: 498,772 (2011–2023)
- Validation sample rows: 136,636 (2024)
- Diagnostic test rows: 272,587 (2025)
- 2025 is diagnostic only because it was previously inspected.
- 2026 is reserved for independent temporal evaluation.

## Sampling correction
- Timely class (0) sample weight: 10.0
- Untimely class (1) sample weight: 1.0
- `class_weight='balanced'` was not used.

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

## Validation metrics
| Metric | Result |
|---|---:|
| records | 136636 |
| untimely_records | 363 |
| untimely_rate_percent | 0.2656693697122281 |
| threshold | 0.10200000000000001 |
| precision | 0.6238532110091743 |
| recall | 0.18732782369146006 |
| f1 | 0.288135593220339 |
| pr_auc | 0.18963514539125195 |
| roc_auc | 0.9748734204122218 |
| brier_score | 0.0024897865347005823 |

## 2025 diagnostic metrics
| Metric | Result |
|---|---:|
| records | 272587 |
| untimely_records | 1315 |
| untimely_rate_percent | 0.48241478867297416 |
| threshold | 0.10200000000000001 |
| precision | 0.10256410256410256 |
| recall | 0.018250950570342206 |
| f1 | 0.030987734021949646 |
| pr_auc | 0.08012979209006721 |
| roc_auc | 0.9623289876046008 |
| brier_score | 0.004695856638612236 |
| calibration_applied | False |

## Calibration
- No post-hoc calibration was applied.
- Brier score is reported for the uncalibrated model probabilities.
- Independent calibration should be considered only with a separate calibration dataset.

## Threshold
- Validation-selected threshold: 0.10200000
- Threshold was selected using 2024 validation data only.

## Limitations and responsible use
- Predicts historical CFPB response timeliness, not legal violations.
- CFPB complaints are observational and not representative of all consumers.
- Training sampling is corrected using inverse inclusion weights.
- Probabilities have not undergone independent post-hoc calibration.
- Company identity may contribute to memorization and temporal drift.
- Validation and test represent later periods than training.
- 2025 has previously been inspected and is diagnostic only.
- The 2026 period is reserved for independent temporal evaluation.
- Predictions should support human review, not replace it.
- Subgroup metrics are descriptive and may be unstable for small groups.

## Reproducibility
- Random seed: 42
- Preprocessing and model are stored together in the inference bundle.
- V2 artifacts are saved separately from M5 V1.