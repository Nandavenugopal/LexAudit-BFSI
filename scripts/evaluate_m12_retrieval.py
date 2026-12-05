import json
import math
from datetime import datetime, timezone
from pathlib import Path

from retrieval.bm25 import BM25Retriever
from retrieval.embeddings import load_embedding_model, embed_query
from retrieval.faiss_index import search_index
from retrieval.hybrid import HybridRetriever


CHUNKS = Path("data/regulatory/processed/ecfr_regulatory_chunks.jsonl")
INDEX = Path("artifacts/retrieval/indexes/m9_bge_small_v1")
OUTPUT = Path("artifacts/retrieval/m12")
REPORT = Path("docs/retrieval")

# Relevant sections are explicit evaluation labels.
# Each label must be checked against the actual eCFR section heading/content.
BENCHMARK = [
    {
        "id": "Q01",
        "query": "What initial disclosures must a financial institution provide under Regulation E?",
        "relevant": ["12 CFR 1005.7"],
    },
    {
        "id": "Q02",
        "query": "What are the general disclosure requirements under Regulation E?",
        "relevant": ["12 CFR 1005.4"],
    },
    {
        "id": "Q03",
        "query": "What are the general disclosure requirements under Regulation Z?",
        "relevant": ["12 CFR 1026.5", "12 CFR 1026.17"],
    },
    {
        "id": "Q04",
        "query": "What procedures must a creditor follow to resolve credit card billing errors?",
        "relevant": ["12 CFR 1026.13"],
    },
    {
        "id": "Q05",
        "query": "What must a financial institution do when a consumer reports an electronic fund transfer error?",
        "relevant": ["12 CFR 1005.11"],
    },
    {
        "id": "Q06",
        "query": "When can a consumer be held liable for an unauthorized electronic fund transfer?",
        "relevant": ["12 CFR 1005.6"],
    },
    {
        "id": "Q07",
        "query": "What notice must be provided when terms or conditions of an electronic fund transfer service change?",
        "relevant": ["12 CFR 1005.8"],
    },
]


def section_of(result):
    metadata = result.get("metadata", {})
    return metadata.get("cfr_citation")


def section_ranking(results):
    """Collapse chunk rankings to the first occurrence of each CFR section."""
    ranking = []
    seen = set()

    for result in results:
        section = section_of(result)
        if section and section not in seen:
            seen.add(section)
            ranking.append(section)

    return ranking


def evaluate(ranking, relevant, k):
    relevant_set = set(relevant)
    hits = [
        section for section in ranking[:k]
        if section in relevant_set
    ]

    recall = len(set(hits)) / len(relevant_set)

    first_relevant_rank = next(
        (
            rank
            for rank, section in enumerate(ranking, start=1)
            if section in relevant_set
        ),
        None,
    )

    reciprocal_rank = (
        1.0 / first_relevant_rank
        if first_relevant_rank is not None
        else 0.0
    )

    dcg = sum(
        1.0 / math.log2(rank + 1)
        for rank, section in enumerate(ranking[:k], start=1)
        if section in relevant_set
    )

    ideal_hits = min(len(relevant_set), k)
    idcg = sum(
        1.0 / math.log2(rank + 1)
        for rank in range(1, ideal_hits + 1)
    )

    ndcg = dcg / idcg if idcg else 0.0

    return {
        f"recall_at_{k}": recall,
        "reciprocal_rank": reciprocal_rank,
        f"ndcg_at_{k}": ndcg,
        "first_relevant_rank": first_relevant_rank,
    }


def mean(values):
    return sum(values) / len(values) if values else 0.0


