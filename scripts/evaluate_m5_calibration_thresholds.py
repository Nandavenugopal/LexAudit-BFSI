"""Evaluate M5 V2 threshold trade-offs, chronological calibration, and single-row TreeSHAP latency.

Does NOT overwrite the existing M5 V2 model artifact.
"""

from pathlib import Path
import json
import time

import joblib
import numpy as np
import pandas as pd
import shap
from scipy import sparse
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

from ml.features import prepare_features, prepare_target

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "artifacts/models/lexaudit_m5_lightgbm_v2.joblib"
SAMPLE_PATH = ROOT / "data/processed/m4/m4_sample.parquet"
HOLDOUT_2026_PATH = ROOT / "data/processed/cfpb_full.parquet"
OUT_JSON = ROOT / "artifacts/ml/m5_calibration_threshold_study.json"
OUT_MD = ROOT / "docs/ml/m5_calibration_threshold_study.md"


def eval_at_threshold(y_true: np.ndarray, probs: np.ndarray, threshold: float) -> dict:
    preds = (probs >= threshold).astype("int8")
    return {
        "threshold": round(float(threshold), 4),
        "precision": round(float(precision_score(y_true, preds, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, preds, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, preds, zero_division=0)), 4),
        "flagged_rate_percent": round(float(preds.mean() * 100), 3),
    }


