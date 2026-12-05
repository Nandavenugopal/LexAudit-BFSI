# M5 V2 — Threshold Trade-off, Calibration & TreeSHAP Study

- Model artifact preserved untouched: `artifacts/models/lexaudit_m5_lightgbm_v2.joblib`
- Default validation F1 threshold: `0.10200000000000001`

## 2024 Validation Threshold Sweep

| Threshold | Precision | Recall | F1 | Flagged % |
|---:|---:|---:|---:|---:|
| 0.102 | 0.6239 | 0.1873 | 0.2881 | 0.08% |
| 0.05 | 0.1094 | 0.3361 | 0.1651 | 0.816% |
| 0.03 | 0.0524 | 0.6887 | 0.0975 | 3.489% |
| 0.02 | 0.0393 | 0.9229 | 0.0754 | 6.234% |
| 0.015 | 0.039 | 0.9256 | 0.0748 | 6.312% |
| 0.01 | 0.0383 | 0.9311 | 0.0736 | 6.461% |

## Chronological Calibration (2024 H1 Fit -> 2024 H2 Eval)

- H1 fit rows: 54,458 | H2 eval rows: 82,178

| Variant | Brier Score | PR-AUC | ROC-AUC |
|---|---:|---:|---:|
| Uncalibrated M5_V2 | 0.002124 | 0.134305 | 0.975572 |
| Platt Scaling | 0.002156 | 0.134305 | 0.975572 |
| Isotonic Regression | 0.002126 | 0.102043 | 0.968384 |

## Single-Row TreeSHAP Latency

- `TreeExplainer` init (cached once): `368.66 ms`
- Single-row explanation: `121.47 ms`
