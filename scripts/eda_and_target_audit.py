from pathlib import Path
from datetime import datetime
import json

import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[1]
PARQUET = ROOT / "data" / "processed" / "cfpb_august_2026.parquet"
PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "docs"
FIGURES = ROOT / "artifacts" / "eda"

FIGURES.mkdir(parents=True, exist_ok=True)
PROCESSED.mkdir(parents=True, exist_ok=True)
REPORTS.mkdir(parents=True, exist_ok=True)

if not PARQUET.exists():
    raise FileNotFoundError(f"Missing prepared dataset: {PARQUET}")

def sql_path(path):
    return "'" + str(path.resolve()).replace("\\", "/").replace("'", "''") + "'"

def q(identifier):
    return '"' + identifier.replace('"', '""') + '"'

con = duckdb.connect()
con.execute(f"""
    CREATE VIEW complaints AS
    SELECT * FROM read_parquet({sql_path(PARQUET)})
""")

print("\n========== CFPB EXPLORATORY DATA ANALYSIS ==========\n")

# 1. Dataset size and date coverage
total_rows = con.execute(
    "SELECT COUNT(*) FROM complaints"
).fetchone()[0]

date_stats = con.execute("""
    SELECT
        MIN(TRY_CAST("Date received" AS DATE)),
        MAX(TRY_CAST("Date received" AS DATE)),
        COUNT(*) FILTER (
            WHERE TRY_CAST("Date received" AS DATE) IS NULL
        )
    FROM complaints
""").fetchone()

print(f"Total complaints: {total_rows:,}")
print(f"Earliest complaint date: {date_stats[0]}")
print(f"Latest complaint date: {date_stats[1]}")
print(f"Invalid/missing received dates: {date_stats[2]:,}")

# 2. Target distribution
target_df = con.execute("""
    SELECT
        COALESCE(NULLIF(TRIM("Timely response?"), ''), '[MISSING]') AS label,
        COUNT(*) AS records
    FROM complaints
    GROUP BY 1
    ORDER BY records DESC
""").fetchdf()

print("\nTARGET DISTRIBUTION — Timely response?")
print(target_df.to_string(index=False))
target_df.to_csv(
    REPORTS / "target_distribution.csv", index=False
)

# 3. Response outcome distribution
response_df = con.execute("""
    SELECT
        COALESCE(
            NULLIF(TRIM("Company response to consumer"), ''),
            '[MISSING]'
        ) AS response_outcome,
        COUNT(*) AS records
    FROM complaints
    GROUP BY 1
    ORDER BY records DESC
""").fetchdf()

print("\nCOMPANY RESPONSE OUTCOMES")
print(response_df.to_string(index=False))
response_df.to_csv(
    REPORTS / "response_outcome_distribution.csv", index=False
)

# 4. Missing-value analysis
columns = [
    row[0] for row in
    con.execute("DESCRIBE SELECT * FROM complaints").fetchall()
]

missing_rows = []
for column in columns:
    missing = con.execute(f"""
        SELECT COUNT(*)
        FROM complaints
        WHERE {q(column)} IS NULL
           OR TRIM(CAST({q(column)} AS VARCHAR)) = ''
    """).fetchone()[0]

    missing_rows.append({
        "column": column,
        "missing_count": missing,
        "missing_percent": round(
            missing * 100 / total_rows, 3
        ) if total_rows else 0
    })

missing_df = __import__("pandas").DataFrame(missing_rows)
missing_df = missing_df.sort_values(
    "missing_percent", ascending=False
)
missing_df.to_csv(
    REPORTS / "missing_value_analysis.csv", index=False
)

print("\nMISSING VALUE ANALYSIS")
print(missing_df.to_string(index=False))

# 5. Category distributions
category_columns = [
    "Product",
    "Sub-product",
    "Issue",
    "Sub-issue",
    "State",
    "Submitted via",
    "Company",
]

category_results = {}

for column in category_columns:
    if column not in columns:
        continue

    result = con.execute(f"""
        SELECT
            COALESCE(NULLIF(TRIM({q(column)}), ''), '[MISSING]') AS category,
            COUNT(*) AS records
        FROM complaints
        GROUP BY 1
        ORDER BY records DESC
        LIMIT 25
    """).fetchdf()

    result.to_csv(
        REPORTS / f"top_{column.lower().replace(' ', '_')}.csv",
        index=False
    )

    distinct_count = con.execute(f"""
        SELECT COUNT(DISTINCT {q(column)})
        FROM complaints
        WHERE {q(column)} IS NOT NULL
          AND TRIM({q(column)}) <> ''
    """).fetchone()[0]

    category_results[column] = {
        "distinct_values": distinct_count,
        "top_categories": result.to_dict(orient="records")
    }

    print(f"\nTOP VALUES — {column}")
    print(result.head(10).to_string(index=False))
    print(f"Distinct non-empty values: {distinct_count:,}")