def main():
    bundle = joblib.load(MODEL_PATH)
    model = bundle["model"]
    preprocessor = bundle["preprocessor"]
    default_threshold = float(bundle["threshold"])

    df = pd.read_parquet(SAMPLE_PATH)
    df["date_received"] = pd.to_datetime(df["date_received"], errors="coerce")
    df = df.dropna(subset=["date_received", "timely_response"]).copy()

    val_df = df[df["date_received"].between("2024-01-01", "2024-12-31")].copy()
    val_h1 = val_df[val_df["date_received"] <= "2024-06-30"].copy()
    val_h2 = val_df[val_df["date_received"] >= "2024-07-01"].copy()

    X_val = prepare_features(val_df)
    y_val = prepare_target(val_df).to_numpy()
    p_val = model.predict_proba(preprocessor.transform(X_val))[:, 1]

    X_h1 = prepare_features(val_h1)
    y_h1 = prepare_target(val_h1).to_numpy()
    p_h1 = model.predict_proba(preprocessor.transform(X_h1))[:, 1]

    X_h2 = prepare_features(val_h2)
    y_h2 = prepare_target(val_h2).to_numpy()
    p_h2 = model.predict_proba(preprocessor.transform(X_h2))[:, 1]

    thresholds = [default_threshold, 0.05, 0.03, 0.02, 0.015, 0.01]
    val_sweep = [eval_at_threshold(y_val, p_val, t) for t in thresholds]

    # Chronological calibration study: fit on 2024 H1, evaluate on 2024 H2
    eps = 1e-7
    logits_h1 = np.log(np.clip(p_h1, eps, 1 - eps) / (1 - np.clip(p_h1, eps, 1 - eps))).reshape(-1, 1)
    logits_h2 = np.log(np.clip(p_h2, eps, 1 - eps) / (1 - np.clip(p_h2, eps, 1 - eps))).reshape(-1, 1)

    platt = LogisticRegression(random_state=42)
    platt.fit(logits_h1, y_h1)
    p_h2_platt = platt.predict_proba(logits_h2)[:, 1]

    iso = IsotonicRegression(out_of_bounds="clip")
    iso.fit(p_h1, y_h1)
    p_h2_iso = iso.predict(p_h2)

    calibration_study = {
        "h1_rows": int(len(val_h1)),
        "h2_rows": int(len(val_h2)),
        "uncalibrated_h2": {
            "brier": round(float(brier_score_loss(y_h2, p_h2)), 6),
            "pr_auc": round(float(average_precision_score(y_h2, p_h2)), 6),
            "roc_auc": round(float(roc_auc_score(y_h2, p_h2)), 6),
        },
        "platt_h2": {
            "brier": round(float(brier_score_loss(y_h2, p_h2_platt)), 6),
            "pr_auc": round(float(average_precision_score(y_h2, p_h2_platt)), 6),
            "roc_auc": round(float(roc_auc_score(y_h2, p_h2_platt)), 6),
        },
        "isotonic_h2": {
            "brier": round(float(brier_score_loss(y_h2, p_h2_iso)), 6),
            "pr_auc": round(float(average_precision_score(y_h2, p_h2_iso)), 6),
            "roc_auc": round(float(roc_auc_score(y_h2, p_h2_iso)), 6),
        },
    }

    # Check single-row TreeSHAP latency
    sample_row = X_val.iloc[[0]]
    t0 = time.perf_counter()
    explainer = shap.TreeExplainer(model, feature_perturbation="tree_path_dependent", model_output="raw")
    init_ms = (time.perf_counter() - t0) * 1000

    transformed_row = preprocessor.transform(sample_row)
    if sparse.issparse(transformed_row):
        transformed_row = transformed_row.toarray()
    t1 = time.perf_counter()
    _ = explainer.shap_values(transformed_row, check_additivity=False)
    shap_ms = (time.perf_counter() - t1) * 1000

    # Check 2026 sample if parquet exists
    holdout_sweep = []
    holdout_source = None
    if HOLDOUT_2026_PATH.is_file():
        import duckdb
        con = duckdb.connect()
        p_str = str(HOLDOUT_2026_PATH).replace("\\", "/").replace("'", "''")
        h26 = con.execute(
            f"""
            SELECT date_received, product, sub_product, issue, sub_issue, company, state, submitted_via, timely_response
            FROM read_parquet('{p_str}')
            WHERE CAST(date_received AS DATE) >= DATE '2026-01-01'
              AND timely_response IN ('Yes', 'No')
            USING SAMPLE 200000 ROWS (reservoir, 42)
            """
        ).fetchdf()
        con.close()
        if not h26.empty:
            holdout_source = f"200,000-row deterministic sample of 2026 records from {HOLDOUT_2026_PATH.name}"
            X_26 = prepare_features(h26)
            y_26 = prepare_target(h26).to_numpy()
            p_26 = model.predict_proba(preprocessor.transform(X_26))[:, 1]
            holdout_sweep = [eval_at_threshold(y_26, p_26, t) for t in thresholds]

    result = {
        "model_version": bundle.get("model_version"),
        "default_threshold": default_threshold,
        "validation_2024_threshold_sweep": val_sweep,
        "holdout_2026_sample_source": holdout_source,
        "holdout_2026_threshold_sweep": holdout_sweep,
        "chronological_calibration_2024_h1_to_h2": calibration_study,
        "treeshap_latency_ms": {
            "explainer_init_ms": round(init_ms, 2),
            "single_row_ms": round(shap_ms, 2),
        },
    }

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(result, indent=2), encoding="utf-8")

    lines = [
        "# M5 V2 — Threshold Trade-off, Calibration & TreeSHAP Study",
        "",
        "- Model artifact preserved untouched: `artifacts/models/lexaudit_m5_lightgbm_v2.joblib`",
        f"- Default validation F1 threshold: `{default_threshold}`",
        "",
        "## 2024 Validation Threshold Sweep",
        "",
        "| Threshold | Precision | Recall | F1 | Flagged % |",
        "|---:|---:|---:|---:|---:|",
    ]
    for r in val_sweep:
        lines.append(f"| {r['threshold']} | {r['precision']} | {r['recall']} | {r['f1']} | {r['flagged_rate_percent']}% |")

    if holdout_sweep:
        lines += [
            "",
            f"## 2026 Holdout Threshold Sweep ({holdout_source})",
            "",
            "| Threshold | Precision | Recall | F1 | Flagged % |",
            "|---:|---:|---:|---:|---:|",
        ]
        for r in holdout_sweep:
            lines.append(f"| {r['threshold']} | {r['precision']} | {r['recall']} | {r['f1']} | {r['flagged_rate_percent']}% |")

    lines += [
        "",
        "## Chronological Calibration (2024 H1 Fit -> 2024 H2 Eval)",
        "",
        f"- H1 fit rows: {calibration_study['h1_rows']:,} | H2 eval rows: {calibration_study['h2_rows']:,}",
        "",
        "| Variant | Brier Score | PR-AUC | ROC-AUC |",
        "|---|---:|---:|---:|",
        f"| Uncalibrated M5_V2 | {calibration_study['uncalibrated_h2']['brier']} | {calibration_study['uncalibrated_h2']['pr_auc']} | {calibration_study['uncalibrated_h2']['roc_auc']} |",
        f"| Platt Scaling | {calibration_study['platt_h2']['brier']} | {calibration_study['platt_h2']['pr_auc']} | {calibration_study['platt_h2']['roc_auc']} |",
        f"| Isotonic Regression | {calibration_study['isotonic_h2']['brier']} | {calibration_study['isotonic_h2']['pr_auc']} | {calibration_study['isotonic_h2']['roc_auc']} |",
        "",
        "## Single-Row TreeSHAP Latency",
        "",
        f"- `TreeExplainer` init (cached once): `{result['treeshap_latency_ms']['explainer_init_ms']} ms`",
        f"- Single-row explanation: `{result['treeshap_latency_ms']['single_row_ms']} ms`",
        "",
    ]
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
