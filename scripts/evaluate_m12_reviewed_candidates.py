import json
import math
from collections import Counter, defaultdict
from pathlib import Path

SOURCE = Path(
    "artifacts/retrieval/m12/"
    "m12_candidate_relevance_review_assistant_labeled.json"
)

OUT_JSON = Path(
    "artifacts/retrieval/m12/"
    "m12_assistant_provisional_evaluation.json"
)

OUT_MD = Path(
    "docs/retrieval/m12/"
    "m12_assistant_provisional_evaluation.md"
)

METHODS = ["bm25", "dense", "hybrid"]
JUDGMENTS = {
    "RELEVANT",
    "PARTIALLY_RELEVANT",
    "NOT_RELEVANT",
    "UNCERTAIN"
}

print("=" * 65)
print("M12 — PROVISIONAL REVIEWED-CANDIDATE EVALUATION")
print("=" * 65)

if not SOURCE.exists():
    raise FileNotFoundError(
        f"Reviewed JSON not found: {SOURCE}\n"
        "Place the downloaded reviewed JSON at this exact path."
    )

data = json.loads(SOURCE.read_text(encoding="utf-8"))
records = data.get("records")

if not isinstance(records, list) or not records:
    raise ValueError("Missing or empty records list.")

required = {
    "query_id",
    "query",
    "cfr_citation",
    "retriever_ranks",
    "was_existing_gold_label",
    "manual_judgment",
    "review_notes"
}

seen = set()
groups = defaultdict(list)

for index, record in enumerate(records, start=1):
    missing = required - set(record)
    if missing:
        raise ValueError(
            f"Record {index} missing fields: {sorted(missing)}"
        )

    judgment = record["manual_judgment"]
    if judgment not in JUDGMENTS:
        raise ValueError(
            f"Invalid judgment in record {index}: {judgment}"
        )

    key = (record["query_id"], record["cfr_citation"])
    if key in seen:
        raise ValueError(f"Duplicate query-section record: {key}")
    seen.add(key)

    ranks = record["retriever_ranks"]
    for method in METHODS:
        rank = ranks.get(method)
        if rank is not None and (
            not isinstance(rank, int) or rank < 1
        ):
            raise ValueError(
                f"Invalid {method} rank in record {index}: {rank}"
            )

    groups[record["query_id"]].append(record)

if len(groups) != 7:
    raise ValueError(
        f"Expected the existing 7 queries; found {len(groups)}."
    )

judgment_counts = Counter(
    record["manual_judgment"] for record in records
)

gold_relevant = [
    record for record in records
    if record["manual_judgment"] == "RELEVANT"
]

new_positive_labels = [
    record for record in gold_relevant
    if not record["was_existing_gold_label"]
]

original_gold_not_relevant = [
    record for record in records
    if record["was_existing_gold_label"]
    and record["manual_judgment"] != "RELEVANT"
]

if not gold_relevant:
    raise ValueError("No RELEVANT records available for evaluation.")

if new_positive_labels or original_gold_not_relevant:
    print("WARNING: Reviewed labels differ from original gold labels.")
    print("New positive labels:", len(new_positive_labels))
    print("Original gold labels no longer positive:",
          len(original_gold_not_relevant))

def dcg_at_k(relevant_ranks, k):
    return sum(
        1.0 / math.log2(rank + 1)
        for rank in relevant_ranks
        if rank <= k
    )

def evaluate_method(query_records, method):
    per_query = []

    for query_id in sorted(query_records):
        rows = query_records[query_id]

        relevant = [
            row for row in rows
            if row["manual_judgment"] == "RELEVANT"
        ]

        if not relevant:
            raise ValueError(
                f"{query_id} has no RELEVANT candidate."
            )

        relevant_ranks = sorted(
            row["retriever_ranks"][method]
            for row in relevant
            if row["retriever_ranks"].get(method) is not None
        )

        relevant_count = len(relevant)

        recall3 = sum(rank <= 3 for rank in relevant_ranks) / relevant_count
        recall5 = sum(rank <= 5 for rank in relevant_ranks) / relevant_count

        first_rank = next(
            (rank for rank in relevant_ranks if rank <= 10),
            None
        )
        mrr10 = 1.0 / first_rank if first_rank is not None else 0.0

        dcg = dcg_at_k(relevant_ranks, 10)
        ideal_ranks = list(range(1, min(relevant_count, 10) + 1))
        idcg = dcg_at_k(ideal_ranks, 10)
        ndcg10 = dcg / idcg if idcg else 0.0

        per_query.append({
            "query_id": query_id,
            "relevant_candidate_count": relevant_count,
            "relevant_ranks": relevant_ranks,
            "recall_at_3": recall3,
            "recall_at_5": recall5,
            "mrr_at_10": mrr10,
            "ndcg_at_10": ndcg10
        })

    return {
        "macro_recall_at_3": sum(x["recall_at_3"] for x in per_query) / len(per_query),
        "macro_recall_at_5": sum(x["recall_at_5"] for x in per_query) / len(per_query),
        "macro_mrr_at_10": sum(x["mrr_at_10"] for x in per_query) / len(per_query),
        "macro_ndcg_at_10": sum(x["ndcg_at_10"] for x in per_query) / len(per_query),
        "per_query": per_query
    }

