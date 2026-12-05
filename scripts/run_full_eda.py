from pathlib import Path
import json
import time
import duckdb
import pandas as pd
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "processed" / "cfpb_full"
DOCS = ROOT / "docs"
OUT = DOCS / "eda"
CHARTS = ROOT / "artifacts" / "eda"

for folder in [DOCS, OUT, CHARTS]:
    folder.mkdir(parents=True, exist_ok=True)

PARQUET = (DATA_DIR / "chunk_*.parquet").as_posix()
if not list(DATA_DIR.glob("chunk_*.parquet")):
    raise FileNotFoundError(f"No Parquet chunks found: {DATA_DIR}")

con = duckdb.connect()
con.execute("SET threads TO 4")
source = f"read_parquet('{PARQUET}')"

start = time.time()

print("=" * 65)
print("LEXAUDIT-BFSI | M3 FULL HISTORICAL EXPLORATORY DATA ANALYSIS")
print("=" * 65)

# ---------------------------------------------------------
# 1. Dataset size and schema
# ---------------------------------------------------------
print("\n[1/10] Inspecting dataset size and column types...")

overview = con.execute(f"""
SELECT
    COUNT(*) AS total_rows,
    COUNT(DISTINCT complaint_id) AS unique_complaint_ids,
    MIN(date_received) AS earliest_date,
    MAX(date_received) AS latest_date,
    COUNT(DISTINCT CAST(date_received AS DATE)) AS distinct_received_dates
FROM {source}
""").fetchdf().iloc[0].to_dict()

schema = con.execute(f"DESCRIBE SELECT * FROM {source}").fetchdf()
schema.to_csv(OUT / "column_schema.csv", index=False)

total = int(overview["total_rows"])
unique_ids = int(overview["unique_complaint_ids"])
duplicate_rows = total - unique_ids

# ---------------------------------------------------------
# 2. Missing-value analysis
# ---------------------------------------------------------
print("[2/10] Auditing missing values...")

columns = [
    "date_received", "product", "sub_product", "issue", "sub_issue",
    "company_public_response", "company", "state", "zip_code", "tags",
    "submitted_via", "date_sent_to_company",
    "company_response_to_consumer", "timely_response", "complaint_id"
]

missing_expr = ", ".join(
    f'COUNT(*) FILTER (WHERE "{c}" IS NULL) AS "{c}"'
    for c in columns
)

missing_raw = con.execute(
    f"SELECT {missing_expr} FROM {source}"
).fetchdf().iloc[0].to_dict()

missing_rows = []
for col, count in missing_raw.items():
    count = int(count)
    missing_rows.append({
        "column": col,
        "missing_count": count,
        "missing_percentage": round(count / total * 100, 4)
    })

missing_df = pd.DataFrame(missing_rows).sort_values(
    "missing_percentage", ascending=False
)
missing_df.to_csv(OUT / "missing_value_analysis.csv", index=False)

# ---------------------------------------------------------
# 3. Target distribution and imbalance
# ---------------------------------------------------------
print("[3/10] Inspecting target distribution...")

target = con.execute(f"""
SELECT
    COALESCE(timely_response, '[MISSING]') AS target,
    COUNT(*) AS records,
    ROUND(COUNT(*) * 100.0 / {total}, 4) AS percentage
FROM {source}
GROUP BY 1
ORDER BY records DESC
""").fetchdf()

target.to_csv(OUT / "target_distribution.csv", index=False)

# ---------------------------------------------------------
# 4. Date trends
# ---------------------------------------------------------
print("[4/10] Computing yearly and monthly trends...")

yearly = con.execute(f"""
SELECT
    EXTRACT(YEAR FROM date_received)::INTEGER AS year,
    COUNT(*) AS complaints,
    COUNT(*) FILTER (WHERE timely_response = 'No') AS untimely,
    COUNT(*) FILTER (WHERE timely_response = 'Yes') AS timely,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE timely_response = 'No')
        / NULLIF(COUNT(*), 0), 4
    ) AS untimely_percentage
FROM {source}
WHERE date_received IS NOT NULL
GROUP BY 1
ORDER BY 1
""").fetchdf()

monthly = con.execute(f"""
SELECT
    STRFTIME(date_received, '%Y-%m') AS month,
    COUNT(*) AS complaints,
    COUNT(*) FILTER (WHERE timely_response = 'No') AS untimely,
    COUNT(*) FILTER (WHERE timely_response = 'Yes') AS timely,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE timely_response = 'No')
        / NULLIF(COUNT(*), 0), 4
    ) AS untimely_percentage
FROM {source}
WHERE date_received IS NOT NULL
GROUP BY 1
ORDER BY 1
""").fetchdf()

