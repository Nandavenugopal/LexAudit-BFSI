from pathlib import Path
import json
import warnings

import duckdb
import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd

from sklearn.dummy import DummyClassifier
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    average_precision_score,
    confusion_matrix,
    classification_report,
)

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "processed" / "cfpb_august_2026.parquet"
MODEL_DIR = ROOT / "artifacts" / "models"
REPORT_DIR = ROOT / "docs"
MODEL_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)

if not SOURCE.exists():
    raise FileNotFoundError(f"Dataset not found: {SOURCE}")

print("\n========== M4: LIGHTGBM MODEL TRAINING ==========\n")

# --------------------------------------------------
# 1. Load actual CFPB records and retain exact date
# --------------------------------------------------
con = duckdb.connect()
path = str(SOURCE.resolve()).replace("\\", "/").replace("'", "''")

df = con.execute(f"""
    SELECT
        TRY_CAST("Date received" AS DATE) AS received_date,
        "Product" AS product,
        "Sub-product" AS sub_product,
        "Issue" AS issue,
        "Sub-issue" AS sub_issue,
        "Company" AS company,
        "State" AS state,
        "Submitted via" AS submitted_via,
        "Timely response?" AS target
    FROM read_parquet('{path}')
""").fetchdf()
con.close()

df["received_date"] = pd.to_datetime(
    df["received_date"], errors="coerce"
)
df["target"] = (
    df["target"].astype("string").str.strip().str.lower()
)

df = df[
    df["received_date"].notna()
    & df["target"].isin(["yes", "no"])
].copy()

df["target"] = df["target"].map({"yes": 1, "no": 0}).astype("int8")

if len(df) < 1000:
    raise RuntimeError(
        f"Only {len(df)} usable records. "
        "Insufficient for the planned chronological experiment."
    )

print(f"Usable records: {len(df):,}")
print("\nTarget distribution:")
print(df["target"].value_counts().rename(
    index={1: "Yes (1)", 0: "No (0)"}
).to_string())

class_counts = df["target"].value_counts()
if len(class_counts) != 2 or class_counts.min() < 100:
    raise RuntimeError(
        "Target has insufficient examples in one class. "
        "Do not train until the target is investigated."
    )

# --------------------------------------------------
# 2. Sort chronologically and split 70/15/15
# --------------------------------------------------
df = df.sort_values("received_date").reset_index(drop=True)

n = len(df)
train_end = int(n * 0.70)
valid_end = int(n * 0.85)

train = df.iloc[:train_end].copy()
valid = df.iloc[train_end:valid_end].copy()
test = df.iloc[valid_end:].copy()

print("\nChronological split:")
for name, part in [
    ("Train", train),
    ("Validation", valid),
    ("Test", test),
]:
    print(
        f"{name:10} {len(part):>10,} rows | "
        f"{part['received_date'].min().date()} to "
        f"{part['received_date'].max().date()} | "
        f"Yes={int(part['target'].sum()):,} "
        f"No={int((part['target'] == 0).sum()):,}"
    )

for name, part in [("train", train), ("validation", valid), ("test", test)]:
    if part["target"].nunique() != 2:
        raise RuntimeError(
            f"{name} split contains only one target class. "
            "Chronological evaluation is not reliable."
        )

# --------------------------------------------------
# 3. Feature engineering using intake-time fields only
# --------------------------------------------------
categorical_features = [
    "product",
    "sub_product",
    "issue",
    "sub_issue",
    "company",
    "state",
    "submitted_via",
]

numeric_features = [
    "received_year",
    "received_month",
    "received_day_of_week",
]

for part in (train, valid, test):
    part["received_year"] = part["received_date"].dt.year
    part["received_month"] = part["received_date"].dt.month
    part["received_day_of_week"] = (
        part["received_date"].dt.dayofweek
    )

X_train = train[categorical_features + numeric_features].copy()
X_valid = valid[categorical_features + numeric_features].copy()
X_test = test[categorical_features + numeric_features].copy()

