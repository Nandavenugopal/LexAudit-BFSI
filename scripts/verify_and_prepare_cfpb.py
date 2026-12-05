import csv
import json
import zipfile
from pathlib import Path
from datetime import datetime

import duckdb


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_DIR = ROOT / "data" / "raw" / "cfpb_archive"
EXTRACT_DIR = ARCHIVE_DIR / "august_2026"
PROCESSED_DIR = ROOT / "data" / "processed"
REPORT_DIR = ROOT / "docs"

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)

print("\n========== CFPB DATA VERIFICATION ==========\n")

# ---------------------------------------------------------
# 1. Locate and inspect the official ZIP archive
# ---------------------------------------------------------
archives = list(ARCHIVE_DIR.glob("*.zip"))

if not archives:
    raise FileNotFoundError(
        f"No ZIP archive found in {ARCHIVE_DIR}"
    )

archive = max(archives, key=lambda p: p.stat().st_size)

print(f"Archive: {archive.name}")
print(f"Archive size: {archive.stat().st_size:,} bytes")

with zipfile.ZipFile(archive, "r") as z:
    members = z.infolist()

    print("\nFiles inside ZIP:")
    for member in members:
        print(f"  {member.filename} ({member.file_size:,} bytes)")

    EXTRACT_DIR.mkdir(parents=True, exist_ok=True)

    # Extract only if the destination does not already contain files.
    existing = [p for p in EXTRACT_DIR.rglob("*") if p.is_file()]
    if not existing:
        z.extractall(EXTRACT_DIR)
        print("\nArchive extracted.")

# ---------------------------------------------------------
# 2. Find the actual data file
# ---------------------------------------------------------
files = [
    p for p in EXTRACT_DIR.rglob("*")
    if p.is_file() and p.suffix.lower() not in {".zip", ".pdf"}
]

if not files:
    raise FileNotFoundError(
        f"No extracted data files found under {EXTRACT_DIR}"
    )

print("\nExtracted files:")
for file in files:
    print(f"  {file.relative_to(ROOT)} ({file.stat().st_size:,} bytes)")

csv_candidates = [
    p for p in files
    if p.suffix.lower() in {".csv", ".txt"}
]

# CFPB exports are generally CSV. If the archive has no extension,
# use the largest extracted file and let DuckDB inspect its contents.
source_file = (
    max(csv_candidates, key=lambda p: p.stat().st_size)
    if csv_candidates
    else max(files, key=lambda p: p.stat().st_size)
)

print(f"\nSelected source file: {source_file.name}")

# ---------------------------------------------------------
# 3. Inspect the header using Python's CSV reader
# ---------------------------------------------------------
header = None
for encoding in ("utf-8-sig", "utf-8", "cp1252"):
    try:
        with source_file.open(
            "r", encoding=encoding, newline=""
        ) as f:
            sample = f.read(65536)
            f.seek(0)

            try:
                dialect = csv.Sniffer().sniff(
                    sample, delimiters=",\t;|"
                )
            except csv.Error:
                dialect = csv.excel

            reader = csv.reader(f, dialect)
            header = next(reader)
        break
    except UnicodeDecodeError:
        continue

if not header:
    raise RuntimeError(
        "Could not read the data file header. "
        "The archive may contain a non-CSV format."
    )

print("\nACTUAL DATASET COLUMNS:")
for index, name in enumerate(header, start=1):
    print(f"{index:>3}. {name}")

# ---------------------------------------------------------
# 4. Load the CSV as text in DuckDB
#    This preserves original values and avoids premature
#    assumptions about data types.
# ---------------------------------------------------------
def sql_string(value):
    return "'" + str(value).replace("'", "''") + "'"

source_sql = sql_string(str(source_file.resolve()))

con = duckdb.connect()

print("\nReading source data...")
con.execute(f"""
    CREATE OR REPLACE VIEW cfpb_source AS
    SELECT *
    FROM read_csv_auto(
        {source_sql},
        header = true,
        all_varchar = true,
        sample_size = 100000,
        ignore_errors = false
    )
""")