# 6. Monthly trend
monthly_df = con.execute("""
    SELECT
        STRFTIME(
            TRY_CAST("Date received" AS DATE), '%Y-%m'
        ) AS month,
        COUNT(*) AS complaints
    FROM complaints
    WHERE TRY_CAST("Date received" AS DATE) IS NOT NULL
    GROUP BY 1
    ORDER BY 1
""").fetchdf()

monthly_df.to_csv(
    REPORTS / "monthly_complaint_counts.csv", index=False
)

# 7. Complaint ID uniqueness
id_stats = con.execute("""
    SELECT
        COUNT(*) AS rows,
        COUNT(DISTINCT "Complaint ID") AS distinct_ids,
        COUNT(*) FILTER (
            WHERE "Complaint ID" IS NULL
               OR TRIM("Complaint ID") = ''
        ) AS missing_ids
    FROM complaints
""").fetchone()

# 8. Narrative availability
narrative_stats = con.execute("""
    SELECT
        COUNT(*) FILTER (
            WHERE "Consumer complaint narrative" IS NOT NULL
              AND TRIM("Consumer complaint narrative") <> ''
        ) AS available_narratives,
        COUNT(*) AS total
    FROM complaints
""").fetchone()

# 9. Check company and target relationship for leakage awareness
response_target_df = con.execute("""
    SELECT
        "Company response to consumer" AS response_outcome,
        "Timely response?" AS timely_response,
        COUNT(*) AS records
    FROM complaints
    GROUP BY 1, 2
    ORDER BY records DESC
""").fetchdf()

response_target_df.to_csv(
    REPORTS / "response_outcome_vs_timely_target.csv",
    index=False
)

# 10. Create charts
def save_bar(data, label_column, value_column, title, filename, limit=15):
    data = data.head(limit).iloc[::-1]

    plt.figure(figsize=(11, 7))
    plt.barh(
        data[label_column].astype(str),
        data[value_column]
    )
    plt.title(title)
    plt.xlabel("Number of complaints")
    plt.tight_layout()
    plt.savefig(FIGURES / filename, dpi=160)
    plt.close()

if not target_df.empty:
    save_bar(
        target_df, "label", "records",
        "Timely Response Target Distribution",
        "target_distribution.png", 20
    )

if not monthly_df.empty:
    plt.figure(figsize=(13, 6))
    plt.plot(
        monthly_df["month"],
        monthly_df["complaints"],
        marker="."
    )
    plt.title("Monthly CFPB Complaint Volume")
    plt.xlabel("Month")
    plt.ylabel("Number of complaints")
    plt.xticks(rotation=70)
    plt.tight_layout()
    plt.savefig(FIGURES / "monthly_complaints.png", dpi=160)
    plt.close()

for column, filename in [
    ("Product", "top_products.png"),
    ("Issue", "top_issues.png"),
]:
    csv_file = REPORTS / f"top_{column.lower()}.csv"
    if csv_file.exists():
        import pandas as pd
        data = pd.read_csv(csv_file)
        if not data.empty:
            save_bar(
                data, "category", "records",
                f"Top complaint {column.lower()} categories",
                filename, 15
            )

# 11. Prepare a candidate dataset for the timely-response model.
# This is not the final approved training set.
# Outcome-related fields, IDs, narratives, ZIP and tags are excluded.
candidate_path = PROCESSED / "ml_candidate_timely_response.parquet"

con.execute(f"""
    COPY (
        SELECT
            TRIM("Product") AS product,
            NULLIF(TRIM("Sub-product"), '') AS sub_product,
            TRIM("Issue") AS issue,
            NULLIF(TRIM("Sub-issue"), '') AS sub_issue,
            TRIM("Company") AS company,
            NULLIF(TRIM("State"), '') AS state,
            TRIM("Submitted via") AS submitted_via,
            EXTRACT(
                YEAR FROM TRY_CAST("Date received" AS DATE)
            )::INTEGER AS received_year,
            EXTRACT(
                MONTH FROM TRY_CAST("Date received" AS DATE)
            )::INTEGER AS received_month,
            EXTRACT(
                DOW FROM TRY_CAST("Date received" AS DATE)
            )::INTEGER AS received_day_of_week,
            CASE
                WHEN LOWER(TRIM("Timely response?")) = 'yes'
                    THEN 1
                WHEN LOWER(TRIM("Timely response?")) = 'no'
                    THEN 0
            END::INTEGER AS target_timely_response
        FROM complaints
        WHERE LOWER(TRIM("Timely response?")) IN ('yes', 'no')
          AND TRY_CAST("Date received" AS DATE) IS NOT NULL
    )
    TO {sql_path(candidate_path)}
    (FORMAT PARQUET, COMPRESSION ZSTD)
""")

