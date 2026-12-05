import json
from pathlib import Path
from collections import defaultdict

source = Path("data/regulatory/processed/ecfr_regulatory_chunks.jsonl")
output_dir = Path("artifacts/retrieval/m12")
docs_dir = Path("docs/retrieval")

output_dir.mkdir(parents=True, exist_ok=True)
docs_dir.mkdir(parents=True, exist_ok=True)

sections = defaultdict(list)

with source.open("r", encoding="utf-8") as f:
    for line_number, line in enumerate(f, start=1):
        if not line.strip():
            continue

        chunk = json.loads(line)
        citation = chunk.get("cfr_citation")

        if not citation:
            continue

        sections[citation].append(chunk)

review = []

for citation, chunks in sorted(sections.items()):
    first = chunks[0]

    content_parts = []
    seen_content = set()

    for chunk in chunks:
        content = chunk.get("content", "").strip()
        if content and content not in seen_content:
            seen_content.add(content)
            content_parts.append(content)

    full_content = "\n\n".join(content_parts)

    review.append({
        "cfr_citation": citation,
        "regulation": first.get("regulation_name"),
        "section_heading": first.get("section_heading"),
        "source_url": first.get("source_url"),
        "snapshot_date": first.get("snapshot_date"),
        "effective_date": first.get("effective_date"),
        "chunk_count": len(chunks),
        "content": full_content,
        "manual_query": "",
        "manually_verified_relevant": False,
        "review_notes": ""
    })

json_path = output_dir / "m12_section_label_review.json"
json_path.write_text(
    json.dumps(review, indent=2, ensure_ascii=False),
    encoding="utf-8"
)

lines = [
    "# M12 — Regulatory Section Label Review",
    "",
    f"Total sections: {len(review)}",
    "",
    "Review the actual source text before writing queries or approving relevance labels.",
    "Do not approve a section based only on its heading.",
    ""
]

for item in review:
    lines.extend([
        f"## {item['cfr_citation']}",
        "",
        f"**Heading:** {item['section_heading']}",
        f"**Regulation:** {item['regulation']}",
        f"**Chunks:** {item['chunk_count']}",
        f"**Source:** {item['source_url']}",
        "",
        item["content"],
        "",
        "**Manually verified query:**",
        "",
        "**Relevant label approved:** No",
        "",
        "---",
        ""
    ])

md_path = docs_dir / "m12_section_label_review.md"
md_path.write_text("\n".join(lines), encoding="utf-8")

print("========== M12 LABEL REVIEW EXPORT ==========")
print("Unique sections:", len(review))
print("JSON:", json_path, json_path.stat().st_size, "bytes")
print("Markdown:", md_path, md_path.stat().st_size, "bytes")

print("\n========== SECTION COUNTS BY REGULATION ==========")
counts = defaultdict(int)

for item in review:
    counts[item["regulation"]] += 1

for regulation, count in sorted(counts.items()):
    print(regulation, ":", count)

print("\n========== SAMPLE SOURCE CONTENT ==========")
for item in review:
    if item["cfr_citation"] in (
        "12 CFR 1005.4",
        "12 CFR 1005.6",
        "12 CFR 1005.7",
        "12 CFR 1005.11",
        "12 CFR 1022.43",
        "12 CFR 1022.42",
        "12 CFR 1026.13",
        "12 CFR 1026.17",
        "12 CFR 1026.18",
    ):
        print("\n", item["cfr_citation"], item["section_heading"])
        print(item["content"][:1000])

print("\nExport completed. Existing M12 benchmark was not modified.")