def main():
    if not CHUNKS.is_file():
        raise FileNotFoundError(CHUNKS)

    if not (INDEX / "manifest.json").is_file():
        raise FileNotFoundError(INDEX / "manifest.json")

    OUTPUT.mkdir(parents=True, exist_ok=True)
    REPORT.mkdir(parents=True, exist_ok=True)

    chunks = [
        json.loads(line)
        for line in CHUNKS.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    section_headings = {}

    for chunk in chunks:
        section = chunk.get("cfr_citation")
        heading = chunk.get("section_heading", "")

        if section:
            section_headings.setdefault(section, heading)

    print("Verifying benchmark labels against actual source...")
    for item in BENCHMARK:
        for section in item["relevant"]:
            if section not in section_headings:
                raise ValueError(
                    f"Benchmark label missing from source: {section}"
                )

            print(
                f"{item['id']} | {section} | "
                f"{section_headings[section]}"
            )

    print("\nLoading BM25...")
    bm25 = BM25Retriever(CHUNKS)

    print("Loading BGE model...")
    model = load_embedding_model()

    print("Loading hybrid retriever...")
    hybrid = HybridRetriever(CHUNKS, INDEX, model)

    methods = {
        "bm25": [],
        "dense": [],
        "hybrid": [],
    }

    detailed_results = []

    for item in BENCHMARK:
        query = item["query"]
        relevant = item["relevant"]

        print("\n" + "=" * 75)
        print(item["id"], query)

        bm25_results = bm25.search(query, top_k=20)

        query_vector = embed_query(query, model)
        dense_results = search_index(
            query_vector,
            INDEX,
            CHUNKS,
            top_k=20,
        )

        hybrid_results = hybrid.search(
            query,
            top_k=20,
            dense_top_k=20,
            keyword_top_k=20,
        )

        result_sets = {
            "bm25": bm25_results,
            "dense": dense_results,
            "hybrid": hybrid_results,
        }

        query_detail = {
            "id": item["id"],
            "query": query,
            "relevant_sections": relevant,
            "rankings": {},
        }

        for method, results in result_sets.items():
            ranking = section_ranking(results)
            metrics = {
                **evaluate(ranking, relevant, 3),
                **evaluate(ranking, relevant, 5),
                "mrr_at_10": evaluate(ranking[:10], relevant, 10)[
                    "reciprocal_rank"
                ],
                "ndcg_at_10": evaluate(ranking, relevant, 10)[
                    "ndcg_at_10"
                ],
            }

            methods[method].append(metrics)

            query_detail["rankings"][method] = {
                "sections": ranking,
                "metrics": metrics,
            }

            print(f"\n{method.upper()}:")
            print("Top sections:", ranking[:5])
            print(
                f"Recall@3={metrics['recall_at_3']:.3f} | "
                f"Recall@5={metrics['recall_at_5']:.3f} | "
                f"MRR@10={metrics['mrr_at_10']:.3f} | "
                f"nDCG@10={metrics['ndcg_at_10']:.3f}"
            )

        detailed_results.append(query_detail)

    summary = {}

    for method, rows in methods.items():
        summary[method] = {
            "recall_at_3": mean([r["recall_at_3"] for r in rows]),
            "recall_at_5": mean([r["recall_at_5"] for r in rows]),
            "mrr_at_10": mean([r["mrr_at_10"] for r in rows]),
            "ndcg_at_10": mean([r["ndcg_at_10"] for r in rows]),
        }

    output = {
        "benchmark": "M12 regulatory retrieval evaluation",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "snapshot_date": "2026-11-24",
        "chunk_count": len(chunks),
        "unique_section_count": len(section_headings),
        "query_count": len(BENCHMARK),
        "evaluation_unit": "unique CFR sections",
        "relevance_labels": "manually specified section-level labels",
        "methods": summary,
        "queries": detailed_results,
    }

    json_path = OUTPUT / "m12_retrieval_benchmark.json"
    json_path.write_text(
        json.dumps(output, indent=2),
        encoding="utf-8",
    )

    lines = [
        "# M12 — Regulatory Retrieval Benchmark",
        "",
        f"- Snapshot: 2026-11-24",
        f"- Chunks: {len(chunks)}",
        f"- Unique CFR sections: {len(section_headings)}",
        f"- Queries: {len(BENCHMARK)}",
        "- Evaluation unit: unique CFR sections",
        "- Metrics: Recall@3, Recall@5, MRR@10, nDCG@10",
        "",
        "## Aggregate results",
        "",
        "| Method | Recall@3 | Recall@5 | MRR@10 | nDCG@10 |",
        "|---|---:|---:|---:|---:|",
    ]

    for method, metrics in summary.items():
        lines.append(
            f"| {method.upper()} | "
            f"{metrics['recall_at_3']:.4f} | "
            f"{metrics['recall_at_5']:.4f} | "
            f"{metrics['mrr_at_10']:.4f} | "
            f"{metrics['ndcg_at_10']:.4f} |"
        )

    lines += ["", "## Query-level rankings", ""]

    for item in detailed_results:
        lines += [
            f"### {item['id']} — {item['query']}",
            "",
            f"Relevant sections: {', '.join(item['relevant_sections'])}",
            "",
        ]

        for method, result in item["rankings"].items():
            lines.append(
                f"- **{method.upper()}**: "
                + ", ".join(result["sections"][:10])
            )

        lines.append("")

    lines += [
        "## Evaluation limitations",
        "",
        "- Relevance labels are manually specified, not exhaustive judgments.",
        "- Only the seven included queries are evaluated.",
        "- Section-level scoring collapses multiple chunks from the same section.",
        "- Results do not establish legal correctness or production readiness.",
        "- Review labels and query coverage before treating aggregate metrics as representative.",
        "",
    ]

    report_path = REPORT / "m12_retrieval_benchmark.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")

    print("\n" + "=" * 75)
    print("M12 AGGREGATE RESULTS")

    for method, metrics in summary.items():
        print(
            f"{method.upper():8} "
            f"Recall@3={metrics['recall_at_3']:.4f} "
            f"Recall@5={metrics['recall_at_5']:.4f} "
            f"MRR@10={metrics['mrr_at_10']:.4f} "
            f"nDCG@10={metrics['ndcg_at_10']:.4f}"
        )

    print("\nSaved:", json_path)
    print("Saved:", report_path)


if __name__ == "__main__":
    main()
