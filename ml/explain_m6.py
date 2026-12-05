from pathlib import Path
import json
import warnings

import duckdb
import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap
from scipy import sparse

from ml.features import prepare_features, prepare_target

warnings.filterwarnings("ignore", category=UserWarning)

ROOT = Path.cwd()
MODEL_PATH = ROOT / "artifacts/models/lexaudit_m5_lightgbm_v2.joblib"
SAMPLE_PATH = ROOT / "data/processed/m4/m4_sample.parquet"
OUT = ROOT / "artifacts/ml/m6"
DOCS = ROOT / "docs/ml"

SAMPLE_SIZE = 1000
INDIVIDUAL_COUNT = 20
RANDOM_SEED = 42

def main():
    print("=" * 65)
    print("LEXAUDIT-BFSI — M6 SHAP EXPLAINABILITY")
    print("=" * 65)

    if not MODEL_PATH.exists():
        raise FileNotFoundError(MODEL_PATH)

    if not SAMPLE_PATH.exists():
        raise FileNotFoundError(SAMPLE_PATH)

    OUT.mkdir(parents=True, exist_ok=True)
    DOCS.mkdir(parents=True, exist_ok=True)

    print("\nLoading saved M5 V2 model...")
    bundle = joblib.load(MODEL_PATH)

    model = bundle["model"]
    preprocessor = bundle["preprocessor"]
    threshold = float(bundle["threshold"])

    print("Model version:", bundle.get("model_version"))
    print("Threshold:", threshold)
    print("Calibration applied:", bundle.get("calibration_applied"))

    print("\nLoading 2025 diagnostic sample...")
    con = duckdb.connect()

    sample_path = str(SAMPLE_PATH).replace("\\", "/").replace("'", "''")

    query = f"""
        SELECT *
        FROM read_parquet('{sample_path}')
        WHERE CAST(date_received AS DATE)
            BETWEEN DATE '2025-01-01' AND DATE '2025-12-31'
          AND timely_response IN ('Yes', 'No')
        ORDER BY hash(complaint_id)
        LIMIT {SAMPLE_SIZE}
    """

    frame = con.execute(query).fetchdf()
    con.close()

    if frame.empty:
        raise RuntimeError(
            "No 2025 records found in the M4 sample. "
            "Check the sample's date coverage and schema."
        )

    print("Sample rows:", len(frame))
    print("Date range:", frame["date_received"].min(), "to",
          frame["date_received"].max())

    X = prepare_features(frame)
    y = prepare_target(frame).to_numpy()

    print("\nApplying saved preprocessing...")
    transformed = preprocessor.transform(X)

    if sparse.issparse(transformed):
        X_dense = transformed.toarray()
    else:
        X_dense = np.asarray(transformed)

    feature_names = list(preprocessor.get_feature_names_out())

    if X_dense.shape[1] != len(feature_names):
        raise RuntimeError("Transformed feature names do not match matrix.")

    print("Transformed matrix:", X_dense.shape)

    print("\nCreating SHAP TreeExplainer...")
    explainer = shap.TreeExplainer(
        model,
        feature_perturbation="tree_path_dependent",
        model_output="raw",
    )

    print("Calculating SHAP values...")
    raw_values = explainer.shap_values(
        X_dense,
        check_additivity=False,
    )

    if isinstance(raw_values, list):
        values = np.asarray(raw_values[1])
    else:
        values = np.asarray(raw_values)

        if values.ndim == 3:
            values = values[:, :, 1]

    if values.shape != X_dense.shape:
        raise RuntimeError(
            f"Unexpected SHAP shape {values.shape}; "
            f"expected {X_dense.shape}"
        )

    print("SHAP matrix:", values.shape)

    print("\n========== GLOBAL FEATURE IMPORTANCE ==========")

    encoded_importance = pd.DataFrame({
        "encoded_feature": feature_names,
        "mean_absolute_shap": np.mean(np.abs(values), axis=0),
        "mean_shap": np.mean(values, axis=0),
    }).sort_values("mean_absolute_shap", ascending=False)

    encoded_importance.to_csv(
        OUT / "encoded_feature_importance.csv",
        index=False,
    )

    original_features = [
        "product", "sub_product", "issue", "sub_issue",
        "company", "state", "submitted_via",
        "received_year", "received_month",
    ]

    def original_feature(encoded_name):
        for name in original_features:
            if encoded_name.startswith(f"categorical__{name}_"):
                return name
            if encoded_name == f"numeric__{name}":
                return name
        return "other"

    encoded_importance["original_feature"] = (
        encoded_importance["encoded_feature"].map(original_feature)
    )

    grouped = (
        encoded_importance.groupby("original_feature", as_index=False)
        .agg(
            mean_absolute_shap=("mean_absolute_shap", "sum"),
            encoded_feature_count=("encoded_feature", "count"),
        )
        .sort_values("mean_absolute_shap", ascending=False)
    )

    grouped.to_csv(
        OUT / "grouped_feature_importance.csv",
        index=False,
    )

    print(grouped.to_string(index=False))

    print("\nGenerating SHAP plots...")

    plt.figure()
    shap.summary_plot(
        values,
        X_dense,
        feature_names=feature_names,
        max_display=20,
        show=False,
    )
    plt.tight_layout()
    plt.savefig(
        OUT / "shap_summary.png",
        dpi=180,
        bbox_inches="tight",
    )
    plt.close()

    plt.figure()
    shap.summary_plot(
        values,
        X_dense,
        feature_names=feature_names,
        plot_type="bar",
        max_display=20,
        show=False,
    )
    plt.tight_layout()
    plt.savefig(
        OUT / "shap_global_bar.png",
        dpi=180,
        bbox_inches="tight",
    )
    plt.close()

    print("\n========== INDIVIDUAL EXPLANATIONS ==========")

    probabilities = model.predict_proba(transformed)[:, 1]
    predicted = (probabilities >= threshold).astype(int)

    individual_rows = []

    for i in range(min(INDIVIDUAL_COUNT, len(frame))):
        contributions = values[i]

        positive_indices = np.argsort(contributions)[::-1][:5]
        negative_indices = np.argsort(contributions)[:5]

        increasing = [
            {
                "feature": feature_names[j],
                "shap_value": round(float(contributions[j]), 7),
            }
            for j in positive_indices
            if contributions[j] > 0
        ]

        decreasing = [
            {
                "feature": feature_names[j],
                "shap_value": round(float(contributions[j]), 7),
            }
            for j in negative_indices
            if contributions[j] < 0
        ]

        individual_rows.append({
            "complaint_id": str(frame.iloc[i].get("complaint_id", "")),
            "date_received": str(frame.iloc[i]["date_received"]),
            "actual_outcome": str(frame.iloc[i]["timely_response"]),
            "actual_untimely": int(y[i]),
            "predicted_probability": float(probabilities[i]),
            "threshold": threshold,
            "predicted_untimely": int(predicted[i]),
            "top_risk_increasing_factors": json.dumps(increasing),
            "top_risk_decreasing_factors": json.dumps(decreasing),
        })

    individual_df = pd.DataFrame(individual_rows)
    individual_df.to_csv(
        OUT / "individual_complaint_explanations.csv",
        index=False,
    )

    print(individual_df[
        [
            "complaint_id",
            "actual_outcome",
            "predicted_probability",
            "predicted_untimely",
        ]
    ].head(10).to_string(index=False))

    print("\n========== M6 REPORT ==========")

    report = f"""# M6 — SHAP Explainability Report

## Model

- Model: LexAudit-BFSI M5 LightGBM V2
- Model version: {bundle.get("model_version")}
- Saved decision threshold: {threshold}
- Calibration applied: {bundle.get("calibration_applied")}
- Model retrained: No

## Explanation sample

- Source: Existing M4 sample Parquet
- Period: 2025 diagnostic records
- Records explained: {len(frame)}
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
"""

    (DOCS / "m6_shap_explainability.md").write_text(
        report,
        encoding="utf-8",
    )

    metadata = {
        "milestone": "M6",
        "model": "M5_V2",
        "sample_period": "2025",
        "sample_records": len(frame),
        "threshold": threshold,
        "training_performed": False,
        "holdout_2026_used": False,
        "calibration_applied": bundle.get("calibration_applied"),
        "shap_version": shap.__version__,
        "explanation_output": "raw model contributions",
        "limitations": [
            "SHAP values explain model behavior, not causation.",
            "The model predicts historical response timeliness, not violations.",
            "2025 data is diagnostic, not an untouched holdout.",
        ],
    }

    (OUT / "m6_metadata.json").write_text(
        json.dumps(metadata, indent=2),
        encoding="utf-8",
    )

    print("\n========== GENERATED FILES ==========")

    for p in sorted(OUT.iterdir()):
        if p.is_file():
            print(p.name, f"({p.stat().st_size:,} bytes)")

    print("\nReport:", DOCS / "m6_shap_explainability.md")
    print("\nM6 SHAP explainability completed.")


if __name__ == "__main__":
    main()