# Fit category vocabulary on training data only.
for column in categorical_features:
    train_values = (
        X_train[column].astype("string").fillna("[MISSING]")
    )
    categories = sorted(train_values.unique().tolist())

    for X in (X_train, X_valid, X_test):
        values = X[column].astype("string").fillna("[MISSING]")
        X[column] = pd.Categorical(
            values,
            categories=categories
        )

y_train = train["target"]
y_valid = valid["target"]
y_test = test["target"]

print("\nFeatures:")
print(categorical_features + numeric_features)

# --------------------------------------------------
# 4. Baseline: majority-class prediction
# --------------------------------------------------
baseline = DummyClassifier(strategy="most_frequent")
baseline.fit(X_train, y_train)

baseline_predictions = baseline.predict(X_test)

baseline_metrics = {
    "accuracy": float(accuracy_score(y_test, baseline_predictions)),
    "balanced_accuracy": float(
        balanced_accuracy_score(y_test, baseline_predictions)
    ),
    "precision": float(
        precision_score(y_test, baseline_predictions, zero_division=0)
    ),
    "recall": float(
        recall_score(y_test, baseline_predictions, zero_division=0)
    ),
    "f1": float(
        f1_score(y_test, baseline_predictions, zero_division=0)
    ),
}

# --------------------------------------------------
# 5. Train LightGBM with validation early stopping
# --------------------------------------------------
model = lgb.LGBMClassifier(
    objective="binary",
    n_estimators=1000,
    learning_rate=0.05,
    num_leaves=31,
    max_depth=-1,
    min_child_samples=100,
    subsample=0.8,
    colsample_bytree=0.8,
    reg_lambda=1.0,
    random_state=42,
    n_jobs=-1,
    verbosity=-1,
)

print("\nTraining LightGBM...")
model.fit(
    X_train,
    y_train,
    categorical_feature=categorical_features,
    eval_set=[(X_valid, y_valid)],
    eval_metric="auc",
    callbacks=[
        lgb.early_stopping(50, verbose=True),
        lgb.log_evaluation(50),
    ],
)

# --------------------------------------------------
# 6. Evaluate once on the held-out test period
# --------------------------------------------------
probabilities = model.predict_proba(X_test)[:, 1]
predictions = (probabilities >= 0.5).astype("int8")

def safe_auc(y, scores):
    try:
        return float(roc_auc_score(y, scores))
    except ValueError:
        return None

def safe_ap(y, scores):
    try:
        return float(average_precision_score(y, scores))
    except ValueError:
        return None

model_metrics = {
    "accuracy": float(accuracy_score(y_test, predictions)),
    "balanced_accuracy": float(
        balanced_accuracy_score(y_test, predictions)
    ),
    "precision": float(
        precision_score(y_test, predictions, zero_division=0)
    ),
    "recall": float(
        recall_score(y_test, predictions, zero_division=0)
    ),
    "f1": float(
        f1_score(y_test, predictions, zero_division=0)
    ),
    "roc_auc": safe_auc(y_test, probabilities),
    "pr_auc": safe_ap(y_test, probabilities),
}

print("\n========== TEST RESULTS ==========")
print("\nMajority baseline:")
print(json.dumps(baseline_metrics, indent=2))

print("\nLightGBM:")
print(json.dumps(model_metrics, indent=2))

print("\nConfusion matrix [ [TN, FP], [FN, TP] ]:")
print(confusion_matrix(y_test, predictions))

print("\nClassification report:")
print(classification_report(
    y_test, predictions,
    target_names=["Untimely (No)", "Timely (Yes)"],
    zero_division=0,
))

# --------------------------------------------------
# 7. Save model, metrics and feature importance
# --------------------------------------------------
model_path = MODEL_DIR / "timely_response_lightgbm.joblib"
joblib.dump({
    "model": model,
    "categorical_features": categorical_features,
    "numeric_features": numeric_features,
    "threshold": 0.5,
    "target_definition": (
        "CFPB Timely response? — Yes=1, No=0"
    ),
}, model_path)

