from pathlib import Path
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ml.features import prepare_features, prepare_target
from ml.preprocessing import build_preprocessor


# ---------------------------------------------------------
# M5 V2: Sampling-corrected LightGBM
# ---------------------------------------------------------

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

MODEL_PATH = MODEL_DIR / "lexaudit_m5_lightgbm_v2.joblib"
METADATA_PATH = MODEL_DIR / "lexaudit_m5_metadata_v2.json"

COMPARISON_PATH = OUTPUT_DIR / "m5_model_comparison_v2.json"
TRIALS_PATH = OUTPUT_DIR / "m5_tuning_trials_v2.json"
SUBGROUP_PATH = OUTPUT_DIR / "m5_product_subgroups_v2.json"
MODEL_CARD_PATH = DOC_DIR / "m5_model_card_v2.md"


def metric_set(y, probabilities, threshold=0.5):
    y_array = np.asarray(y, dtype="int8")
    probabilities = np.asarray(probabilities, dtype=float)

    predictions = (probabilities >= threshold).astype("int8")

    return {
        "records": int(len(y_array)),
        "untimely_records": int(np.sum(y_array)),
        "untimely_rate_percent": float(np.mean(y_array) * 100),
        "threshold": float(threshold),
        "precision": float(
            precision_score(y_array, predictions, zero_division=0)
        ),
        "recall": float(
            recall_score(y_array, predictions, zero_division=0)
        ),
        "f1": float(
            f1_score(y_array, predictions, zero_division=0)
        ),
        "pr_auc": float(
            average_precision_score(y_array, probabilities)
        ),
        "roc_auc": float(
            roc_auc_score(y_array, probabilities)
        ),
        "brier_score": float(
            brier_score_loss(y_array, probabilities)
        ),
        "confusion_matrix": confusion_matrix(
            y_array, predictions, labels=[0, 1]
        ).tolist(),
    }


def choose_threshold(y, probabilities):
    """
    Select threshold using validation data only.
    The 2025 test data is never used for threshold selection.
    """
    y_array = np.asarray(y, dtype="int8")
    probabilities = np.asarray(probabilities, dtype=float)

    thresholds = np.unique(
        np.concatenate([
            np.linspace(0.001, 0.999, 999),
            np.array([0.5]),
        ])
    )

    rows = []

    for threshold in thresholds:
        predictions = (probabilities >= threshold).astype("int8")

        precision = precision_score(
            y_array, predictions, zero_division=0
        )
        recall = recall_score(
            y_array, predictions, zero_division=0
        )
        f1 = f1_score(
            y_array, predictions, zero_division=0
        )

        rows.append({
            "threshold": float(threshold),
            "precision": float(precision),
            "recall": float(recall),
            "f1": float(f1),
        })

    # Maximize F1; use recall as the tie-breaker.
    return max(
        rows,
        key=lambda row: (row["f1"], row["recall"])
    )


def subgroup_metrics(test_df, y_test, probabilities, threshold):
    rows = []

    product_values = (
        test_df["product"]
        .fillna("Unknown")
        .astype(str)
        .reset_index(drop=True)
    )

    actual_all = np.asarray(y_test, dtype="int8")
    probabilities = np.asarray(probabilities, dtype=float)
    predictions = probabilities >= threshold

    for product in sorted(product_values.unique()):
        mask = (product_values == product).to_numpy()

        if int(mask.sum()) < 100:
            continue

        actual = actual_all[mask]
        predicted = predictions[mask]
        probs = probabilities[mask]

        if len(np.unique(actual)) < 2:
            pr_auc = None
            roc_auc = None
        else:
            pr_auc = float(
                average_precision_score(actual, probs)
            )
            roc_auc = float(
                roc_auc_score(actual, probs)
            )

        rows.append({
            "product": product,
            "records": int(mask.sum()),
            "untimely_records": int(actual.sum()),
            "untimely_rate_percent": float(
                actual.mean() * 100
            ),
            "precision": float(
                precision_score(actual, predicted, zero_division=0)
            ),
            "recall": float(
                recall_score(actual, predicted, zero_division=0)
            ),
            "f1": float(
                f1_score(actual, predicted, zero_division=0)
            ),
            "pr_auc": pr_auc,
            "roc_auc": roc_auc,
        })

    return rows


