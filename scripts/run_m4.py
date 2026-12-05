import argparse
import json
from pathlib import Path

import duckdb
import pandas as pd

DATA_DIR = Path("data/processed/cfpb_full")
OUTPUT_DIR = Path("data/processed/m4")
REPORT_DIR = Path("docs/ml")

TRAIN_END = "2023-12-31"
VALIDATION_START = "2024-01-01"
VALIDATION_END = "2024-12-31"
TEST_START = "2025-01-01"
TEST_END = "2025-12-31"

def get_connection():
    files = str(DATA_DIR / "chunk_*.parquet").replace("\\", "/")
    if not list(DATA_DIR.glob("chunk_*.parquet")):
        raise FileNotFoundError(f"No Parquet chunks found in {DATA_DIR}")
    con = duckdb.connect()
    con.execute(
        f"CREATE VIEW complaints AS SELECT * FROM read_parquet('{files}')"
    )
    return con

def audit():
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    con = get_connection()

    print("\n========== M4 DATA AUDIT ==========")

    print("\nTarget distribution:")
    target = con.execute("""
        SELECT timely_response, COUNT(*) AS records,
               ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 4) AS percentage
        FROM complaints
        GROUP BY timely_response
        ORDER BY timely_response
    """).df()
    print(target.to_string(index=False))

    print("\nYearly target distribution:")
    yearly = con.execute("""
        SELECT EXTRACT(YEAR FROM date_received)::INTEGER AS year,
               COUNT(*) AS records,
               SUM(CASE WHEN timely_response = 'No' THEN 1 ELSE 0 END) AS untimely,
               SUM(CASE WHEN timely_response = 'Yes' THEN 1 ELSE 0 END) AS timely
        FROM complaints
        GROUP BY year
        ORDER BY year
    """).df()
    print(yearly.to_string(index=False))
    yearly.to_csv(REPORT_DIR / "m4_yearly_target_audit.csv", index=False)

    print("\nProposed chronological split:")
    ranges = [
        ("train", "2011-12-01", TRAIN_END),
        ("validation", VALIDATION_START, VALIDATION_END),
        ("test", TEST_START, TEST_END),
    ]

    split_report = []
    for name, start, end in ranges:
        row = con.execute("""
            SELECT COUNT(*) AS records,
                   SUM(CASE WHEN timely_response = 'No' THEN 1 ELSE 0 END) AS untimely,
                   SUM(CASE WHEN timely_response = 'Yes' THEN 1 ELSE 0 END) AS timely,
                   MIN(date_received) AS first_date,
                   MAX(date_received) AS last_date
            FROM complaints
            WHERE date_received >= ? AND date_received <= ?
        """, [start, end]).fetchone()

        item = {
            "split": name,
            "start": start,
            "end": end,
            "records": int(row[0] or 0),
            "untimely": int(row[1] or 0),
            "timely": int(row[2] or 0),
            "first_date": str(row[3]),
            "last_date": str(row[4]),
        }
        split_report.append(item)
        print(item)

    report = {
        "target_definition": "timely_response = No means untimely response (positive class 1); Yes means timely response (class 0).",
        "prediction_time": "At CFPB complaint receipt, using only fields considered available at receipt.",
        "excluded_fields": [
            "date_sent_to_company",
            "company_response_to_consumer",
            "company_public_response",
            "timely_response",
            "complaint_id",
            "zip_code",
            "tags",
        ],
        "feature_fields": [
            "product", "sub_product", "issue", "sub_issue",
            "company", "state", "submitted_via",
            "date_received-derived year and month",
        ],
        "splits": split_report,
        "note": "2026 is not included in the proposed train/validation/test split. It remains a later-period holdout candidate. Split boundaries must be reviewed before training."
    }

    with open(REPORT_DIR / "m4_split_audit.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print("\nAudit saved to docs/ml/")
    print("Training has NOT started. Review the split counts first.")
    con.close()

def prepare_sample():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    con = get_connection()

    # Keep natural class proportions in validation/test.
    # Deterministic hash sampling makes the sample reproducible.
    query = """
        COPY (
            SELECT *
            FROM complaints
            WHERE
                (date_received >= '2011-12-01' AND date_received <= '2023-12-31'
                 AND (
                    (timely_response = 'No')
                    OR (timely_response = 'Yes' AND hash(complaint_id) % 10 = 0)
                 ))
                OR
                (date_received >= '2024-01-01' AND date_received <= '2024-12-31'
                 AND hash(complaint_id) % 20 = 0)
                OR
                (date_received >= '2025-01-01' AND date_received <= '2025-12-31'
                 AND hash(complaint_id) % 20 = 0)
        ) TO 'data/processed/m4/m4_sample.parquet' (FORMAT PARQUET)
    """
    con.execute(query)
    con.close()

def train():
    from ml.train import train_baselines

    sample_path = OUTPUT_DIR / "m4_sample.parquet"
    if not sample_path.exists():
        raise FileNotFoundError(
            "M4 sample not found. Run with --prepare after reviewing the audit."
        )

    df = pd.read_parquet(sample_path)
    df["date_received"] = pd.to_datetime(df["date_received"], errors="coerce")

    train_df = df[df["date_received"] <= TRAIN_END].copy()
    val_df = df[
        (df["date_received"] >= VALIDATION_START) &
        (df["date_received"] <= VALIDATION_END)
    ].copy()
    test_df = df[
        (df["date_received"] >= TEST_START) &
        (df["date_received"] <= TEST_END)
    ].copy()

    print("Training sample:", len(train_df))
    print("Validation sample:", len(val_df))
    print("Test sample:", len(test_df))

    for name, part in [
        ("train", train_df), ("validation", val_df), ("test", test_df)
    ]:
        if part.empty or part["timely_response"].nunique() < 2:
            raise ValueError(f"{name} split is empty or has only one target class.")

    train_baselines(train_df, val_df, test_df)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--audit", action="store_true")
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--train", action="store_true")
    args = parser.parse_args()

    if args.audit:
        audit()
    elif args.prepare:
        prepare_sample()
        print("Sample created at data/processed/m4/m4_sample.parquet")
    elif args.train:
        train()
    else:
        parser.error("Choose --audit, --prepare, or --train")