importance = pd.DataFrame({
    "feature": categorical_features + numeric_features,
    "importance": model.feature_importances_,
}).sort_values("importance", ascending=False)

importance.to_csv(
    REPORT_DIR / "feature_importance.csv",
    index=False
)

results = {
    "project": "LexAudit-BFSI",
    "experiment": "Timely response prediction",
    "target": "Timely response? (Yes=1, No=0)",
    "target_is_legal_violation": False,
    "source_dataset": str(SOURCE.relative_to(ROOT)),
    "total_usable_records": len(df),
    "split": {
        "method": "chronological",
        "train_rows": len(train),
        "validation_rows": len(valid),
        "test_rows": len(test),
        "train_start": str(train["received_date"].min().date()),
        "train_end": str(train["received_date"].max().date()),
        "validation_start": str(valid["received_date"].min().date()),
        "validation_end": str(valid["received_date"].max().date()),
        "test_start": str(test["received_date"].min().date()),
        "test_end": str(test["received_date"].max().date()),
    },
    "baseline_test_metrics": baseline_metrics,
    "lightgbm_test_metrics": model_metrics,
    "best_iteration": int(model.best_iteration_ or 0),
    "feature_importance": importance.to_dict(orient="records"),
    "model_file": str(model_path.relative_to(ROOT)),
}

results_path = REPORT_DIR / "ml_results.json"
results_path.write_text(
    json.dumps(results, indent=2),
    encoding="utf-8"
)

# --------------------------------------------------
# 8. Write human-readable experiment report
# --------------------------------------------------
report = [
    "# M4 — Timely Response Prediction",
    "",
    "## Experiment definition",
    "",
    "- Target: CFPB Timely response?",
    "- Yes = 1; No = 0",
    "- This predicts a recorded historical response outcome, not a legal violation.",
    "- Split: chronological 70% train / 15% validation / 15% test.",
    "- Threshold: 0.50 (not yet optimized).",
    "",
    "## Date ranges",
    "",
    f"- Train: {train['received_date'].min().date()} to {train['received_date'].max().date()}",
    f"- Validation: {valid['received_date'].min().date()} to {valid['received_date'].max().date()}",
    f"- Test: {test['received_date'].min().date()} to {test['received_date'].max().date()}",
    "",
    "## Test metrics",
    "",
    "| Metric | Majority baseline | LightGBM |",
    "|---|---:|---:|",
]

for metric in [
    "accuracy", "balanced_accuracy", "precision",
    "recall", "f1"
]:
    report.append(
        f"| {metric} | {baseline_metrics[metric]:.4f} "
        f"| {model_metrics[metric]:.4f} |"
    )

for metric in ["roc_auc", "pr_auc"]:
    value = model_metrics[metric]
    report.append(
        f"| {metric} | Not applicable | "
        f"{value:.4f if value is not None else 'N/A'} |"
        if value is not None else
        f"| {metric} | Not applicable | N/A |"
    )

report += [
    "",
    "## Top features",
    "",
    importance.head(15).to_markdown(index=False),
    "",
    "## Limitations",
    "",
    "- This is a historical outcome prediction experiment.",
    "- Company identity may cause memorization; evaluate a company-held-out experiment later.",
    "- Model scores are not proof of regulatory non-compliance.",
    "- Threshold tuning and probability calibration remain future evaluation tasks.",
    "- Review class imbalance, temporal drift and subgroup performance before operational use.",
    "",
]

(REPORT_DIR / "ml_experiment_report.md").write_text(
    "\n".join(report),
    encoding="utf-8"
)

print("\n========== M4 COMPLETED ==========")
print(f"Saved model: {model_path}")
print(f"Saved metrics: {results_path}")
print(f"Saved report: {REPORT_DIR / 'ml_experiment_report.md'}")
print(f"Saved feature importance: {REPORT_DIR / 'feature_importance.csv'}")
