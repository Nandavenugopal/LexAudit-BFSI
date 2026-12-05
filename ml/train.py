from pathlib import Path
import json
import joblib

from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from ml.preprocessing import build_preprocessor
from ml.features import prepare_features, prepare_target
from ml.evaluate import evaluate_model


def train_baselines(train_df, validation_df, test_df):
    output_dir = Path("artifacts/ml")
    model_dir = Path("artifacts/models")
    output_dir.mkdir(parents=True, exist_ok=True)
    model_dir.mkdir(parents=True, exist_ok=True)

    X_train = prepare_features(train_df)
    y_train = prepare_target(train_df)

    X_val = prepare_features(validation_df)
    y_val = prepare_target(validation_df)

    X_test = prepare_features(test_df)
    y_test = prepare_target(test_df)

    # Dummy baseline does not need feature preprocessing.
    dummy = DummyClassifier(strategy="prior")
    dummy_sample_weight = y_train.map({0: 10.0, 1: 1.0})
    dummy.fit(X_train, y_train, sample_weight=dummy_sample_weight)

    print("\nEvaluating Dummy Baseline...")
    dummy_val = evaluate_model(
        "Dummy Baseline Validation", dummy, X_val, y_val, output_dir
    )
    dummy_test = evaluate_model(
        "Dummy Baseline Test", dummy, X_test, y_test, output_dir
    )
    joblib.dump(dummy, model_dir / "dummy_baseline.joblib")

    # Logistic Regression uses the actual feature preprocessing pipeline.
    logistic = Pipeline([
        ("preprocessor", build_preprocessor()),
        ("classifier", LogisticRegression(
            solver="saga",
            max_iter=500,
            tol=0.001,
            class_weight="balanced",
            random_state=42,
        ))
    ])

    print("\nTraining Logistic Regression...")
    logistic.fit(X_train, y_train)

    print("\nEvaluating Logistic Regression...")
    logistic_val = evaluate_model(
        "Logistic Regression Validation",
        logistic, X_val, y_val, output_dir
    )
    logistic_test = evaluate_model(
        "Logistic Regression Test",
        logistic, X_test, y_test, output_dir
    )
    joblib.dump(logistic, model_dir / "logistic_regression.joblib")

    comparison = [
        {
            "model": "Dummy Baseline",
            "validation": dummy_val,
            "test": dummy_test
        },
        {
            "model": "Logistic Regression",
            "validation": logistic_val,
            "test": logistic_test
        }
    ]

    with open(
        output_dir / "m4_baseline_comparison.json",
        "w",
        encoding="utf-8"
    ) as f:
        json.dump(comparison, f, indent=2)

    print("\nM4 baseline training and evaluation completed.")
    print("Metrics: artifacts/ml/")
    print("Models: artifacts/models/")


if __name__ == "__main__":
    raise SystemExit("Run this through scripts/run_m4.py.")


