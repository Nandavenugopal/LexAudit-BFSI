from pathlib import Path
import json
import warnings

import duckdb
import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd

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
from sklearn.dummy import DummyClassifier

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "processed" / "cfpb_august_2026.parquet"
MODEL_DIR = ROOT / "artifacts" / "models"
REPORT_DIR = ROOT / "docs"

MODEL_DIR.mkdir(parents=True, exist_ok=True)

def sql_path(p):
    return "'" + str(p.resolve()).replace("\\", "/").replace("'", "''") + "'"

print("\n========== CORRECTED RARE-CLASS EVALUATION ==========\n")

# Load source records
con = duckdb.connect()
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
    FROM read_parquet({sql_path(SOURCE)})
""").fetchdf()
con.close()

df["received_date"] = pd.to_datetime(df["received_date"])
df["target"] = df["target"].astype("string").str.strip().str.lower()
df = df[
    df["received_date"].notna()
    & df["target"].isin(["yes", "no"])
].copy()

# Important: make untimely response the positive class.
# 1 = No (untimely), 0 = Yes (timely)
df["target_untimely"] = (
    df["target"].map({"no": 1, "yes": 0}).astype("int8")
)

print(f"Total usable records: {len(df):,}")
print("\nTarget counts (1 = untimely):")
print(df["target_untimely"].value_counts().to_string())
print("\nTarget percentages:")
print(
    (df["target_untimely"].value_counts(normalize=True) * 100)
    .round(4).to_string()
)

# Split by unique calendar dates, not individual rows.
unique_dates = np.array(sorted(df["received_date"].dt.date.unique()))

if len(unique_dates) < 10:
    raise RuntimeError(
        "Too few distinct dates for chronological evaluation."
    )

train_date_end = int(len(unique_dates) * 0.70)
valid_date_end = int(len(unique_dates) * 0.85)

train_dates = set(unique_dates[:train_date_end])
valid_dates = set(unique_dates[train_date_end:valid_date_end])
test_dates = set(unique_dates[valid_date_end:])

train = df[df["received_date"].dt.date.isin(train_dates)].copy()
valid = df[df["received_date"].dt.date.isin(valid_dates)].copy()
test = df[df["received_date"].dt.date.isin(test_dates)].copy()

print("\nWHOLE-DATE CHRONOLOGICAL SPLIT")
for name, part in [
    ("Train", train), ("Validation", valid), ("Test", test)
]:
    print(
        f"{name}: {len(part):,} rows | "
        f"{part['received_date'].min().date()} to "
        f"{part['received_date'].max().date()} | "
        f"Untimely={int(part['target_untimely'].sum()):,}"
    )

if any(p["target_untimely"].nunique() != 2 for p in [train, valid, test]):
    raise RuntimeError(
        "At least one date-based split contains only one class. "
        "More data or a different evaluation design is required."
    )

# Intake-time features only.
categorical = [
    "product", "sub_product", "issue", "sub_issue",
    "company", "state", "submitted_via"
]
numeric = [
    "received_year", "received_month", "received_day_of_week"
]

for part in [train, valid, test]:
    part["received_year"] = part["received_date"].dt.year
    part["received_month"] = part["received_date"].dt.month
    part["received_day_of_week"] = part["received_date"].dt.dayofweek

X_train = train[categorical + numeric].copy()
X_valid = valid[categorical + numeric].copy()
X_test = test[categorical + numeric].copy()

# Learn categorical vocabularies only from training data.
for col in categorical:
    values = X_train[col].astype("string").fillna("[MISSING]")
    categories = sorted(values.unique().tolist())

    for X in [X_train, X_valid, X_test]:
        X[col] = pd.Categorical(
            X[col].astype("string").fillna("[MISSING]"),
            categories=categories
        )

y_train = train["target_untimely"]
y_valid = valid["target_untimely"]
y_test = test["target_untimely"]

# Baseline
baseline = DummyClassifier(strategy="most_frequent")
baseline.fit(X_train, y_train)
baseline_pred = baseline.predict(X_test)

# Train model
model = lgb.LGBMClassifier(
    objective="binary",
    n_estimators=1000,
    learning_rate=0.05,
    num_leaves=31,
    min_child_samples=100,
    subsample=0.8,
    colsample_bytree=0.8,
    reg_lambda=1.0,
    random_state=42,
    n_jobs=-1,
    verbosity=-1,
    scale_pos_weight=max(
        1.0,
        (len(y_train) - int(y_train.sum())) / max(int(y_train.sum()), 1)
    ),
)

print("\nTraining class-weighted LightGBM...")
model.fit(
    X_train,
    y_train,
    categorical_feature=categorical,
    eval_set=[(X_valid, y_valid)],
    eval_metric="auc",
    callbacks=[
        lgb.early_stopping(50, verbose=True),
        lgb.log_evaluation(50)
    ],
)

# Probability that the response is untimely.
valid_prob = model.predict_proba(X_valid)[:, 1]
test_prob = model.predict_proba(X_test)[:, 1]

# Select a threshold on validation only.
# Among thresholds with >=80% validation recall, choose the one
# with the best precision. If none qualifies, use best recall.
thresholds = np.arange(0.01, 0.991, 0.01)
threshold_rows = []

for threshold in thresholds:
    pred = (valid_prob >= threshold).astype("int8")
    threshold_rows.append({
        "threshold": float(threshold),
        "precision": float(
            precision_score(y_valid, pred, zero_division=0)
        ),
        "recall": float(
            recall_score(y_valid, pred, zero_division=0)
        ),
        "f1": float(f1_score(y_valid, pred, zero_division=0)),
    })

eligible = [
    r for r in threshold_rows if r["recall"] >= 0.80
]

if eligible:
    chosen = max(eligible, key=lambda r: (r["precision"], r["f1"]))
else:
    chosen = max(threshold_rows, key=lambda r: (r["recall"], r["f1"]))

chosen_threshold = chosen["threshold"]

print(f"\nValidation-selected threshold: {chosen_threshold:.2f}")
print("Validation threshold metrics:")
print(json.dumps(chosen, indent=2))

# Evaluate test at default and selected thresholds.
def evaluate(y, probabilities, threshold):
    predictions = (probabilities >= threshold).astype("int8")
    cm = confusion_matrix(y, predictions, labels=[0, 1])

    return {
        "threshold": float(threshold),
        "accuracy": float(accuracy_score(y, predictions)),
        "balanced_accuracy": float(
            balanced_accuracy_score(y, predictions)
        ),
        "untimely_precision": float(
            precision_score(y, predictions, zero_division=0)
        ),
        "untimely_recall": float(
            recall_score(y, predictions, zero_division=0)
        ),
        "untimely_f1": float(
            f1_score(y, predictions, zero_division=0)
        ),
        "roc_auc_untimely": float(roc_auc_score(y, probabilities)),
        "pr_auc_untimely": float(
            average_precision_score(y, probabilities)
        ),
        "confusion_matrix_labels_0_yes_1_no": cm.tolist(),
        "tn": int(cm[0, 0]),
        "fp": int(cm[0, 1]),
        "fn": int(cm[1, 0]),
        "tp": int(cm[1, 1]),
    }

default_metrics = evaluate(y_test, test_prob, 0.50)
selected_metrics = evaluate(
    y_test, test_prob, chosen_threshold
)

baseline_metrics = {
    "accuracy": float(accuracy_score(y_test, baseline_pred)),
    "balanced_accuracy": float(
        balanced_accuracy_score(y_test, baseline_pred)
    ),
    "untimely_recall": float(
        recall_score(y_test, baseline_pred, zero_division=0)
    ),
}

print("\nMAJORITY BASELINE:")
print(json.dumps(baseline_metrics, indent=2))

print("\nLIGHTGBM — DEFAULT THRESHOLD:")
print(json.dumps(default_metrics, indent=2))

print("\nLIGHTGBM — VALIDATION-SELECTED THRESHOLD:")
print(json.dumps(selected_metrics, indent=2))

print("\nTEST CLASSIFICATION REPORT:")
selected_pred = (test_prob >= chosen_threshold).astype("int8")
print(classification_report(
    y_test,
    selected_pred,
    labels=[0, 1],
    target_names=["Timely (Yes)", "Untimely (No)"],
    zero_division=0,
))

# Save corrected model and results.
model_path = MODEL_DIR / "untimely_response_lightgbm.joblib"
joblib.dump({
    "model": model,
    "categorical_features": categorical,
    "numeric_features": numeric,
    "threshold": chosen_threshold,
    "positive_class": "Untimely response (No)",
}, model_path)

importance = pd.DataFrame({
    "feature": categorical + numeric,
    "importance": model.feature_importances_
}).sort_values("importance", ascending=False)

importance.to_csv(
    REPORT_DIR / "untimely_feature_importance.csv",
    index=False
)

results = {
    "experiment": "Untimely response prediction",
    "positive_class": "No (untimely)",
    "negative_class": "Yes (timely)",
    "target_is_legal_violation": False,
    "total_records": len(df),
    "unique_received_dates": len(unique_dates),
    "date_range": [
        str(unique_dates[0]),
        str(unique_dates[-1])
    ],
    "split": {
        "method": "whole-calendar-date chronological 70/15/15",
        "train_rows": len(train),
        "validation_rows": len(valid),
        "test_rows": len(test),
        "train_dates": [str(min(train_dates)), str(max(train_dates))],
        "validation_dates": [str(min(valid_dates)), str(max(valid_dates))],
        "test_dates": [str(min(test_dates)), str(max(test_dates))],
        "test_untimely_support": int(y_test.sum()),
    },
    "baseline": baseline_metrics,
    "lightgbm_default_threshold": default_metrics,
    "lightgbm_selected_threshold": selected_metrics,
    "validation_threshold_selection": chosen,
    "best_iteration": int(model.best_iteration_ or 0),
    "model_file": str(model_path.relative_to(ROOT)),
    "feature_importance": importance.to_dict(orient="records"),
}

(REPORT_DIR / "untimely_model_results.json").write_text(
    json.dumps(results, indent=2),
    encoding="utf-8"
)

report = [
    "# Untimely Response Prediction — Corrected Evaluation",
    "",
    "## Target",
    "",
    "- Positive class: No (untimely response).",
    "- Negative class: Yes (timely response).",
    "- This is a response-outcome prediction, not legal violation detection.",
    "",
    "## Dataset and date split",
    "",
    f"- Records: {len(df):,}",
    f"- Distinct dates: {len(unique_dates)}",
    f"- Date coverage: {unique_dates[0]} to {unique_dates[-1]}",
    f"- Train rows: {len(train):,}",
    f"- Validation rows: {len(valid):,}",
    f"- Test rows: {len(test):,}",
    f"- Untimely test examples: {int(y_test.sum()):,}",
    "",
    "## Test performance",
    "",
    "| Metric | Majority baseline | LightGBM default | LightGBM selected |",
    "|---|---:|---:|---:|",
]

metric_map = [
    ("accuracy", "accuracy"),
    ("balanced_accuracy", "balanced_accuracy"),
    ("untimely_precision", "untimely_precision"),
    ("untimely_recall", "untimely_recall"),
    ("untimely_f1", "untimely_f1"),
    ("roc_auc_untimely", "roc_auc_untimely"),
    ("pr_auc_untimely", "pr_auc_untimely"),
]

for label, key in metric_map:
    b = baseline_metrics.get(key)
    d = default_metrics.get(key)
    s = selected_metrics.get(key)
    report.append(
        f"| {label} | "
        f"{b:.4f}" if b is not None else f"| {label} | N/A"
    )
    report[-1] += (
        f" | {d:.4f}" if d is not None else " | N/A"
    )
    report[-1] += (
        f" | {s:.4f} |" if s is not None else " | N/A |"
    )

report += [
    "",
    "## Confusion matrix",
    "",
    "Rows = actual class; columns = predicted class. "
    "Class 0 = timely, class 1 = untimely.",
    "",
    str(selected_metrics["confusion_matrix_labels_0_yes_1_no"]),
    "",
    "## Threshold",
    "",
    f"- Validation-selected threshold: {chosen_threshold:.2f}",
    "- Threshold was selected on validation data, not test data.",
    "",
    "## Limitations",
    "",
    "- The dataset covers only the date range shown above.",
    "- The untimely class is rare; test support must be considered.",
    "- A larger multi-month dataset is needed for stronger temporal validation.",
    "- Company identity may cause memorization.",
    "- Predictions do not establish regulatory violations.",
]

(REPORT_DIR / "untimely_model_report.md").write_text(
    "\n".join(report),
    encoding="utf-8"
)

print("\n========== CORRECTED EVALUATION COMPLETE ==========")
print(f"Model: {model_path}")
print(f"Results: {REPORT_DIR / 'untimely_model_results.json'}")
print(f"Report: {REPORT_DIR / 'untimely_model_report.md'}")
