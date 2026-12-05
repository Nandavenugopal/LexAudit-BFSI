import json
from pathlib import Path
from collections import Counter

BENCHMARK_PATH = Path("artifacts/retrieval/m12/m12_retrieval_benchmark.json")
SECTION_PATH = Path("artifacts/retrieval/m12/m12_section_label_review.json")

OUTPUT_JSON = Path("artifacts/retrieval/m12/m12_candidate_relevance_review.json")
OUTPUT_MD = Path("docs/retrieval/m12_candidate_relevance_review.md")

benchmark = json.loads(BENCHMARK_PATH.read_text(encoding="utf-8"))
sections = json.loads(SECTION_PATH.read_text(encoding="utf-8"))

section_lookup = {item["cfr_citation"]: item for item in sections}

if len(section_lookup) != len(sections):
    raise SystemExit("Duplicate CFR citations found in section review source.")

queries = benchmark.get("queries", [])
if not queries:
    raise SystemExit("No benchmark queries found.")

method_names = ("bm25", "dense", "hybrid")
review_records = []
missing_sections = []

for query_item in queries:
    query_id = query_item["id"]
    query_text = query_item["query"]
    rankings = query_item["rankings"]

    rank_maps = {}
    candidate_citations = set(query_item.get("relevant_sections", []))

    for method in method_names:
        method_result = rankings.get(method)
        if method_result is None:
            raise SystemExit(f"{query_id}: missing method '{method}'.")

        rank_map = {}
        for rank, citation in enumerate(method_result.get("sections", []), start=1):
            rank_map[citation] = rank
            candidate_citations.add(citation)

        rank_maps[method] = rank_map

    query_records = []

    for citation in sorted(candidate_citations):
        source = section_lookup.get(citation)

        if source is None:
            missing_sections.append((query_id, citation))
            continue

        record = {
            "query_id": query_id,
            "query": query_text,
            "cfr_citation": citation,
            "regulation": source["regulation"],
            "section_heading": source["section_heading"],
            "source_url": source["source_url"],
            "snapshot_date": source["snapshot_date"],
            "effective_date": source.get("effective_date"),
            "chunk_count": source["chunk_count"],
            "retriever_ranks": {
                method: rank_maps[method].get(citation)
                for method in method_names
            },
            "was_existing_gold_label": citation in query_item.get("relevant_sections", []),
            "content": source["content"],
            "manual_judgment": "",
            "review_notes": ""
        }

        query_records.append(record)

    query_records.sort(
        key=lambda item: (
            min(
                (rank for rank in item["retriever_ranks"].values() if rank is not None),
                default=999
            ),
            item["cfr_citation"]
        )
    )

    review_records.extend(query_records)

if missing_sections:
    print("Sections referenced by benchmark but absent from review source:")
    for query_id, citation in missing_sections:
        print(f"  {query_id}: {citation}")
    raise SystemExit("Export stopped because candidate source sections are missing.")

OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)
OUTPUT_MD.parent.mkdir(parents=True, exist_ok=True)

payload = {
    "title": "M12 Candidate Relevance Review",
    "snapshot_date": benchmark["snapshot_date"],
    "source_query_count": len(queries),
    "candidate_record_count": len(review_records),
    "judgment_instructions": {
        "relevant": "The section directly answers or materially supports the query.",
        "not_relevant": "The section does not answer or materially support the query.",
        "uncertain": "The relationship is ambiguous or depends on an unstated scope.",
        "important": "Judge relevance for the specific query, not whether the section is generally related to the regulation."
    },
    "records": review_records
}

OUTPUT_JSON.write_text(
    json.dumps(payload, indent=2, ensure_ascii=False),
    encoding="utf-8"
)

lines = [
    "# M12 Candidate Relevance Review",
    "",
    f"- eCFR snapshot: {benchmark['snapshot_date']}",
    f"- Queries: {len(queries)}",
    f"- Query-section candidate records: {len(review_records)}",
    "- Source: actual M12 retriever rankings and the existing eCFR section review JSON.",
    "",
    "## How to review",
    "",
    "For each query-section pair, inspect the section heading and content. Judge whether that section directly answers or materially supports that specific query.",
    "",
    "- `relevant` — directly answers or materially supports the query.",
    "- `not_relevant` — does not answer or materially support the query.",
    "- `uncertain` — depends on scope or cannot be determined confidently.",
    "",
    "Do not mark a section relevant merely because it belongs to the same regulation. Special account types and related provisions should only be included when the query covers that scope.",
    "",
    "The judgment fields below are intentionally blank. No relevance labels have been inferred or automatically assigned.",
    "",
    "---",
    ""
]

for query_item in queries:
    query_id = query_item["id"]
    query_records = [r for r in review_records if r["query_id"] == query_id]

    lines.extend([
        f"## {query_id} — {query_item['query']}",
        "",
        f"Existing gold labels: {', '.join(query_item.get('relevant_sections', []))}",
        "",
        f"Candidates: {len(query_records)}",
        ""
    ])

    for record in query_records:
        ranks = record["retriever_ranks"]
        rank_text = ", ".join(
            f"{method.upper()}: {rank if rank is not None else 'not in top results'}"
            for method, rank in ranks.items()
        )

        lines.extend([
            f"### {record['cfr_citation']} — {record['section_heading']}",
            "",
            f"- Regulation: {record['regulation']}",
            f"- Retriever ranks: {rank_text}",
            f"- Existing gold label: {'Yes' if record['was_existing_gold_label'] else 'No'}",
            f"- Source: {record['source_url']}",
            f"- Manual judgment: ",
            f"- Review notes: ",
            "",
            "**eCFR content preview:**",
            "",
            record["content"][:1200].replace("\r", " ").replace("\n", " "),
            "",
            "---",
            ""
        ])

OUTPUT_MD.write_text("\n".join(lines), encoding="utf-8")

print("M12 candidate relevance review exported.")
print("Queries:", len(queries))
print("Candidate query-section records:", len(review_records))
print("Unique CFR sections across candidates:", len(set(r["cfr_citation"] for r in review_records)))
print("Existing gold-label records:", sum(r["was_existing_gold_label"] for r in review_records))
print("Judgments assigned automatically: 0")
print()

for query_item in queries:
    query_id = query_item["id"]
    items = [r for r in review_records if r["query_id"] == query_id]
    print(f"{query_id}: {len(items)} candidates")
    for item in items:
        ranks = item["retriever_ranks"]
        print(
            f"  {item['cfr_citation']:<18} "
            f"BM25={str(ranks['bm25']):<4} "
            f"Dense={str(ranks['dense']):<4} "
            f"Hybrid={str(ranks['hybrid']):<4} "
            f"{item['section_heading']}"
        )

print()
print("JSON:", OUTPUT_JSON, OUTPUT_JSON.stat().st_size, "bytes")
print("Markdown:", OUTPUT_MD, OUTPUT_MD.stat().st_size, "bytes")