def main():
    for folder in (MODEL_DIR, OUTPUT_DIR, DOC_DIR):
        folder.mkdir(parents=True, exist_ok=True)

    if not SAMPLE_PATH.exists():
        raise FileNotFoundError(
            f"Verified M4 sample not found: {SAMPLE_PATH}"
        )

    print("=" * 60)
    print("M5 V2 — SAMPLING-CORRECTED LIGHTGBM")
    print("=" * 60)

    print("\nLoading verified M4 sample...")
    df = pd.read_parquet(SAMPLE_PATH)

    df["date_received"] = pd.to_datetime(
        df["date_received"], errors="coerce"
    )

    df = df.dropna(
        subset=["date_received", "timely_response"]
    ).copy()

    train_df = df[
        df["date_received"] <= TRAIN_END
    ].copy()

    val_df = df[
        df["date_received"].between(VAL_START, VAL_END)
    ].copy()

    test_df = df[
        df["date_received"].between(TEST_START, TEST_END)
    ].copy()

    if min(len(train_df), len(val_df), len(test_df)) == 0:
        raise ValueError(
            "One or more chronological partitions are empty."
        )

    X_train = prepare_features(train_df)
    y_train = prepare_target(train_df)

    X_val = prepare_features(val_df)
    y_val = prepare_target(val_df)

    X_test = prepare_features(test_df)
    y_test = prepare_target(test_df)

    print("\n========== PARTITION SIZES ==========")
    print("Train:", len(X_train))
    print("Validation:", len(X_val))
    print("Test:", len(X_test))

    print("\n========== POSITIVE COUNTS ==========")
    print("Train untimely:", int(y_train.sum()))
    print("Validation untimely:", int(y_val.sum()))
    print("Test untimely:", int(y_test.sum()))

    print("\nTraining class proportions:")
    print(y_train.value_counts(normalize=True).sort_index())

    print("\nFitting shared M4 preprocessing...")
    preprocessor = build_preprocessor()

    X_train_t = preprocessor.fit_transform(X_train)
    X_val_t = preprocessor.transform(X_val)
    X_test_t = preprocessor.transform(X_test)

    # -----------------------------------------------------
    # Sampling correction
    #
    # Training sampling:
    #   Class 0 = timely: all records were not retained;
    #              only 10% were sampled.
    #   Class 1 = untimely: all records were retained.
    #
    # Inverse inclusion weights:
    #   Class 0: 1 / 0.10 = 10
    #   Class 1: 1 / 1.00 = 1
    #
    # Do not combine these weights with class_weight=balanced.
    # -----------------------------------------------------

    train_sample_weight = (
        y_train.map({0: 10.0, 1: 1.0})
        .astype(float)
    )

    if train_sample_weight.isna().any():
        raise ValueError(
            "Unable to assign sampling weights to every training row."
        )

    print("\n========== SAMPLING WEIGHTS ==========")
    print(train_sample_weight.value_counts().sort_index())

    candidates = [
        {
            "num_leaves": 15,
            "learning_rate": 0.05,
            "max_depth": -1,
        },
        {
            "num_leaves": 31,
            "learning_rate": 0.05,
            "max_depth": -1,
        },
        {
            "num_leaves": 31,
            "learning_rate": 0.03,
            "max_depth": 10,
        },
    ]

    trials = []
    best_model = None
    best_score = -1.0
    best_params = None

    # -----------------------------------------------------
    # Candidate training and validation tuning
    # -----------------------------------------------------

    for index, params in enumerate(candidates, start=1):
        print(
            f"\nTraining candidate {index}/{len(candidates)}: "
            f"{params}"
        )

        model = LGBMClassifier(
            objective="binary",
            n_estimators=1000,
            **params,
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
            sample_weight=train_sample_weight,
            eval_set=[(X_val_t, y_val)],
            eval_metric="average_precision",
            callbacks=[
                early_stopping(
                    stopping_rounds=60,
                    verbose=False,
                ),
                log_evaluation(period=100),
            ],
        )

        val_prob = model.predict_proba(X_val_t)[:, 1]

        score = float(
            average_precision_score(y_val, val_prob)
        )

        best_iteration = int(
            model.best_iteration_ or model.n_estimators
        )

        trial = {
            "candidate": index,
            "parameters": params,
            "best_iteration": best_iteration,
            "validation_pr_auc": score,
        }

        trials.append(trial)

        print("Validation PR-AUC:", round(score, 6))
        print("Best iteration:", best_iteration)

        if score > best_score:
            best_score = score
            best_model = model
            best_params = params

    if best_model is None:
        raise RuntimeError(
            "No LightGBM candidate completed successfully."
        )

    print("\n========== SELECTED MODEL ==========")
    print("Parameters:", best_params)
    print("Validation PR-AUC:", best_score)

    # -----------------------------------------------------
    # Validation evaluation
    #
    # No post-hoc calibrator is fitted on this same validation
    # set. This avoids reporting an optimistic in-sample
    # calibration result.
    # -----------------------------------------------------

    raw_val_prob = best_model.predict_proba(X_val_t)[:, 1]

    raw_val_brier = float(
        brier_score_loss(y_val, raw_val_prob)
    )

    print("\n========== VALIDATION PROBABILITY QUALITY ==========")
    print("Uncalibrated validation Brier:", raw_val_brier)
    print("Post-hoc calibration: NOT APPLIED")

    # Select operating threshold using validation only.
    threshold_result = choose_threshold(
        y_val,
        raw_val_prob,
    )

    threshold = threshold_result["threshold"]

    validation_metrics = metric_set(
        y_val,
        raw_val_prob,
        threshold,
    )

    print("\n========== VALIDATION RESULTS ==========")
    print(json.dumps(validation_metrics, indent=2))

    print("\nValidation-selected threshold:", threshold)
    print("Validation precision:", threshold_result["precision"])
    print("Validation recall:", threshold_result["recall"])
    print("Validation F1:", threshold_result["f1"])

    # -----------------------------------------------------
    # 2025 diagnostic evaluation
    #
    # IMPORTANT:
    # 2025 was already examined in M5 V1. It is retained
    # here for comparison, but is NOT a pristine independent
    # final holdout.
    #
    # Reserve 2026 for independent temporal evaluation.
    # -----------------------------------------------------

    print("\n========== 2025 DIAGNOSTIC EVALUATION ==========")

    test_prob = best_model.predict_proba(X_test_t)[:, 1]

    test_metrics = metric_set(
        y_test,
        test_prob,
        threshold,
    )

    test_metrics["evaluation_status"] = (
        "Diagnostic only: 2025 results were previously inspected."
    )

    test_metrics["calibration_applied"] = False

    print(json.dumps(test_metrics, indent=2))

    # -----------------------------------------------------
    # Save separate V2 inference bundle
    # -----------------------------------------------------

    bundle = {
        "preprocessor": preprocessor,
        "model": best_model,
        "calibrator": None,
        "threshold": threshold,
        "feature_columns": list(X_train.columns),
        "target_positive_class": "No (untimely response)",
        "model_version": "M5_V2",
        "sampling_weights": {
            "timely_class_0": 10.0,
            "untimely_class_1": 1.0,
        },
        "calibration_applied": False,
    }

    joblib.dump(bundle, MODEL_PATH)

    # -----------------------------------------------------
    # Load and compare M4 baseline results
    # -----------------------------------------------------

    baseline_comparison_path = (
        OUTPUT_DIR / "m4_baseline_comparison.json"
    )

    if not baseline_comparison_path.exists():
        raise FileNotFoundError(
            "M4 baseline comparison JSON is missing: "
            f"{baseline_comparison_path}"
        )

    with open(
        baseline_comparison_path,
        encoding="utf-8",
    ) as file:
        m4_baselines = json.load(file)

    comparison = {
        "experiment": "M5 V2 sampling-corrected LightGBM",
        "sampling_correction": {
            "timely_class_0_weight": 10.0,
            "untimely_class_1_weight": 1.0,
            "class_weight_balanced_used": False,
        },
        "calibration": {
            "applied": False,
            "reason": (
                "No independent calibration partition was available "
                "in this experiment."
            ),
        },
        "M4_baselines": m4_baselines,
        "M5_LightGBM_V2": {
            "selected_parameters": best_params,
            "best_iteration": int(
                best_model.best_iteration_ or best_model.n_estimators
            ),
            "validation_pr_auc": best_score,
            "validation_brier": raw_val_brier,
            "validation_threshold_selection": threshold_result,
            "validation_metrics": validation_metrics,
            "test_2025_diagnostic": test_metrics,
        },
        "holdout_policy": (
            "2025 is diagnostic only. Preserve 2026 for independent "
            "temporal evaluation."
        ),
    }

    with open(
        COMPARISON_PATH,
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(comparison, file, indent=2)

    with open(
        TRIALS_PATH,
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(trials, file, indent=2)

    # -----------------------------------------------------
    # Product subgroup evaluation
    # -----------------------------------------------------

    subgroup = subgroup_metrics(
        test_df,
        y_test,
        test_prob,
        threshold,
    )

    with open(
        SUBGROUP_PATH,
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(subgroup, file, indent=2)

    # -----------------------------------------------------
    # Metadata
    # -----------------------------------------------------

    metadata = {
        "model_name": "LexAudit-BFSI M5 LightGBM V2",
        "model_version": "M5_V2",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "target": (
            "timely_response = No (untimely response), "
            "positive class 1"
        ),
        "prediction_time": (
            "Complaint receipt; uses M4-approved fields only"
        ),
        "features": list(X_train.columns),
        "excluded_fields": [
            "date_sent_to_company",
            "company_response_to_consumer",
            "company_public_response",
            "timely_response",
            "complaint_id",
            "zip_code",
            "tags",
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
            "training": (
                "All untimely records and deterministic 10% "
                "of timely records"
            ),
            "training_weights": {
                "timely_class_0": 10.0,
                "untimely_class_1": 1.0,
            },
            "validation": (
                "5% deterministic sample from each class"
            ),
            "test": (
                "5% deterministic sample from each class"
            ),
        },
        "selected_parameters": best_params,
        "best_iteration": int(
            best_model.best_iteration_ or best_model.n_estimators
        ),
        "threshold": threshold,
        "calibration_applied": False,
        "validation_metrics": validation_metrics,
        "test_2025_diagnostic_metrics": test_metrics,
        "versions": {
            "python": platform.python_version(),
            "pandas": pd.__version__,
            "scikit_learn": sklearn.__version__,
            "lightgbm": lightgbm.__version__,
        },
        "limitations": [
            "Predicts historical CFPB response timeliness, not legal violations.",
            "CFPB complaints are observational and not representative of all consumers.",
            "Training sampling is corrected using inverse inclusion weights.",
            "Probabilities have not undergone independent post-hoc calibration.",
            "Company identity may contribute to memorization and temporal drift.",
            "Validation and test represent later periods than training.",
            "2025 has previously been inspected and is diagnostic only.",
            "The 2026 period is reserved for independent temporal evaluation.",
        ],
    }

    with open(
        METADATA_PATH,
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(metadata, file, indent=2)

    # -----------------------------------------------------
    # Model card
    # -----------------------------------------------------

    card = [
        "# LexAudit-BFSI — M5 V2 LightGBM Model Card",
        "",
        "## Intended use",
        "Historical risk stratification of CFPB complaint response timeliness.",
        "This model does not determine legal violations or regulatory non-compliance.",
        "",
        "## Target",
        "`timely_response = No` is the positive class (untimely response).",
        "",
        "## Chronological evaluation",
        f"- Training sample rows: {len(train_df):,} (2011–2023)",
        f"- Validation sample rows: {len(val_df):,} (2024)",
        f"- Diagnostic test rows: {len(test_df):,} (2025)",
        "- 2025 is diagnostic only because it was previously inspected.",
        "- 2026 is reserved for independent temporal evaluation.",
        "",
        "## Sampling correction",
        "- Timely class (0) sample weight: 10.0",
        "- Untimely class (1) sample weight: 1.0",
        "- `class_weight='balanced'` was not used.",
        "",
        "## Features",
        ", ".join(X_train.columns),
        "",
        "## Selected parameters",
        "```json",
        json.dumps(best_params, indent=2),
        "```",
        "",
        "## Validation metrics",
        "| Metric | Result |",
        "|---|---:|",
        *[
            f"| {key} | {value} |"
            for key, value in validation_metrics.items()
            if isinstance(value, (int, float))
        ],
        "",
        "## 2025 diagnostic metrics",
        "| Metric | Result |",
        "|---|---:|",
        *[
            f"| {key} | {value} |"
            for key, value in test_metrics.items()
            if isinstance(value, (int, float))
        ],
        "",
        "## Calibration",
        "- No post-hoc calibration was applied.",
        "- Brier score is reported for the uncalibrated model probabilities.",
        "- Independent calibration should be considered only with a separate calibration dataset.",
        "",
        "## Threshold",
        f"- Validation-selected threshold: {threshold:.8f}",
        "- Threshold was selected using 2024 validation data only.",
        "",
        "## Limitations and responsible use",
        *[f"- {item}" for item in metadata["limitations"]],
        "- Predictions should support human review, not replace it.",
        "- Subgroup metrics are descriptive and may be unstable for small groups.",
        "",
        "## Reproducibility",
        f"- Random seed: {SEED}",
        "- Preprocessing and model are stored together in the inference bundle.",
        "- V2 artifacts are saved separately from M5 V1.",
    ]

    MODEL_CARD_PATH.write_text(
        "\n".join(card),
        encoding="utf-8",
    )

    # -----------------------------------------------------
    # Final output
    # -----------------------------------------------------

    print("\n" + "=" * 60)
    print("M5 V2 COMPLETED")
    print("=" * 60)

    print("\nModel:", MODEL_PATH)
    print("Metadata:", METADATA_PATH)
    print("Comparison:", COMPARISON_PATH)
    print("Tuning trials:", TRIALS_PATH)
    print("Subgroups:", SUBGROUP_PATH)
    print("Model card:", MODEL_CARD_PATH)

    print("\n2025 results are diagnostic only.")
    print("Keep 2026 reserved for independent temporal evaluation.")


if __name__ == "__main__":
    main()
