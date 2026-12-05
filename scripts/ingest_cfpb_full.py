from pathlib import Path
import json
import time
import pandas as pd
import duckdb

ROOT = Path(__file__).resolve().parents[1]
ZIP_PATH = ROOT / "data" / "raw" / "cfpb_archive" / "complaints.csv.zip"
OUTPUT_DIR = ROOT / "data" / "processed" / "cfpb_full"
DOCS_DIR = ROOT / "docs"
CHUNK_SIZE = 200_000

EXPECTED_COLUMNS = [
    "Date received", "Product", "Sub-product", "Issue", "Sub-issue",
    "Company public response", "Company", "State", "ZIP code", "Tags",
    "Submitted via", "Date sent to company", "Company response to consumer",
    "Timely response?", "Complaint ID"
]

RENAME = {
    "Date received": "date_received",
    "Product": "product",
    "Sub-product": "sub_product",
    "Issue": "issue",
    "Sub-issue": "sub_issue",
    "Company public response": "company_public_response",
    "Company": "company",
    "State": "state",
    "ZIP code": "zip_code",
    "Tags": "tags",
    "Submitted via": "submitted_via",
    "Date sent to company": "date_sent_to_company",
    "Company response to consumer": "company_response_to_consumer",
    "Timely response?": "timely_response",
    "Complaint ID": "complaint_id"
}

