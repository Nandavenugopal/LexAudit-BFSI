from pathlib import Path
import json
import sys
import warnings

import duckdb
import joblib
import numpy as np
import pandas as pd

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


# ---------------------------------------------------------
# Independent 2026 temporal holdout evaluation
# NO training, tuning, or threshold selection on 2026.
# ---------------------------------------------------------

DATA_DIR = ROOT / "data/processed/cfpb_full"
MODEL_DIR = ROOT / "artifacts/models"
OUTPUT_DIR = ROOT / "artifacts/ml"

M4_PATH = MODEL_DIR / "logistic_regression.joblib"
DUMMY_PATH = MODEL_DIR / "dummy_baseline.joblib"
M5_V2_PATH = MODEL_DIR / "lexaudit_m5_lightgbm_v2.joblib"

JSON_PATH = OUTPUT_DIR / "2026_holdout_evaluation.json"
CSV_PATH = OUTPUT_DIR / "2026_monthly_model_comparison.csv"
REPORT_PATH = ROOT / "docs/ml/2026_holdout_evaluation.md"

BATCH_SIZE = 100_000

THRESHOLDS = {
    "M4 Logistic Regression": 0.5,
    "M5 V2 LightGBM": 0.10200000000000001,
    "Dummy Baseline": 0.5,
}

FEATURE_INPUT_COLUMNS = [
    "date_received",
    "product",
    "sub_product",
    "issue",
    "sub_issue",
    "company",
    "state",
    "submitted_via",
    "timely_response",
]


def calculate_metrics(y, probabilities, threshold):
    y = np.asarray(y, dtype=np.int8)
    probabilities = np.asarray(probabilities, dtype=np.float64)

    predictions = (probabilities >= threshold).astype(np.int8)

    if len(np.unique(y)) == 2:
        pr_auc = float(average_precision_score(y, probabilities))
        roc_auc = float(roc_auc_score(y, probabilities))
    else:
        pr_auc = None
        roc_auc = None

    return {
        "records": int(len(y)),
        "untimely_records": int(y.sum()),
        "untimely_rate_percent": float(y.mean() * 100),
        "threshold": float(threshold),
        "precision": float(
            precision_score(y, predictions, zero_division=0)
        ),
        "recall": float(
            recall_score(y, predictions, zero_division=0)
        ),
        "f1": float(
            f1_score(y, predictions, zero_division=0)
        ),
        "pr_auc": pr_auc,
        "roc_auc": roc_auc,
        "brier_score": float(
            brier_score_loss(y, probabilities)
        ),
        "confusion_matrix": confusion_matrix(
            y, predictions, labels=[0, 1]
        ).tolist(),
    }


def append_values(storage, key, y, probabilities):
    if key not in storage:
        storage[key] = {
            "y": [],
            "probabilities": [],
        }

    storage[key]["y"].append(
        np.asarray(y, dtype=np.int8)
    )
    storage[key]["probabilities"].append(
        np.asarray(probabilities, dtype=np.float32)
    )


