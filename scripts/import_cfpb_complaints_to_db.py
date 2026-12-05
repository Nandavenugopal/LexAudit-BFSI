import sys
import csv
import io
import json
import time
import traceback
from pathlib import Path
from datetime import datetime, date

import pyarrow.dataset as ds
import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.db.session import engine

DATA_DIR = ROOT / "data" / "processed" / "cfpb_full"
BATCH_SIZE = 20000
LOG_PATH = ROOT / "artifacts" / "CFPB_IMPORT_RESULT.txt"

FIELDS = [
    "date_received", "product", "sub_product", "issue",
    "sub_issue", "company_public_response", "company",
    "state", "zip_code", "tags", "submitted_via",
    "date_sent_to_company", "company_response_to_consumer",
    "timely_response", "complaint_id",
]

def log(message):
    print(message, flush=True)

def date_value(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return date.fromisoformat(str(value)[:10]).isoformat()

def json_value(record):
    payload = {}
    for key in FIELDS:
        value = record.get(key)
        if isinstance(value, (datetime, date)):
            value = value.isoformat()
        payload[key] = value
    return json.dumps(
        payload, ensure_ascii=False, default=str,
        separators=(",", ":"), allow_nan=False
    )

def main():
    files = sorted(DATA_DIR.glob("chunk_*.parquet"))
    if not files:
        raise FileNotFoundError(f"No Parquet files in {DATA_DIR}")

    log("========== CFPB IMPORT RECOVERY ==========")
    log(f"Parquet files: {len(files)}")
    log(f"Batch size: {BATCH_SIZE}")

    # Preflight the identifier length against the database model.
    duck = duckdb.connect()
    source_glob = (DATA_DIR / "chunk_*.parquet").as_posix()
    bad_ids = duck.execute(f"""
        SELECT COUNT(*)
        FROM read_parquet('{source_glob}')
        WHERE complaint_id IS NOT NULL
          AND LENGTH(TRIM(complaint_id)) > 150
    """).fetchone()[0]
    source_count = duck.execute(f"""
        SELECT COUNT(*)
        FROM read_parquet('{source_glob}')
    """).fetchone()[0]
    duck.close()

    log(f"Source records: {source_count:,}")
    log(f"IDs longer than database limit: {bad_ids:,}")

    if bad_ids:
        raise RuntimeError(
            "Some complaint IDs exceed the database external_id limit. "
            "Import stopped before changing the database."
        )

    dataset = ds.dataset([str(p) for p in files], format="parquet")
    scanner = dataset.scanner(
        columns=FIELDS,
        batch_size=BATCH_SIZE,
        use_threads=True
    )

    connection = engine.raw_connection()
    cursor = connection.cursor()

    started = time.time()
    inserted_total = 0
    read_total = 0
    missing_ids = 0
    duplicate_total = 0
    batch_number = 0

    try:
        cursor.execute("""
            CREATE TEMP TABLE complaint_import_stage (
                external_id TEXT,
                date_received DATE,
                product TEXT,
                issue TEXT,
                company TEXT,
                state TEXT,
                raw_payload TEXT
            ) ON COMMIT PRESERVE ROWS
        """)
        connection.commit()

        cursor.execute("SELECT COUNT(*) FROM complaints")
        initial_count = cursor.fetchone()[0]
        log(f"Existing complaint records: {initial_count:,}")

        for record_batch in scanner.to_batches():
            batch_number += 1
            records = record_batch.to_pylist()
            read_total += len(records)

            buffer = io.StringIO()
            writer = csv.writer(buffer, lineterminator="\n")
            valid = 0

            for record in records:
                raw_id = record.get("complaint_id")
                complaint_id = str(raw_id).strip() if raw_id is not None else ""

                if not complaint_id:
                    missing_ids += 1
                    continue

                received = date_value(record.get("date_received"))

                # Keep full original values in raw_payload.
                # Fit dedicated model columns to their declared lengths.
                writer.writerow([
                    complaint_id,
                    received,
                    (record.get("product") or "")[:255] or None,
                    (record.get("issue") or "")[:500] or None,
                    (record.get("company") or "")[:500] or None,
                    (record.get("state") or "")[:20] or None,
                    json_value(record),
                ])
                valid += 1

            if valid:
                buffer.seek(0)
                cursor.execute("TRUNCATE complaint_import_stage")

                cursor.copy_expert("""
                    COPY complaint_import_stage (
                        external_id, date_received, product,
                        issue, company, state, raw_payload
                    )
                    FROM STDIN
                    WITH (FORMAT CSV, NULL '')
                """, buffer)

                cursor.execute("""
                    INSERT INTO complaints (
                        external_id, date_received, product,
                        issue, company, state, raw_payload
                    )
                    SELECT
                        external_id,
                        date_received,
                        product,
                        issue,
                        company,
                        state,
                        raw_payload::json
                    FROM complaint_import_stage
                    ON CONFLICT (external_id) DO NOTHING
                """)

                inserted_now = cursor.rowcount
                inserted_total += inserted_now
                duplicate_total += valid - inserted_now
                connection.commit()

            log(
                f"Batch {batch_number:04d} | "
                f"Read {read_total:,}/{source_count:,} | "
                f"Inserted this run {inserted_total:,} | "
                f"Duplicates skipped {duplicate_total:,} | "
                f"Missing IDs {missing_ids:,} | "
                f"Elapsed {(time.time()-started)/60:.1f} min"
            )

        log("Updating PostgreSQL statistics...")
        cursor.execute("ANALYZE complaints")
        connection.commit()

        cursor.execute("SELECT COUNT(*) FROM complaints")
        final_count = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COUNT(*)
            FROM complaints
            WHERE external_id IS NULL
        """)
        null_ids = cursor.fetchone()[0]

        log("")
        log("========== FINAL IMPORT REPORT ==========")
        log(f"Initial database count: {initial_count:,}")
        log(f"Source records read: {read_total:,}")
        log(f"New records inserted this run: {inserted_total:,}")
        log(f"Existing duplicates skipped: {duplicate_total:,}")
        log(f"Records missing complaint ID: {missing_ids:,}")
        log(f"Final database count: {final_count:,}")
        log(f"Records with null external ID: {null_ids:,}")
        log(f"Elapsed minutes: {(time.time()-started)/60:.2f}")

        if final_count < initial_count:
            raise RuntimeError("Database count unexpectedly decreased.")

        if final_count == 0:
            raise RuntimeError("No complaint records found after import.")

        log("RESULT: IMPORT VERIFIED")

    except Exception:
        connection.rollback()
        log("")
        log("========== PYTHON TRACEBACK ==========")
        log(traceback.format_exc())
        raise

    finally:
        cursor.close()
        connection.close()

if __name__ == "__main__":
    main()