yearly.to_csv(OUT / "yearly_complaint_trends.csv", index=False)
monthly.to_csv(OUT / "monthly_complaint_trends.csv", index=False)

# ---------------------------------------------------------
# 5. Product distribution
# ---------------------------------------------------------
print("[5/10] Computing product distribution...")

products = con.execute(f"""
SELECT
    COALESCE(product, '[MISSING]') AS product,
    COUNT(*) AS complaints,
    COUNT(*) FILTER (WHERE timely_response = 'No') AS untimely,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE timely_response = 'No')
        / NULLIF(COUNT(*), 0), 4
    ) AS untimely_percentage
FROM {source}
GROUP BY 1
ORDER BY complaints DESC
""").fetchdf()

products.to_csv(OUT / "product_distribution.csv", index=False)

# ---------------------------------------------------------
# 6. Issue distribution
# ---------------------------------------------------------
print("[6/10] Computing issue distribution...")

issues = con.execute(f"""
SELECT
    COALESCE(product, '[MISSING]') AS product,
    COALESCE(issue, '[MISSING]') AS issue,
    COUNT(*) AS complaints,
    COUNT(*) FILTER (WHERE timely_response = 'No') AS untimely,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE timely_response = 'No')
        / NULLIF(COUNT(*), 0), 4
    ) AS untimely_percentage
FROM {source}
GROUP BY 1, 2
ORDER BY complaints DESC
LIMIT 100
""").fetchdf()

issues.to_csv(OUT / "top_issue_distribution.csv", index=False)

# ---------------------------------------------------------
# 7. Company distribution
# ---------------------------------------------------------
print("[7/10] Computing company distribution...")

companies = con.execute(f"""
SELECT
    company,
    COUNT(*) AS complaints,
    COUNT(*) FILTER (WHERE timely_response = 'No') AS untimely,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE timely_response = 'No')
        / NULLIF(COUNT(*), 0), 4
    ) AS untimely_percentage
FROM {source}
GROUP BY company
ORDER BY complaints DESC
LIMIT 100
""").fetchdf()

companies.to_csv(OUT / "top_company_distribution.csv", index=False)

# ---------------------------------------------------------
# 8. Categorical cardinality
# ---------------------------------------------------------
print("[8/10] Computing categorical cardinality...")

categorical = [
    "product", "sub_product", "issue", "sub_issue",
    "company", "state", "submitted_via", "tags"
]

cardinality = []
for col in categorical:
    row = con.execute(f"""
        SELECT COUNT(DISTINCT "{col}") AS unique_values
        FROM {source}
        WHERE "{col}" IS NOT NULL
    """).fetchone()
    cardinality.append({
        "column": col,
        "unique_values": int(row[0])
    })

cardinality_df = pd.DataFrame(cardinality)
cardinality_df.to_csv(OUT / "categorical_cardinality.csv", index=False)

# ---------------------------------------------------------
# 9. Leakage and prediction-time audit
# ---------------------------------------------------------
print("[9/10] Creating prediction-time and leakage assessment...")

leakage = [
    {
        "field": "timely_response",
        "assessment": "TARGET",
        "reason": "This is the candidate historical outcome label. Never use it as an input feature."
    },
    {
        "field": "date_sent_to_company",
        "assessment": "EXCLUDE FROM INTAKE MODEL",
        "reason": "A routing/processing date that may only be known after complaint submission."
    },
    {
        "field": "company_response_to_consumer",
        "assessment": "EXCLUDE FROM INTAKE MODEL",
        "reason": "Records the company's response outcome and is not available at complaint intake."
    },
    {
        "field": "company_public_response",
        "assessment": "EXCLUDE FROM INTAKE MODEL",
        "reason": "A response-related field recorded during or after complaint processing."
    },
    {
        "field": "complaint_id",
        "assessment": "EXCLUDE",
        "reason": "Identifier, not a legitimate predictive feature."
    },
    {
        "field": "date_received",
        "assessment": "CONDITIONAL FEATURE",
        "reason": "Available at intake; derive calendar features only, and validate temporal drift."
    },
    {
        "field": "product",
        "assessment": "POTENTIAL INTAKE FEATURE",
        "reason": "Complaint classification field; confirm its availability at prediction time."
    },
    {
        "field": "sub_product",
        "assessment": "POTENTIAL INTAKE FEATURE",
        "reason": "Complaint classification field; audit missingness and category drift."
    },
    {
        "field": "issue",
        "assessment": "POTENTIAL INTAKE FEATURE",
        "reason": "Complaint classification field; confirm intake-time availability."
    },
    {
        "field": "sub_issue",
        "assessment": "POTENTIAL INTAKE FEATURE",
        "reason": "Complaint classification field; audit missingness and category drift."
    },
    {
        "field": "company",
        "assessment": "CONDITIONAL FEATURE",
        "reason": "Potentially available at intake, but may create company memorization and historical drift."
    },
    {
        "field": "state",
        "assessment": "CONDITIONAL FEATURE",
        "reason": "Geographic information; assess privacy, fairness and subgroup performance."
    },
    {
        "field": "zip_code",
        "assessment": "EXCLUDE INITIALLY",
        "reason": "Fine-grained geographic information introduces privacy and geographic-bias concerns."
    },
    {
        "field": "tags",
        "assessment": "EXCLUDE PENDING PROVENANCE",
        "reason": "Timing and meaning of tags are not established; do not assume they are available at intake."
    },
    {
        "field": "submitted_via",
        "assessment": "CONDITIONAL FEATURE",
        "reason": "Submission channel may be known at intake; confirm source semantics."
    }
]

