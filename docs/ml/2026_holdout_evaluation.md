# LexAudit-BFSI — 2026 Independent Holdout Evaluation

## Evaluation design
- Evaluation period: January 1 to December 31, 2026.
- Models were loaded from previously saved artifacts.
- No training, threshold tuning, or calibration was performed on 2026.
- Total evaluated records: 6,812,989.

## Overall model comparison

| Model | PR-AUC | ROC-AUC | Precision | Recall | F1 | Brier |
|---|---:|---:|---:|---:|---:|---:|
| M4 Logistic Regression | 0.080957 | 0.957111 | 0.079862 | 0.462538 | 0.136206 | 0.013158 |
| M5 V2 LightGBM | 0.087813 | 0.970609 | 0.154470 | 0.024212 | 0.041863 | 0.003860 |
| Dummy Baseline | 0.004043 | 0.500000 | 0.000000 | 0.000000 | 0.000000 | 0.004096 |

## Thresholds

- M4 Logistic Regression: 0.50000000
- M5 V2 LightGBM: 0.10200000
- Dummy Baseline: 0.50000000

## Monthly results

| Month | Model | PR-AUC | Precision | Recall | F1 |
|---|---|---:|---:|---:|---:|
| 2026-01 | M4 Logistic Regression | 0.075296 | 0.070770 | 0.389148 | 0.119761 |
| 2026-01 | M5 V2 LightGBM | 0.067785 | 0.103145 | 0.029465 | 0.045836 |
| 2026-01 | Dummy Baseline | 0.005142 | 0.000000 | 0.000000 | 0.000000 |
| 2026-02 | M4 Logistic Regression | 0.071722 | 0.074435 | 0.429814 | 0.126895 |
| 2026-02 | M5 V2 LightGBM | 0.071630 | 0.088889 | 0.011594 | 0.020513 |
| 2026-02 | Dummy Baseline | 0.004858 | 0.000000 | 0.000000 | 0.000000 |
| 2026-03 | M4 Logistic Regression | 0.078873 | 0.080138 | 0.457782 | 0.136398 |
| 2026-03 | M5 V2 LightGBM | 0.085196 | 0.133838 | 0.017972 | 0.031689 |
| 2026-03 | Dummy Baseline | 0.004795 | 0.000000 | 0.000000 | 0.000000 |
| 2026-04 | M4 Logistic Regression | 0.097679 | 0.098123 | 0.459717 | 0.161727 |
| 2026-04 | M5 V2 LightGBM | 0.119242 | 0.184382 | 0.026138 | 0.045785 |
| 2026-04 | Dummy Baseline | 0.005260 | 0.000000 | 0.000000 | 0.000000 |
| 2026-05 | M4 Logistic Regression | 0.109972 | 0.110937 | 0.523238 | 0.183061 |
| 2026-05 | M5 V2 LightGBM | 0.153408 | 0.232737 | 0.028009 | 0.050000 |
| 2026-05 | Dummy Baseline | 0.005241 | 0.000000 | 0.000000 | 0.000000 |
| 2026-06 | M4 Logistic Regression | 0.090843 | 0.092747 | 0.459400 | 0.154336 |
| 2026-06 | M5 V2 LightGBM | 0.115926 | 0.169972 | 0.018957 | 0.034110 |
| 2026-06 | Dummy Baseline | 0.005097 | 0.000000 | 0.000000 | 0.000000 |
| 2026-07 | M4 Logistic Regression | 0.081422 | 0.077164 | 0.409348 | 0.129851 |
| 2026-07 | M5 V2 LightGBM | 0.092173 | 0.188295 | 0.026204 | 0.046006 |
| 2026-07 | Dummy Baseline | 0.004214 | 0.000000 | 0.000000 | 0.000000 |
| 2026-08 | M4 Logistic Regression | 0.083785 | 0.077502 | 0.438596 | 0.131728 |
| 2026-08 | M5 V2 LightGBM | 0.095390 | 0.194842 | 0.028404 | 0.049581 |
| 2026-08 | Dummy Baseline | 0.003754 | 0.000000 | 0.000000 | 0.000000 |
| 2026-09 | M4 Logistic Regression | 0.072216 | 0.068765 | 0.434588 | 0.118742 |
| 2026-09 | M5 V2 LightGBM | 0.075852 | 0.131965 | 0.020161 | 0.034979 |
| 2026-09 | Dummy Baseline | 0.003392 | 0.000000 | 0.000000 | 0.000000 |
| 2026-10 | M4 Logistic Regression | 0.077613 | 0.067457 | 0.631239 | 0.121889 |
| 2026-10 | M5 V2 LightGBM | 0.089729 | 0.178042 | 0.035232 | 0.058824 |
| 2026-10 | Dummy Baseline | 0.002234 | 0.000000 | 0.000000 | 0.000000 |
| 2026-11 | M4 Logistic Regression | 0.061918 | 0.042895 | 0.637457 | 0.080381 |
| 2026-11 | M5 V2 LightGBM | 0.070227 | 0.112299 | 0.036082 | 0.054616 |
| 2026-11 | Dummy Baseline | 0.001017 | 0.000000 | 0.000000 | 0.000000 |

## Confusion matrices

### M4 Logistic Regression

Rows = actual [timely, untimely]; columns = predicted [timely, untimely].

```json
[
  [
    6638632,
    146809
  ],
  [
    14806,
    12742
  ]
]
```

### M5 V2 LightGBM

Rows = actual [timely, untimely]; columns = predicted [timely, untimely].

```json
[
  [
    6781790,
    3651
  ],
  [
    26881,
    667
  ]
]
```

### Dummy Baseline

Rows = actual [timely, untimely]; columns = predicted [timely, untimely].

```json
[
  [
    6785441,
    0
  ],
  [
    27548,
    0
  ]
]
```

## Limitations

- 2026 is a temporal holdout relative to the 2011-2025 training and evaluation data.
- No model training, threshold selection, or calibration was performed on 2026.
- M4 uses its previously established threshold of 0.5.
- M5 V2 uses its previously established validation threshold.
- The Dummy baseline is a prior-only reference model.
- M5 V2 probabilities have not undergone independent calibration.
- November 2026 is incomplete in the available dataset.
- Historical response timeliness is not a legal violation label.

## Output files
- `artifacts\ml\2026_holdout_evaluation.json`
- `artifacts\ml\2026_monthly_model_comparison.csv`
- `docs\ml\2026_holdout_evaluation.md`