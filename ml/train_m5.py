from pathlib import Path

# ---------------------------------------------------------
# M5: LightGBM training, validation tuning and evaluation
# ---------------------------------------------------------

import json
import sys
import platform
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd
import sklearn
import lightgbm

from lightgbm import LGBMClassifier, early_stopping, log_evaluation
from sklearn.metrics import (
    average_precision_score,
    roc_auc_score,
    precision_score,
    recall_score,
    f1_score,
    brier_score_loss,
    confusion_matrix,
)
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ml.features import prepare_features, prepare_target
from ml.preprocessing import build_preprocessor

SAMPLE_PATH = ROOT / "data/processed/m4/m4_sample.parquet"
MODEL_DIR = ROOT / "artifacts/models"
OUTPUT_DIR = ROOT / "artifacts/ml"
DOC_DIR = ROOT / "docs/ml"

TRAIN_END = "2023-12-31"
VAL_START = "2024-01-01"
VAL_END = "2024-12-31"
TEST_START = "2025-01-01"
TEST_END = "2025-12-31"

SEED = 42
MODEL_PATH = MODEL_DIR / "lexaudit_m5_lightgbm.joblib"
CALIBRATOR_PATH = MODEL_DIR / "lexaudit_m5_calibrator.joblib"
METADATA_PATH = MODEL_DIR / "lexaudit_m5_metadata.json"

def metric_set(y, probabilities, threshold=0.5):
    predictions = (probabilities >= threshold).astype("int8")
    return {
        "records": int(len(y)),
        "untimely_records": int(np.sum(y)),
        "untimely_rate_percent": float(np.mean(y) * 100),
        "threshold": float(threshold),
        "precision": float(precision_score(y, predictions, zero_division=0)),
        "recall": float(recall_score(y, predictions, zero_division=0)),
        "f1": float(f1_score(y, predictions, zero_division=0)),
        "pr_auc": float(average_precision_score(y, probabilities)),
        "roc_auc": float(roc_auc_score(y, probabilities)),
        "brier_score": float(brier_score_loss(y, probabilities)),
        "confusion_matrix": confusion_matrix(y, predictions).tolist(),
    }

def choose_threshold(y, probabilities):
    # Maximize validation F1. Test data is never used here.
    thresholds = np.unique(
        np.concatenate([
            np.linspace(0.01, 0.99, 99),
            np.array([0.5])
        ])
    )
    rows = []
    for threshold in thresholds:
        pred = (probabilities >= threshold).astype("int8")
        rows.append((
            float(f1_score(y, pred, zero_division=0)),
            float(recall_score(y, pred, zero_division=0)),
            float(threshold)
        ))
    return max(rows, key=lambda x: (x[0], x[1]))

def subgroup_metrics(test_df, y_test, probabilities, threshold):
    rows = []
    predictions = probabilities >= threshold

    # Product-level comparison, with minimum subgroup support.
    product_values = test_df["product"].fillna("Unknown").astype(str)

    for product in sorted(product_values.unique()):
        mask = (product_values == product).to_numpy()
        if int(mask.sum()) < 100:
            continue

        actual = y_test.to_numpy()[mask]
        predicted = predictions[mask]
        probs = probabilities[mask]

        if len(np.unique(actual)) < 2:
            pr_auc = None
        else:
            pr_auc = float(average_precision_score(actual, probs))

        rows.append({
            "product": product,
            "records": int(mask.sum()),
            "untimely_records": int(actual.sum()),
            "untimely_rate_percent": float(actual.mean() * 100),
            "precision": float(precision_score(actual, predicted, zero_division=0)),
            "recall": float(recall_score(actual, predicted, zero_division=0)),
            "f1": float(f1_score(actual, predicted, zero_division=0)),
            "pr_auc": pr_auc,
        })

    return rows