leakage_df = pd.DataFrame(leakage)
leakage_df.to_csv(OUT / "feature_leakage_assessment.csv", index=False)

# ---------------------------------------------------------
# 10. Charts from actual data
# ---------------------------------------------------------
print("[10/10] Generating charts...")

plt.figure(figsize=(13, 5))
plt.plot(monthly["month"], monthly["complaints"])
plt.title("Monthly CFPB Complaint Volume")
plt.xlabel("Month")
plt.ylabel("Number of complaints")
plt.xticks(rotation=60)
plt.tight_layout()
plt.savefig(CHARTS / "monthly_complaint_volume.png", dpi=160)
plt.close()

plt.figure(figsize=(11, 5))
plt.bar(yearly["year"].astype(str), yearly["complaints"])
plt.title("Annual CFPB Complaint Volume")
plt.xlabel("Year")
plt.ylabel("Number of complaints")
plt.xticks(rotation=45)
plt.tight_layout()
plt.savefig(CHARTS / "yearly_complaint_volume.png", dpi=160)
plt.close()

plot_products = products.head(12).sort_values("complaints")
plt.figure(figsize=(11, 6))
plt.barh(plot_products["product"], plot_products["complaints"])
plt.title("Top Complaint Products")
plt.xlabel("Number of complaints")
plt.ylabel("Product")
plt.tight_layout()
plt.savefig(CHARTS / "top_products.png", dpi=160)
plt.close()

plt.figure(figsize=(11, 5))
plt.plot(yearly["year"], yearly["untimely_percentage"], marker="o")
plt.title("Historical Untimely Response Percentage")
plt.xlabel("Year")
plt.ylabel("Untimely responses (%)")
plt.tight_layout()
plt.savefig(CHARTS / "untimely_response_by_year.png", dpi=160)
plt.close()

# ---------------------------------------------------------
# Consolidated JSON and Markdown report
# ---------------------------------------------------------
target_records = target.to_dict(orient="records")

report = {
    "project": "LexAudit-BFSI",
    "milestone": "M3 - Exploratory Data Analysis",
    "generated_at": pd.Timestamp.now().isoformat(),
    "source": "data/processed/cfpb_full/chunk_*.parquet",
    "dataset": {
        "total_records": total,
        "unique_complaint_ids": unique_ids,
        "duplicate_id_rows": duplicate_rows,
        "earliest_date": str(overview["earliest_date"]),
        "latest_date": str(overview["latest_date"]),
        "distinct_received_dates": int(overview["distinct_received_dates"])
    },
    "target_distribution": target_records,
    "missing_values": missing_rows,
    "yearly_records": yearly.to_dict(orient="records"),
    "product_top_20": products.head(20).to_dict(orient="records"),
    "issue_top_20": issues.head(20).to_dict(orient="records"),
    "company_top_20": companies.head(20).to_dict(orient="records"),
    "categorical_cardinality": cardinality,
    "leakage_assessment": leakage
}

json_path = OUT / "eda_summary.json"
json_path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")

md = [
    "# LexAudit-BFSI — Milestone 3: Exploratory Data Analysis",
    "",
    "## 1. Dataset overview",
    "",
    f"- Total records: {total:,}",
    f"- Unique complaint IDs: {unique_ids:,}",
    f"- Duplicate complaint ID rows: {duplicate_rows:,}",
    f"- Earliest received date: {overview['earliest_date']}",
    f"- Latest received date: {overview['latest_date']}",
    f"- Distinct received dates: {int(overview['distinct_received_dates']):,}",
    "",
    "## 2. Column schema",
    "",
    "| Column | Type |",
    "|---|---|"
]