row_count = con.execute(
    "SELECT COUNT(*) FROM cfpb_source"
).fetchone()[0]

columns = [
    row[0] for row in con.execute(
        "DESCRIBE SELECT * FROM cfpb_source"
    ).fetchall()
]

print(f"\nTOTAL ROWS: {row_count:,}")
print(f"TOTAL COLUMNS: {len(columns)}")

# ---------------------------------------------------------
# 5. Profile missing values and sample values
# ---------------------------------------------------------
profile = []

for column in columns:
    quoted = '"' + column.replace('"', '""') + '"'

    missing_count = con.execute(f"""
        SELECT COUNT(*)
        FROM cfpb_source
        WHERE {quoted} IS NULL
           OR TRIM(CAST({quoted} AS VARCHAR)) = ''
    """).fetchone()[0]

    samples = con.execute(f"""
        SELECT DISTINCT CAST({quoted} AS VARCHAR)
        FROM cfpb_source
        WHERE {quoted} IS NOT NULL
          AND TRIM(CAST({quoted} AS VARCHAR)) <> ''
        LIMIT 5
    """).fetchall()

    profile.append({
        "column": column,
        "missing_count": missing_count,
        "missing_percent": round(
            missing_count * 100 / row_count, 2
        ) if row_count else 0,
        "sample_values": [str(x[0])[:160] for x in samples],
    })

# ---------------------------------------------------------
# 6. Identify possible ID, date and outcome fields
# ---------------------------------------------------------
lower_columns = {c: c.lower() for c in columns}

id_candidates = [
    c for c in columns
    if any(word in lower_columns[c] for word in
           ("complaint id", "complaint_id", "case id", "record id"))
]

date_candidates = [
    c for c in columns
    if any(word in lower_columns[c] for word in
           ("date", "time", "received", "sent", "response"))
]

target_keywords = (
    "timely", "untimely", "monetary relief", "relief",
    "response", "dispute", "resolution", "closed",
    "company response", "consumer"
)

target_candidates = [
    c for c in columns
    if any(word in lower_columns[c] for word in target_keywords)
]

# Fields that may be unavailable at prediction time or may
# reveal the outcome. These are warnings, not automatic exclusions.
leakage_warning_keywords = (
    "date sent to company",
    "company response",
    "timely response",
    "monetary relief",
    "response date",
    "date closed",
    "resolution"
)

leakage_warning_fields = [
    c for c in columns
    if any(word in lower_columns[c]
           for word in leakage_warning_keywords)
]

id_profile = []
for column in id_candidates:
    quoted = '"' + column.replace('"', '""') + '"'

    result = con.execute(f"""
        SELECT
            COUNT(DISTINCT {quoted}),
            COUNT(*) FILTER (
                WHERE {quoted} IS NOT NULL
                  AND TRIM(CAST({quoted} AS VARCHAR)) <> ''
            )
        FROM cfpb_source
    """).fetchone()

    id_profile.append({
        "column": column,
        "distinct_non_null": result[0],
        "non_empty_rows": result[1],
        "possible_duplicates": result[1] - result[0],
    })

# ---------------------------------------------------------
# 7. Save prepared Parquet data
# ---------------------------------------------------------
parquet_path = PROCESSED_DIR / "cfpb_august_2026.parquet"
parquet_sql = sql_string(str(parquet_path.resolve()))

con.execute(f"""
    COPY cfpb_source
    TO {parquet_sql}
    (FORMAT PARQUET, COMPRESSION ZSTD)
""")

parquet_size = parquet_path.stat().st_size

# ---------------------------------------------------------
# 8. Save machine-readable profile
# ---------------------------------------------------------
report = {
    "generated_at": datetime.now().isoformat(timespec="seconds"),
    "source_archive": str(archive.relative_to(ROOT)),
    "source_file": str(source_file.relative_to(ROOT)),
    "source_file_bytes": source_file.stat().st_size,
    "row_count": row_count,
    "column_count": len(columns),
    "columns": columns,
    "column_profile": profile,
    "possible_id_fields": id_profile,
    "date_related_fields": date_candidates,
    "possible_target_fields_for_review": target_candidates,
    "fields_requiring_leakage_review": leakage_warning_fields,
    "prepared_parquet": str(parquet_path.relative_to(ROOT)),
    "prepared_parquet_bytes": parquet_size,
}