candidate_stats = con.execute(f"""
    SELECT
        COUNT(*),
        COUNT(*) FILTER (WHERE target_timely_response = 1),
        COUNT(*) FILTER (WHERE target_timely_response = 0)
    FROM read_parquet({sql_path(candidate_path)})
""").fetchone()

# 12. Save machine-readable EDA summary
summary = {
    "generated_at": datetime.now().isoformat(timespec="seconds"),
    "source": str(PARQUET.relative_to(ROOT)),
    "total_rows": total_rows,
    "date_min": str(date_stats[0]),
    "date_max": str(date_stats[1]),
    "invalid_received_dates": date_stats[2],
    "complaint_id_rows": id_stats[0],
    "distinct_complaint_ids": id_stats[1],
    "missing_complaint_ids": id_stats[2],
    "narratives_available": narrative_stats[0],
    "narratives_missing": narrative_stats[1] - narrative_stats[0],
    "target_distribution": target_df.to_dict(orient="records"),
    "response_outcome_distribution": response_df.to_dict(orient="records"),
    "category_analysis": category_results,
    "candidate_dataset": str(candidate_path.relative_to(ROOT)),
    "candidate_rows": candidate_stats[0],
    "candidate_timely_yes": candidate_stats[1],
    "candidate_timely_no": candidate_stats[2],
}

(REPORTS / "eda_summary.json").write_text(
    json.dumps(summary, indent=2, default=str),
    encoding="utf-8"
)

# 13. Write readable EDA report
lines = [
    "# CFPB Exploratory Data Analysis",
    "",
    f"Generated: {summary['generated_at']}",
    "",
    "## Dataset overview",
    "",
    f"- Total records: {total_rows:,}",
    f"- Date coverage: {date_stats[0]} to {date_stats[1]}",
    f"- Invalid received dates: {date_stats[2]:,}",
    f"- Distinct complaint IDs: {id_stats[1]:,}",
    f"- Missing complaint IDs: {id_stats[2]:,}",
    f"- Available narratives: {narrative_stats[0]:,}",
    f"- Missing narratives: {narrative_stats[1] - narrative_stats[0]:,}",
    "",
    "## Timely response target distribution",
    "",
    target_df.to_markdown(index=False),
    "",
    "## Company response outcomes",
    "",
    response_df.to_markdown(index=False),
    "",
    "## Candidate model dataset",
    "",
    f"- Candidate records: {candidate_stats[0]:,}",
    f"- Timely response = Yes: {candidate_stats[1]:,}",
    f"- Timely response = No: {candidate_stats[2]:,}",
    f"- Candidate file: `{candidate_path.relative_to(ROOT)}`",
    "",
    "## Leakage controls",
    "",
    "- Excluded company response outcome.",
    "- Excluded date sent to company.",
    "- Excluded company public response.",
    "- Excluded narrative, ZIP code, tags and complaint ID.",
    "- Used only complaint intake categories, company, state, submission channel and received-date features.",
    "",
    "## Important limitations",
    "",
    "- The target must be checked for label meaning, balance and temporal stability.",
    "- Company identity may create memorization and generalization risks.",
    "- Use a chronological split before model training.",
    "- Do not claim that predictions establish regulatory violations.",
    "- CFPB complaint records are not a representative sample of all consumers.",
    "",
    "## Generated charts",
    "",
    "- `artifacts/eda/target_distribution.png`",
    "- `artifacts/eda/monthly_complaints.png`",
    "- `artifacts/eda/top_products.png`",
    "- `artifacts/eda/top_issues.png`",
]

(REPORTS / "eda_report.md").write_text(
    "\n".join(lines),
    encoding="utf-8"
)

con.close()

print("\n========== EDA COMPLETED ==========")
print(f"Source records: {total_rows:,}")
print(f"Target candidate records: {candidate_stats[0]:,}")
print(f"Target Yes: {candidate_stats[1]:,}")
print(f"Target No: {candidate_stats[2]:,}")
print(f"Candidate Parquet: {candidate_path}")
print(f"EDA report: {REPORTS / 'eda_report.md'}")
print(f"Summary JSON: {REPORTS / 'eda_summary.json'}")
print(f"Charts: {FIGURES}")
print("\nDo not train until target distribution and date coverage are reviewed.")