def main():
    if not ZIP_PATH.exists():
        raise FileNotFoundError(f"Archive not found: {ZIP_PATH}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    existing = list(OUTPUT_DIR.glob("chunk_*.parquet"))
    if existing:
        raise RuntimeError(
            f"{len(existing)} existing Parquet chunks found in {OUTPUT_DIR}. "
            "To avoid mixing runs, rename or remove this output folder before rerunning."
        )

    print("========== CFPB FULL DATASET INGESTION ==========")
    print(f"Source: {ZIP_PATH}")
    print(f"ZIP size: {ZIP_PATH.stat().st_size / (1024**2):,.2f} MB")
    print(f"Chunk size: {CHUNK_SIZE:,}")

    started = time.time()
    total_rows = 0
    chunk_count = 0

    reader = pd.read_csv(
        ZIP_PATH,
        compression="zip",
        chunksize=CHUNK_SIZE,
        dtype="string",
        keep_default_na=False,
        low_memory=False,
        encoding="utf-8"
    )

    con = duckdb.connect()

    for chunk in reader:
        chunk_count += 1

        if list(chunk.columns) != EXPECTED_COLUMNS:
            raise ValueError(
                "Unexpected CFPB schema.\n"
                f"Expected: {EXPECTED_COLUMNS}\n"
                f"Received: {list(chunk.columns)}"
            )

        chunk = chunk.rename(columns=RENAME)

        # Convert blank strings to null while preserving text fields.
        chunk = chunk.replace("", pd.NA)

        # Parse dates; invalid dates become null and are counted later.
        chunk["date_received"] = pd.to_datetime(
            chunk["date_received"], errors="coerce"
        )
        chunk["date_sent_to_company"] = pd.to_datetime(
            chunk["date_sent_to_company"], errors="coerce"
        )

        # Use DuckDB to write each chunk directly to compressed Parquet.
        chunk_path = OUTPUT_DIR / f"chunk_{chunk_count:05d}.parquet"
        con.register("current_chunk", chunk)

        output_sql_path = chunk_path.as_posix().replace("'", "''")
        con.execute(
            f"COPY current_chunk TO '{output_sql_path}' "
            "(FORMAT PARQUET, COMPRESSION ZSTD)"
        )
        con.unregister("current_chunk")

        rows = len(chunk)
        total_rows += rows

        print(
            f"Chunk {chunk_count:03d} | "
            f"Rows: {rows:,} | "
            f"Total: {total_rows:,} | "
            f"File: {chunk_path.name}"
        )

        del chunk

    if total_rows == 0:
        raise RuntimeError("No records were ingested.")

    print("\n========== INGESTION COMPLETE ==========")
    print(f"Total rows ingested: {total_rows:,}")
    print(f"Chunks written: {chunk_count}")
    print(f"Elapsed minutes: {(time.time() - started) / 60:.2f}")
    print(f"Parquet folder: {OUTPUT_DIR}")

    # Profile all Parquet chunks together.
    parquet_glob = (OUTPUT_DIR / "chunk_*.parquet").as_posix()
    escaped_glob = parquet_glob.replace("'", "''")
    relation = f"read_parquet('{escaped_glob}')"

    overview = con.execute(f"""
        SELECT
            COUNT(*) AS total_rows,
            COUNT(DISTINCT complaint_id) AS unique_complaint_ids,
            MIN(date_received) AS earliest_date,
            MAX(date_received) AS latest_date,
            COUNT(*) FILTER (WHERE date_received IS NULL) AS invalid_received_dates,
            COUNT(*) FILTER (WHERE complaint_id IS NULL) AS missing_complaint_ids
        FROM {relation}
    """).fetchone()

    missing = {}
    columns = [
        "date_received", "product", "sub_product", "issue", "sub_issue",
        "company_public_response", "company", "state", "zip_code", "tags",
        "submitted_via", "date_sent_to_company",
        "company_response_to_consumer", "timely_response", "complaint_id"
    ]

    for column in columns:
        missing[column] = con.execute(
            f"SELECT COUNT(*) FROM {relation} WHERE \"{column}\" IS NULL"
        ).fetchone()[0]

    target_rows = con.execute(f"""
        SELECT COALESCE(timely_response, '[MISSING]') AS target,
               COUNT(*) AS records
        FROM {relation}
        GROUP BY 1
        ORDER BY records DESC
    """).fetchall()

    duplicates = overview[0] - overview[1]

    monthly = con.execute(f"""
        SELECT strftime(date_received, '%Y-%m') AS month,
               COUNT(*) AS complaints
        FROM {relation}
        WHERE date_received IS NOT NULL
        GROUP BY 1
        ORDER BY 1
    """).fetchall()

    report = {
        "source_archive": str(ZIP_PATH.relative_to(ROOT)),
        "parquet_directory": str(OUTPUT_DIR.relative_to(ROOT)),
        "total_rows": overview[0],
        "unique_complaint_ids": overview[1],
        "duplicate_complaint_id_rows": duplicates,
        "earliest_date_received": str(overview[2]),
        "latest_date_received": str(overview[3]),
        "invalid_received_dates": overview[4],
        "missing_complaint_ids": overview[5],
        "missing_values": missing,
        "timely_response_distribution": [
            {"value": row[0], "records": row[1]} for row in target_rows
        ],
        "monthly_complaint_counts": [
            {"month": row[0], "complaints": row[1]} for row in monthly
        ],
        "chunk_count": chunk_count
    }

    json_path = DOCS_DIR / "cfpb_full_data_profile.json"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    md = [
        "# CFPB Full Dataset Profile",
        "",
        f"- Total records: {overview[0]:,}",
        f"- Unique complaint IDs: {overview[1]:,}",
        f"- Duplicate complaint ID rows: {duplicates:,}",
        f"- Date coverage: {overview[2]} to {overview[3]}",
        f"- Invalid received dates: {overview[4]:,}",
        f"- Missing complaint IDs: {overview[5]:,}",
        f"- Parquet chunks: {chunk_count}",
        "",
        "## Timely response target distribution",
        "",
        "| Target | Records |",
        "|---|---:|"
    ]

    for value, count in target_rows:
        md.append(f"| {value} | {count:,} |")

    md += [
        "",
        "## Missing values",
        "",
        "| Column | Missing |",
        "|---|---:|"
    ]

    for column, count in missing.items():
        md.append(f"| {column} | {count:,} |")

    md += [
        "",
        "## Monthly complaint counts",
        "",
        "| Month | Complaints |",
        "|---|---:|"
    ]

    for month, count in monthly:
        md.append(f"| {month} | {count:,} |")

    md += [
        "",
        "## Important data limitation",
        "",
        "This export does not contain a consumer complaint narrative column. "
        "It supports structured/tabular analysis, not narrative-based NLP.",
        ""
    ]

    md_path = DOCS_DIR / "cfpb_full_data_profile.md"
    md_path.write_text("\n".join(md), encoding="utf-8")

    print("\n========== FULL DATA QUALITY PROFILE ==========")
    print(f"Total rows: {overview[0]:,}")
    print(f"Unique complaint IDs: {overview[1]:,}")
    print(f"Duplicate ID rows: {duplicates:,}")
    print(f"Date coverage: {overview[2]} to {overview[3]}")
    print(f"Invalid received dates: {overview[4]:,}")
    print("\nTimely response distribution:")
    for value, count in target_rows:
        print(f"  {value}: {count:,}")

    print("\nReports created:")
    print(json_path)
    print(md_path)

    con.close()

if __name__ == "__main__":
    main()