profile_path = REPORT_DIR / "cfpb_data_profile.json"
profile_path.write_text(
    json.dumps(report, indent=2, ensure_ascii=False),
    encoding="utf-8"
)

# ---------------------------------------------------------
# 9. Generate data dictionary
# ---------------------------------------------------------
dictionary_lines = [
    "# CFPB August 2026 Data Dictionary",
    "",
    f"- Source archive: `{archive.name}`",
    f"- Source file: `{source_file.name}`",
    f"- Rows: {row_count:,}",
    f"- Columns: {len(columns)}",
    "",
    "| Column | Missing rows | Missing % | Sample values |",
    "|---|---:|---:|---|",
]

for item in profile:
    samples = "; ".join(item["sample_values"]).replace("|", "/")
    dictionary_lines.append(
        f"| {item['column']} | {item['missing_count']:,} "
        f"| {item['missing_percent']}% | {samples} |"
    )

dictionary_lines += [
    "",
    "## Possible record identifiers",
    "",
]

if id_profile:
    for item in id_profile:
        dictionary_lines.append(
            f"- `{item['column']}`: "
            f"{item['distinct_non_null']:,} distinct non-null values; "
            f"{item['possible_duplicates']:,} possible duplicates."
        )
else:
    dictionary_lines.append(
        "- No obvious complaint identifier was detected by column name."
    )

dictionary_lines += [
    "",
    "## Date-related columns",
    "",
]

dictionary_lines.extend(
    [f"- `{c}`" for c in date_candidates] or ["- None detected."]
)

(REPORT_DIR / "data_dictionary.md").write_text(
    "\n".join(dictionary_lines),
    encoding="utf-8"
)

# ---------------------------------------------------------
# 10. Generate source and target-review report
# ---------------------------------------------------------
source_lines = [
    "# CFPB Data Source Verification Report",
    "",
    "## Dataset summary",
    "",
    f"- Source archive: `{archive.name}`",
    f"- Source file: `{source_file.name}`",
    f"- Total records: {row_count:,}",
    f"- Total columns: {len(columns)}",
    f"- Prepared Parquet: `{parquet_path.relative_to(ROOT)}`",
    "",
    "## Possible prediction target fields — review required",
    "",
]

source_lines.extend(
    [f"- `{c}`" for c in target_candidates]
    if target_candidates else
    ["No likely target columns were detected automatically."]
)

source_lines += [
    "",
    "These are candidates based on column names only. "
    "They are not approved ML targets.",
    "",
    "## Fields requiring leakage review",
    "",
]

source_lines.extend(
    [f"- `{c}`" for c in leakage_warning_fields]
    if leakage_warning_fields else
    ["No obvious leakage-warning fields were detected by name."]
)

source_lines += [
    "",
    "## Important modelling safeguards",
    "",
    "- Do not interpret complaint volume as population-wide prevalence.",
    "- Do not treat a complaint outcome as proof of a legal violation.",
    "- Select a target only after inspecting its values and business meaning.",
    "- Exclude information that would not be available at prediction time.",
    "- Use chronological train, validation and test splits.",
    "- Keep source records unchanged; use the Parquet file for analysis.",
    "- This report profiles the downloaded archive; it does not establish "
      "that every historical CFPB complaint is represented.",
    "",
]

(REPORT_DIR / "data_source_report.md").write_text(
    "\n".join(source_lines),
    encoding="utf-8"
)

con.close()

print("\n========== COMPLETED ==========")
print(f"Rows: {row_count:,}")
print(f"Columns: {len(columns)}")
print(f"Parquet: {parquet_path}")
print(f"Parquet size: {parquet_size:,} bytes")
print(f"Data dictionary: {REPORT_DIR / 'data_dictionary.md'}")
print(f"Source report: {REPORT_DIR / 'data_source_report.md'}")
print(f"JSON profile: {profile_path}")
print("\nReview the actual target candidates before model training.")