def combine_values(storage, key):
    values = storage[key]

    return (
        np.concatenate(values["y"]),
        np.concatenate(values["probabilities"]),
    )


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)

    print("=" * 65)
    print("LEXAUDIT-BFSI — INDEPENDENT 2026 HOLDOUT EVALUATION")
    print("=" * 65)

    # -----------------------------------------------------
    # Verify all input files
    # -----------------------------------------------------

    parquet_files = sorted(DATA_DIR.glob("*.parquet"))

    if not parquet_files:
        raise FileNotFoundError(
            f"No Parquet files found in {DATA_DIR}"
        )

    for path in (M4_PATH, DUMMY_PATH, M5_V2_PATH):
        if not path.exists():
            raise FileNotFoundError(
                f"Required model artifact missing: {path}"
            )

    print("\nParquet files:", len(parquet_files))
    print("Batch size:", BATCH_SIZE)

    # -----------------------------------------------------
    # Load existing models without fitting or modifying them
    # -----------------------------------------------------

    print("\nLoading saved M4 Logistic Regression...")
    m4 = joblib.load(M4_PATH)

    print("Loading saved Dummy baseline...")
    dummy = joblib.load(DUMMY_PATH)

    print("Loading saved M5 V2 bundle...")
    m5_bundle = joblib.load(M5_V2_PATH)

    if not isinstance(m5_bundle, dict):
        raise TypeError("M5 V2 artifact is not a model bundle.")

    if m5_bundle.get("calibration_applied") is not False:
        raise ValueError(
            "Unexpected M5 V2 calibration setting."
        )

    print("M4 type:", type(m4).__name__)
    print("Dummy type:", type(dummy).__name__)
    print("M5 V2 version:", m5_bundle.get("model_version"))
    print("M5 V2 threshold:", m5_bundle["threshold"])

    # Preserve the exact threshold recorded in the V2 bundle.
    thresholds = dict(THRESHOLDS)
    thresholds["M5 V2 LightGBM"] = float(
        m5_bundle["threshold"]
    )

    # -----------------------------------------------------
    # DuckDB streaming query
    # -----------------------------------------------------

    parquet_pattern = (
        DATA_DIR / "*.parquet"
    ).as_posix().replace("'", "''")

    query = f"""
        SELECT
            {", ".join(FEATURE_INPUT_COLUMNS)}
        FROM read_parquet(
            '{parquet_pattern}',
            union_by_name = true
        )
        WHERE CAST(date_received AS DATE)
            BETWEEN DATE '2026-01-01'
            AND DATE '2026-12-31'
        AND timely_response IS NOT NULL
    """

    con = duckdb.connect()

    print("\n========== STREAMING 2026 DATA ==========")

    cursor = con.execute(query)

    storage = {
        "M4 Logistic Regression": {},
        "M5 V2 LightGBM": {},
        "Dummy Baseline": {},
    }

    total_rows = 0
    batch_number = 0

    try:
        while True:
            rows = cursor.fetchmany(BATCH_SIZE)

            if not rows:
                break

            batch_number += 1
            frame = pd.DataFrame.from_records(
                rows,
                columns=FEATURE_INPUT_COLUMNS,
            )

            if frame.empty:
                continue

            frame["date_received"] = pd.to_datetime(
                frame["date_received"],
                errors="coerce",
            )

            frame = frame.dropna(
                subset=["date_received", "timely_response"]
            ).copy()

            if frame.empty:
                continue

            X = prepare_features(frame)
            y = prepare_target(frame)

            if len(X) != len(y):
                raise RuntimeError(
                    "Feature and target row counts do not match."
                )

            # M4: complete saved sklearn pipeline.
            m4_prob = m4.predict_proba(X)[:, 1]

            # M5 V2: saved preprocessing + saved LightGBM.
            X_m5 = m5_bundle["preprocessor"].transform(X)

            m5_prob = (
                m5_bundle["model"]
                .predict_proba(X_m5)[:, 1]
            )

            # Dummy: saved prior classifier.
            dummy_prob = dummy.predict_proba(X)[:, 1]

            if not (
                len(m4_prob) == len(m5_prob)
                == len(dummy_prob) == len(y)
            ):
                raise RuntimeError(
                    "Prediction count mismatch."
                )

            month_values = (
                frame["date_received"]
                .dt.strftime("%Y-%m")
                .to_numpy()
            )

            predictions = {
                "M4 Logistic Regression": m4_prob,
                "M5 V2 LightGBM": m5_prob,
                "Dummy Baseline": dummy_prob,
            }

            for model_name, probabilities in predictions.items():
                append_values(
                    storage[model_name],
                    "__ALL__",
                    y,
                    probabilities,
                )

                for month in np.unique(month_values):
                    mask = month_values == month

                    append_values(
                        storage[model_name],
                        str(month),
                        y.iloc[mask],
                        probabilities[mask],
                    )

            total_rows += len(frame)

            print(
                f"Batch {batch_number}: "
                f"{len(frame):,} rows | "
                f"Processed: {total_rows:,}"
            )

    finally:
        con.close()

    if total_rows == 0:
        raise RuntimeError(
            "No 2026 records were evaluated."
        )

    print("\nTotal evaluated records:", f"{total_rows:,}")

    # -----------------------------------------------------
    # Overall metrics
    # -----------------------------------------------------

    print("\n========== OVERALL 2026 RESULTS ==========")

    overall = {}

    for model_name in storage:
        y, probabilities = combine_values(
            storage[model_name],
            "__ALL__",
        )

        metrics = calculate_metrics(
            y,
            probabilities,
            thresholds[model_name],
        )

        overall[model_name] = metrics

        print("\n", model_name)
        print(json.dumps(metrics, indent=2))

    # -----------------------------------------------------
    # Monthly metrics
    # -----------------------------------------------------

    print("\n========== MONTHLY RESULTS ==========")

    monthly_rows = []

    months = sorted(
        key
        for key in storage["M4 Logistic Regression"]
        if key != "__ALL__"
    )

    for month in months:
        for model_name in storage:
            y, probabilities = combine_values(
                storage[model_name],
                month,
            )

            metrics = calculate_metrics(
                y,
                probabilities,
                thresholds[model_name],
            )

            row = {
                "month": month,
                "model": model_name,
                **metrics,
            }

            row.pop("confusion_matrix", None)
            monthly_rows.append(row)

            print(
                f"{month} | {model_name} | "
                f"PR-AUC={metrics['pr_auc']} | "
                f"Recall={metrics['recall']:.6f} | "
                f"Precision={metrics['precision']:.6f}"
            )

    monthly_df = pd.DataFrame(monthly_rows)
    monthly_df.to_csv(CSV_PATH, index=False)

    # -----------------------------------------------------
    # Evaluation report and metadata
    # -----------------------------------------------------

    result = {
        "experiment": "LexAudit-BFSI independent 2026 temporal holdout",
        "evaluation_period": [
            "2026-01-01",
            "2026-12-31",
        ],
        "evaluated_records": int(total_rows),
        "models": {
            "M4 Logistic Regression": str(M4_PATH.relative_to(ROOT)),
            "M5 V2 LightGBM": str(M5_V2_PATH.relative_to(ROOT)),
            "Dummy Baseline": str(DUMMY_PATH.relative_to(ROOT)),
        },
        "thresholds": thresholds,
        "training_or_tuning_on_2026": False,
        "m5_calibration_applied": False,
        "overall_metrics": overall,
        "monthly_metrics": monthly_rows,
        "limitations": [
            "2026 is a temporal holdout relative to the 2011-2025 training and evaluation data.",
            "No model training, threshold selection, or calibration was performed on 2026.",
            "M4 uses its previously established threshold of 0.5.",
            "M5 V2 uses its previously established validation threshold.",
            "The Dummy baseline is a prior-only reference model.",
            "M5 V2 probabilities have not undergone independent calibration.",
            "November 2026 is incomplete in the available dataset.",
            "Historical response timeliness is not a legal violation label.",
        ],
    }

    with open(JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)

    # -----------------------------------------------------
    # Markdown report
    # -----------------------------------------------------

    lines = [
        "# LexAudit-BFSI — 2026 Independent Holdout Evaluation",
        "",
        "## Evaluation design",
        "- Evaluation period: January 1 to December 31, 2026.",
        "- Models were loaded from previously saved artifacts.",
        "- No training, threshold tuning, or calibration was performed on 2026.",
        f"- Total evaluated records: {total_rows:,}.",
        "",
        "## Overall model comparison",
        "",
        "| Model | PR-AUC | ROC-AUC | Precision | Recall | F1 | Brier |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]

    for model_name, metrics in overall.items():
        lines.append(
            f"| {model_name} "
            f"| {metrics['pr_auc']:.6f} "
            f"| {metrics['roc_auc']:.6f} "
            f"| {metrics['precision']:.6f} "
            f"| {metrics['recall']:.6f} "
            f"| {metrics['f1']:.6f} "
            f"| {metrics['brier_score']:.6f} |"
        )

    lines.extend([
        "",
        "## Thresholds",
        "",
    ])

    for name, value in thresholds.items():
        lines.append(f"- {name}: {value:.8f}")

    lines.extend([
        "",
        "## Monthly results",
        "",
        "| Month | Model | PR-AUC | Precision | Recall | F1 |",
        "|---|---|---:|---:|---:|---:|",
    ])

    for row in monthly_rows:
        lines.append(
            f"| {row['month']} "
            f"| {row['model']} "
            f"| {row['pr_auc']:.6f} "
            f"| {row['precision']:.6f} "
            f"| {row['recall']:.6f} "
            f"| {row['f1']:.6f} |"
        )

    lines.extend([
        "",
        "## Confusion matrices",
        "",
    ])

    for name, metrics in overall.items():
        lines.extend([
            f"### {name}",
            "",
            "Rows = actual [timely, untimely]; columns = predicted [timely, untimely].",
            "",
            "```json",
            json.dumps(metrics["confusion_matrix"], indent=2),
            "```",
            "",
        ])

    lines.extend([
        "## Limitations",
        "",
        *[f"- {item}" for item in result["limitations"]],
        "",
        "## Output files",
        f"- `{JSON_PATH.relative_to(ROOT)}`",
        f"- `{CSV_PATH.relative_to(ROOT)}`",
        f"- `{REPORT_PATH.relative_to(ROOT)}`",
    ])

    REPORT_PATH.write_text(
        "\n".join(lines),
        encoding="utf-8",
    )

    print("\n========== EVALUATION ARTIFACTS ==========")
    for path in (JSON_PATH, CSV_PATH, REPORT_PATH):
        print(path)
        print("Exists:", path.exists())
        if path.exists():
            print("Size:", path.stat().st_size)

    print("\n2026 independent evaluation completed.")
    print("No model was retrained or modified.")


if __name__ == "__main__":
    main()
