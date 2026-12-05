import csv
import json
from pathlib import Path

source = Path("artifacts/retrieval/m12/m12_section_label_review.json")
output = Path("artifacts/retrieval/m12/m12_section_review.csv")

if not source.is_file():
    raise FileNotFoundError(f"Review JSON not found: {source}")

sections = json.loads(source.read_text(encoding="utf-8"))

fields = [
    "cfr_citation",
    "regulation",
    "section_heading",
    "chunk_count",
    "snapshot_date",
    "effective_date",
    "source_url",
    "full_source_content",
    "review_status",
    "heading_matches_content",
    "review_notes",
]

with output.open("w", newline="", encoding="utf-8-sig") as f:
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()

    for item in sections:
        writer.writerow({
            "cfr_citation": item.get("cfr_citation", ""),
            "regulation": item.get("regulation", ""),
            "section_heading": item.get("section_heading", ""),
            "chunk_count": item.get("chunk_count", 0),
            "snapshot_date": item.get("snapshot_date", ""),
            "effective_date": item.get("effective_date", ""),
            "source_url": item.get("source_url", ""),
            "full_source_content": item.get("content", ""),
            "review_status": "NOT_REVIEWED",
            "heading_matches_content": "",
            "review_notes": "",
        })

print("========== M12 REVIEW SHEET ==========")
print("Sections exported:", len(sections))
print("Output:", output)
print("Size:", output.stat().st_size, "bytes")
print("Encoding: UTF-8 with BOM (Excel compatible)")
