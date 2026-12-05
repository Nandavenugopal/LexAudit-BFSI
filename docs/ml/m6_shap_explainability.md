# M6 — SHAP Explainability Report

## Model

- Model: LexAudit-BFSI M5 LightGBM V2
- Model version: M5_V2
- Saved decision threshold: 0.10200000000000001
- Calibration applied: False
- Model retrained: No

## Explanation sample

- Source: Existing M4 sample Parquet
- Period: 2025 diagnostic records
- Records explained: 1000
- SHAP method: TreeExplainer
- Output: Raw LightGBM model contributions

## Global importance

The global importance report ranks transformed features by mean
absolute SHAP contribution. The grouped report aggregates one-hot
encoded features into the original complaint input fields.

## Individual explanations

The individual explanation file contains the highest positive and
negative SHAP contributions for each selected complaint.

Positive SHAP values increase the model's raw output for the
untimely-response class. Negative values decrease it. These are
model contributions, not causal effects.

## Important limitations

- SHAP explains model behavior; it does not establish causation.
- The 2025 sample is diagnostic and was previously inspected.
- The 2026 holdout was not used for this explanation exercise.
- The model predicts historical CFPB response timeliness, not
  legal violations.
- Feature contributions are not legal conclusions or proof of
  regulatory non-compliance.
- Encoded category contributions should be interpreted in the
  context of the original feature and the model's training data.

## Generated artifacts

- `encoded_feature_importance.csv`
- `grouped_feature_importance.csv`
- `individual_complaint_explanations.csv`
- `shap_summary.png`
- `shap_global_bar.png`