for _, row in schema.iterrows():
    md.append(f"| {row['column_name']} | {row['column_type']} |")

md += [
    "",
    "## 3. Missing-value analysis",
    "",
    "| Column | Missing records | Missing % |",
    "|---|---:|---:|"
]

for row in missing_rows:
    md.append(
        f"| {row['column']} | {row['missing_count']:,} | "
        f"{row['missing_percentage']:.4f}% |"
    )

md += [
    "",
    "## 4. Candidate target distribution",
    "",
    "| Target | Records | Percentage |",
    "|---|---:|---:|"
]

for row in target_records:
    md.append(
        f"| {row['target']} | {row['records']:,} | "
        f"{row['percentage']:.4f}% |"
    )

md += [
    "",
    "## 5. Yearly complaint and outcome trends",
    "",
    "| Year | Complaints | Untimely | Untimely % |",
    "|---:|---:|---:|---:|"
]

for _, row in yearly.iterrows():
    md.append(
        f"| {int(row['year'])} | {int(row['complaints']):,} | "
        f"{int(row['untimely']):,} | {row['untimely_percentage']:.4f}% |"
    )

md += [
    "",
    "## 6. Product distribution — top 20",
    "",
    "| Product | Complaints | Untimely | Untimely % |",
    "|---|---:|---:|---:|"
]

for _, row in products.head(20).iterrows():
    md.append(
        f"| {row['product']} | {int(row['complaints']):,} | "
        f"{int(row['untimely']):,} | {row['untimely_percentage']:.4f}% |"
    )

md += [
    "",
    "## 7. Issue distribution — top 20",
    "",
    "| Product | Issue | Complaints | Untimely % |",
    "|---|---|---:|---:|"
]

for _, row in issues.head(20).iterrows():
    md.append(
        f"| {row['product']} | {row['issue']} | "
        f"{int(row['complaints']):,} | {row['untimely_percentage']:.4f}% |"
    )

md += [
    "",
    "## 8. Company distribution — top 20",
    "",
    "| Company | Complaints | Untimely | Untimely % |",
    "|---|---:|---:|---:|"
]

for _, row in companies.head(20).iterrows():
    md.append(
        f"| {row['company']} | {int(row['complaints']):,} | "
        f"{int(row['untimely']):,} | {row['untimely_percentage']:.4f}% |"
    )

md += [
    "",
    "## 9. Categorical cardinality",
    "",
    "| Column | Distinct non-null values |",
    "|---|---:|"
]

for row in cardinality:
    md.append(f"| {row['column']} | {row['unique_values']:,} |")

md += [
    "",
    "## 10. Prediction-time and leakage assessment",
    "",
    "| Field | Assessment | Reason |",
    "|---|---|---|"
]

for row in leakage:
    reason = row["reason"].replace("|", "/")
    md.append(
        f"| {row['field']} | {row['assessment']} | {reason} |"
    )

md += [
    "",
    "## 11. Visualizations",
    "",
    "- `monthly_complaint_volume.png`",
    "- `yearly_complaint_volume.png`",
    "- `top_products.png`",
    "- `untimely_response_by_year.png`",
    "",
    "## 12. Interpretation and limitations",
    "",
    "- This is an observational complaint database, not a representative sample of all consumer experiences.",
    "- The target is a historical company-response outcome, not a legal violation label.",
    "- Historical volume and outcome rates may change over time.",
    "- The latest calendar month may be incomplete.",
    "- Company identity may introduce memorization and temporal drift.",
    "- Fields recorded after complaint intake must not be used for intake-time prediction.",
    "- Narrative-based analysis is not supported by this 15-column export.",
    "- Product and issue associations are descriptive and do not establish causation.",
    "",
    "All statistics above are computed from the ingested CFPB Parquet dataset.",
    ""
]

md_path = OUT / "eda_report.md"
md_path.write_text("\n".join(md), encoding="utf-8")

print("\n" + "=" * 65)
print("M3 EDA COMPLETE")
print("=" * 65)
print(f"Records: {total:,}")
print(f"Unique complaint IDs: {unique_ids:,}")
print(f"Duplicate ID rows: {duplicate_rows:,}")
print(f"Date range: {overview['earliest_date']} to {overview['latest_date']}")
print("\nTarget distribution:")
print(target.to_string(index=False))
print("\nTop products:")
print(products.head(10).to_string(index=False))
print("\nYearly trends:")
print(yearly.to_string(index=False))
print("\nReports:")
print(md_path)
print(json_path)
print(f"Detailed CSV reports: {OUT}")
print(f"Charts: {CHARTS}")
print(f"Elapsed minutes: {(time.time() - start) / 60:.2f}")

con.close()