def main():
    for folder in (MODEL_DIR, OUTPUT_DIR, DOC_DIR):
        folder.mkdir(parents=True, exist_ok=True)

    if not SAMPLE_PATH.exists():
        raise FileNotFoundError(f"Verified M4 sample not found: {SAMPLE_PATH}")

    print("========== M5 LIGHTGBM TRAINING ==========")
    print("Loading verified M4 sample...")
    df = pd.read_parquet(SAMPLE_PATH)
    df["date_received"] = pd.to_datetime(df["date_received"], errors="coerce")
    df = df.dropna(subset=["date_received", "timely_response"])

    train_df = df[df["date_received"] <= TRAIN_END].copy()
    val_df = df[df["date_received"].between(VAL_START, VAL_END)].copy()
    test_df = df[df["date_received"].between(TEST_START, TEST_END)].copy()

    if min(len(train_df), len(val_df), len(test_df)) == 0:
        raise ValueError("One or more chronological partitions are empty.")

    X_train = prepare_features(train_df)
    y_train = prepare_target(train_df)
    X_val = prepare_features(val_df)
    y_val = prepare_target(val_df)
    X_test = prepare_features(test_df)
    y_test = prepare_target(test_df)

    print("Train:", len(X_train), "Validation:", len(X_val), "Test:", len(X_test))
    print("Train positives:", int(y_train.sum()))
    print("Validation positives:", int(y_val.sum()))
    print("Test positives:", int(y_test.sum()))

    print("\nFitting shared M4 preprocessing...")
    preprocessor = build_preprocessor()
    X_train_t = preprocessor.fit_transform(X_train)
    X_val_t = preprocessor.transform(X_val)
    X_test_t = preprocessor.transform(X_test)

    # The sample contains all positive training examples and 10% of
    # the negative training examples. Keep the sampling design explicit.
    # Class weighting is used for ranking; probabilities are assessed
    # and potentially calibrated on the natural-prevalence validation set.

    candidates = [
        {"num_leaves": 15, "learning_rate": 0.05, "max_depth": -1},
        {"num_leaves": 31, "learning_rate": 0.05, "max_depth": -1},
        {"num_leaves": 31, "learning_rate": 0.03, "max_depth": 10},
    ]

    trials = []
    best_model = None
    best_score = -1.0
    best_params = None

    for index, params in enumerate(candidates, start=1):
        print(f"\nTraining LightGBM candidate {index}/{len(candidates)}: {params}")

        model = LGBMClassifier(
            objective="binary",
            n_estimators=1000,
            **params,
            class_weight="balanced",
            min_child_samples=100,
            subsample=0.8,
            subsample_freq=1,
            colsample_bytree=0.8,
            reg_lambda=1.0,
            random_state=SEED,
            n_jobs=-1,
            verbosity=-1,
        )

        model.fit(
            X_train_t,
            y_train,
            eval_set=[(X_val_t, y_val)],
            eval_metric="average_precision",
            callbacks=[
                early_stopping(stopping_rounds=60, verbose=False),
                log_evaluation(period=100),
            ],
        )

        val_prob = model.predict_proba(X_val_t)[:, 1]
        score = float(average_precision_score(y_val, val_prob))

        trial = {
            "candidate": index,
            "parameters": params,
            "best_iteration": int(model.best_iteration_ or model.n_estimators),
            "validation_pr_auc": score,
        }
        trials.append(trial)
        print("Validation PR-AUC:", round(score, 6))
        print("Best iteration:", trial["best_iteration"])

        if score > best_score:
            best_score = score
            best_model = model
            best_params = params

    if best_model is None:
        raise RuntimeError("No LightGBM candidate completed successfully.")

    print("\nSelected model:", best_params)
    print("Best validation PR-AUC:", best_score)

    # Validation-only calibration assessment.
    raw_val_prob = best_model.predict_proba(X_val_t)[:, 1]
    raw_val_brier = float(brier_score_loss(y_val, raw_val_prob))

    # Platt/sigmoid calibration on the held-out validation predictions.
    # The calibrator is a separate mapping and does not refit LightGBM.
    eps = 1e-7
    val_logits = np.log(
        np.clip(raw_val_prob, eps, 1 - eps) /
        (1 - np.clip(raw_val_prob, eps, 1 - eps))
    ).reshape(-1, 1)

    calibrator = LogisticRegression(
        solver="lbfgs",
        max_iter=1000,
        random_state=SEED
    )
    calibrator.fit(val_logits, y_val)

    calibrated_val_prob = calibrator.predict_proba(val_logits)[:, 1]
    calibrated_val_brier = float(
        brier_score_loss(y_val, calibrated_val_prob)
    )

    use_calibration = calibrated_val_brier < raw_val_brier
    print("\nValidation raw Brier:", raw_val_brier)
    print("Validation calibrated Brier:", calibrated_val_brier)
    print("Sigmoid calibration selected:", use_calibration)

    if use_calibration:
        joblib.dump(calibrator, CALIBRATOR_PATH)
        selected_val_prob = calibrated_val_prob
    else:
        if CALIBRATOR_PATH.exists():
            CALIBRATOR_PATH.unlink()
        selected_val_prob = raw_val_prob

    selected_threshold = choose_threshold(y_val, selected_val_prob)
    threshold = selected_threshold[2]

    print("\nValidation-selected threshold:", threshold)
    print("Validation F1:", selected_threshold[0])
    print("Validation recall:", selected_threshold[1])

    # Final test evaluation: one evaluation after all choices are fixed.
    raw_test_prob = best_model.predict_proba(X_test_t)[:, 1]

    if use_calibration:
        test_logits = np.log(
            np.clip(raw_test_prob, eps, 1 - eps) /
            (1 - np.clip(raw_test_prob, eps, 1 - eps))
        ).reshape(-1, 1)
        test_prob = calibrator.predict_proba(test_logits)[:, 1]
    else:
        test_prob = raw_test_prob

    test_metrics = metric_set(y_test, test_prob, threshold)
    test_metrics["raw_probability_brier"] = float(
        brier_score_loss(y_test, raw_test_prob)
    )
    test_metrics["calibrated"] = bool(use_calibration)

    # Save the trained estimator and preprocessing as one inference bundle.
    bundle = {
        "preprocessor": preprocessor,
        "model": best_model,
        "calibrator": calibrator if use_calibration else None,
        "threshold": threshold,
        "feature_columns": list(X_train.columns),
        "target_positive_class": "No (untimely response)",
    }
    joblib.dump(bundle, MODEL_PATH)

    # Load M4 results for a fair same-split baseline comparison.
    baseline_comparison_path = OUTPUT_DIR / "m4_baseline_comparison.json"
    if not baseline_comparison_path.exists():
        raise FileNotFoundError("M4 baseline comparison JSON is missing.")

    with open(baseline_comparison_path, encoding="utf-8") as f:
        m4_baselines = json.load(f)

    comparison = {
        "M4_baselines": m4_baselines,
        "M5_LightGBM": {
            "selected_parameters": best_params,
            "validation_pr_auc": best_score,
            "validation_raw_brier": raw_val_brier,
            "validation_calibrated_brier": calibrated_val_brier,
            "calibration_used": bool(use_calibration),
            "validation_selected_threshold": threshold,
            "test": test_metrics,
        },
    }

    with open(OUTPUT_DIR / "m5_model_comparison.json", "w", encoding="utf-8") as f:
        json.dump(comparison, f, indent=2)

    with open(OUTPUT_DIR / "m5_tuning_trials.json", "w", encoding="utf-8") as f:
        json.dump(trials, f, indent=2)

    subgroup = subgroup_metrics(test_df, y_test, test_prob, threshold)
    with open(OUTPUT_DIR / "m5_product_subgroups.json", "w", encoding="utf-8") as f:
        json.dump(subgroup, f, indent=2)

    metadata = {
        "model_name": "LexAudit-BFSI M5 LightGBM",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "target": "timely_response = No (untimely response), positive class 1",
        "prediction_time": "Complaint receipt; uses M4-approved fields only",
        "features": list(X_train.columns),
        "excluded_fields": [
            "date_sent_to_company", "company_response_to_consumer",
            "company_public_response", "timely_response",
            "complaint_id", "zip_code", "tags"
        ],
        "sample_path": "data/processed/m4/m4_sample.parquet",
        "sample_rows": int(len(df)),
        "train_rows": int(len(train_df)),
        "validation_rows": int(len(val_df)),
        "test_rows": int(len(test_df)),
        "train_period": ["2011-12-01", TRAIN_END],
        "validation_period": [VAL_START, VAL_END],
        "test_period": [TEST_START, TEST_END],
        "2026_holdout_used": False,
        "sampling": {
            "training": "All untimely records and deterministic 10% of timely records",
            "validation": "5% deterministic sample from each class, natural class prevalence",
            "test": "5% deterministic sample from each class, natural class prevalence"
        },
        "selected_parameters": best_params,
        "best_iteration": int(best_model.best_iteration_ or best_model.n_estimators),
        "threshold": threshold,
        "calibration_used": bool(use_calibration),
        "metrics": test_metrics,
        "versions": {
            "python": platform.python_version(),
            "pandas": pd.__version__,
            "scikit_learn": sklearn.__version__,
            "lightgbm": lightgbm.__version__,
        },
        "limitations": [
            "Predicts historical CFPB response timeliness, not legal violations.",
            "CFPB complaints are observational and not representative of all consumers.",
            "The training sample is class-enriched; probability calibration is assessed on validation data.",
            "Company identity may contribute to memorization and temporal drift.",
            "Validation and test represent later time periods than training.",
            "The 2026 period was not used in this milestone."
        ]
    }

    with open(METADATA_PATH, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    # Model card generated from actual run outputs.
    card = [
        "# LexAudit-BFSI — M5 LightGBM Model Card",
        "",
        "## Intended use",
        "Historical risk stratification of CFPB complaint response timeliness.",
        "This model does not determine legal violations or regulatory non-compliance.",
        "",
        "## Target",
        "`timely_response = No` is the positive class (untimely response).",
        "",
        "## Data and chronological evaluation",
        f"- Training sample rows: {len(train_df):,} (2011–2023)",
        f"- Validation sample rows: {len(val_df):,} (2024)",
        f"- Test sample rows: {len(test_df):,} (2025)",
        "- 2026 was not used.",
        "",
        "## Features",
        ", ".join(X_train.columns),
        "",
        "## Selected parameters",
        "```json",
        json.dumps(best_params, indent=2),
        "```",
        "",
        "## Test metrics",
        "| Metric | Result |",
        "|---|---:|",
        *[
            f"| {key} | {value} |"
            for key, value in test_metrics.items()
            if isinstance(value, (int, float))
        ],
        "",
        "## Calibration",
        f"- Raw validation Brier score: {raw_val_brier:.8f}",
        f"- Calibrated validation Brier score: {calibrated_val_brier:.8f}",
        f"- Sigmoid calibration used: {use_calibration}",
        "",
        "## Threshold",
        f"- Validation-selected threshold: {threshold:.8f}",
        "- Threshold was selected using validation data only.",
        "",
        "## Limitations and responsible use",
        *[f"- {item}" for item in metadata["limitations"]],
        "- Predictions should support human review, not replace it.",
        "- Subgroup metrics are descriptive and may be unstable for small groups.",
        "",
        "## Reproducibility",
        f"- Random seed: {SEED}",
        "- Model and preprocessing are stored together in the inference bundle.",
        "- Metadata and tuning trials are saved under artifacts/ml and artifacts/models.",
    ]

    (DOC_DIR / "m5_model_card.md").write_text(
        "\n".join(card), encoding="utf-8"
    )

    print("\n========== M5 TEST RESULTS ==========")
    print(json.dumps(test_metrics, indent=2))
    print("\nModel:", MODEL_PATH)
    print("Metadata:", METADATA_PATH)
    print("Comparison:", OUTPUT_DIR / "m5_model_comparison.json")
    print("Subgroups:", OUTPUT_DIR / "m5_product_subgroups.json")
    print("Model card:", DOC_DIR / "m5_model_card.md")
    print("\nM5 training and evaluation completed.")

if __name__ == "__main__":
    main()