results = {
    method: evaluate_method(groups, method)
    for method in METHODS
}

result = {
    "title": "M12 Provisional Assistant-Labeled Candidate Evaluation",
    "status": "PROVISIONAL_NOT_HUMAN_VALIDATED",
    "source_file": str(SOURCE),
    "snapshot_date": data.get("snapshot_date"),
    "query_count": len(groups),
    "candidate_record_count": len(records),
    "unique_section_count": len({
        row["cfr_citation"] for row in records
    }),
    "judgment_counts": dict(judgment_counts),
    "label_provenance": {
        "relevant_labels": len(gold_relevant),
        "relevant_labels_already_in_original_gold": len(gold_relevant) - len(new_positive_labels),
        "new_positive_labels": len(new_positive_labels),
        "original_gold_labels_not_marked_relevant": len(original_gold_not_relevant),
        "independent_human_validation": False
    },
    "evaluation_definition": {
        "averaging": "macro average across queries",
        "positive_label": "RELEVANT only",
        "partial_relevance": "not counted as positive",
        "uncertain": "not counted as positive",
        "candidate_pool_limitation": (
            "Recall is calculated against judged relevant sections "
            "present in this candidate pool. Relevant sections absent "
            "from all retrieved candidates cannot be discovered here."
        )
    },
    "methods": results
}

OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
OUT_MD.parent.mkdir(parents=True, exist_ok=True)

OUT_JSON.write_text(
    json.dumps(result, indent=2, ensure_ascii=False),
    encoding="utf-8"
)

lines = [
    "# M12 — Provisional Assistant-Labeled Candidate Evaluation",
    "",
    "**Status: PROVISIONAL — NOT HUMAN VALIDATED**",
    "",
    "## Review set",
    "",
    f"- Queries: {len(groups)}",
    f"- Candidate records: {len(records)}",
    f"- Unique sections: {result['unique_section_count']}",
    f"- Judgments: {dict(judgment_counts)}",
    f"- Relevant labels matching existing gold: {len(gold_relevant) - len(new_positive_labels)}",
    f"- New positive labels beyond original gold: {len(new_positive_labels)}",
    "",
    "## Macro-averaged retrieval metrics",
    "",
    "| Method | Recall@3 | Recall@5 | MRR@10 | nDCG@10 |",
    "|---|---:|---:|---:|---:|"
]

for method in METHODS:
    m = results[method]
    lines.append(
        f"| {method.upper()} "
        f"| {m['macro_recall_at_3']:.4f} "
        f"| {m['macro_recall_at_5']:.4f} "
        f"| {m['macro_mrr_at_10']:.4f} "
        f"| {m['macro_ndcg_at_10']:.4f} |"
    )

lines.extend([
    "",
    "## Label provenance and limitations",
    "",
    "The assistant-generated positive labels are not independent human or "
    "domain-expert judgments. They must not be presented as final ground truth.",
    "",
    "Only RELEVANT is counted as positive. PARTIALLY_RELEVANT and UNCERTAIN "
    "are not counted as positive in these strict binary metrics.",
    "",
    "The candidate pool is the union of retrieved candidates. A relevant "
    "section absent from all candidate lists cannot be discovered by this "
    "review alone. The reported recall is therefore conditional on this pool.",
    "",
    "The original M12 benchmark was not overwritten.",
    "",
    "## Per-query relevant ranks",
    ""
])

for method in METHODS:
    lines.append(f"### {method.upper()}")
    lines.append("")
    lines.append("| Query | Relevant candidate count | Relevant ranks |")
    lines.append("|---|---:|---|")
    for item in results[method]["per_query"]:
        lines.append(
            f"| {item['query_id']} "
            f"| {item['relevant_candidate_count']} "
            f"| {item['relevant_ranks']} |"
        )
    lines.append("")

OUT_MD.write_text("\n".join(lines), encoding="utf-8")

print("\nJudgment counts:")
for label in sorted(JUDGMENTS):
    print(f"  {label}: {judgment_counts.get(label, 0)}")

print("\nLabel provenance:")
print("  Relevant labels:", len(gold_relevant))
print("  New positive labels:", len(new_positive_labels))
print("  Original gold labels not marked relevant:",
      len(original_gold_not_relevant))

print("\nRECALCULATED METRICS")
print("-" * 65)
print(f"{'METHOD':<12}{'R@3':>10}{'R@5':>10}{'MRR@10':>12}{'nDCG@10':>12}")

for method in METHODS:
    m = results[method]
    print(
        f"{method.upper():<12}"
        f"{m['macro_recall_at_3']:>10.4f}"
        f"{m['macro_recall_at_5']:>10.4f}"
        f"{m['macro_mrr_at_10']:>12.4f}"
        f"{m['macro_ndcg_at_10']:>12.4f}"
    )

print("\nJSON:", OUT_JSON, OUT_JSON.stat().st_size, "bytes")
print("Markdown:", OUT_MD, OUT_MD.stat().st_size, "bytes")
print("\nOriginal M12 benchmark was not modified.")
