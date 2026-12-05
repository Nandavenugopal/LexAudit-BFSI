"""Extended 50-query regulatory retrieval benchmark + top_k=1 vs top_k=3 evaluation."""

from pathlib import Path
import json
import math
import time
from datetime import datetime, timezone

from retrieval.bm25 import BM25Retriever
from retrieval.embeddings import load_embedding_model, embed_query
from retrieval.faiss_index import search_index
from retrieval.hybrid import HybridRetriever

CHUNKS = Path("data/regulatory/processed/ecfr_regulatory_chunks.jsonl")
INDEX = Path("artifacts/retrieval/indexes/m9_bge_small_v1")
OUT_JSON = Path("artifacts/retrieval/m12/m12_extended_benchmark.json")
OUT_MD = Path("docs/retrieval/m12_extended_benchmark.md")

# 50 grounded queries spanning Regulation E (1005), Regulation V (1022), Regulation Z (1026)
EXTENDED_BENCHMARK = [
    # Regulation E (12 CFR Part 1005)
    {"id": "Q01", "query": "What initial disclosures must a financial institution provide under Regulation E?", "relevant": ["12 CFR 1005.7"]},
    {"id": "Q02", "query": "What are the general disclosure requirements under Regulation E?", "relevant": ["12 CFR 1005.4"]},
    {"id": "Q03", "query": "What must a financial institution do when a consumer reports an electronic fund transfer error?", "relevant": ["12 CFR 1005.11"]},
    {"id": "Q04", "query": "When can a consumer be held liable for an unauthorized electronic fund transfer?", "relevant": ["12 CFR 1005.6"]},
    {"id": "Q05", "query": "What notice must be provided when terms or conditions of an electronic fund transfer service change?", "relevant": ["12 CFR 1005.8"]},
    {"id": "Q06", "query": "Unauthorized debit card withdrawal from checking account not investigated within 10 business days", "relevant": ["12 CFR 1005.11", "12 CFR 1005.6"]},
    {"id": "Q07", "query": "Bank failed to provide provisional credit during electronic fund transfer error investigation", "relevant": ["12 CFR 1005.11"]},
    {"id": "Q08", "query": "What receipts at electronic terminals and periodic statements are required for EFTs?", "relevant": ["12 CFR 1005.9"]},
    {"id": "Q09", "query": "Rules for preauthorized recurring electronic transfers and stop payment rights", "relevant": ["12 CFR 1005.10"]},
    {"id": "Q10", "query": "Conditions for issuing access devices such as debit cards to consumers", "relevant": ["12 CFR 1005.5"]},
    {"id": "Q11", "query": "Overdraft fee charged on ATM or one-time debit card transaction without consumer opt-in", "relevant": ["12 CFR 1005.17"]},
    {"id": "Q12", "query": "Prepaid account disclosures and fee schedules before acquisition", "relevant": ["12 CFR 1005.18"]},
    {"id": "Q13", "query": "Gift card and gift certificate expiration date and dormancy fee restrictions", "relevant": ["12 CFR 1005.20"]},
    {"id": "Q14", "query": "Remittance transfer error resolution procedures and cancellation rights", "relevant": ["12 CFR 1005.33", "12 CFR 1005.34"]},
    {"id": "Q15", "query": "Disclosures required before a consumer pays for an international remittance transfer", "relevant": ["12 CFR 1005.31"]},
    {"id": "Q16", "query": "ATM operator fee notice requirements on screen and machine", "relevant": ["12 CFR 1005.16"]},
    {"id": "Q17", "query": "Payroll card or government benefit account electronic fund transfer rules", "relevant": ["12 CFR 1005.15"]},
    # Regulation Z (12 CFR Part 1026)
    {"id": "Q18", "query": "What are the general disclosure requirements under Regulation Z?", "relevant": ["12 CFR 1026.5", "12 CFR 1026.17"]},
    {"id": "Q19", "query": "What procedures must a creditor follow to resolve credit card billing errors?", "relevant": ["12 CFR 1026.13"]},
    {"id": "Q20", "query": "Credit card company failed to investigate disputed charge or billing statement error", "relevant": ["12 CFR 1026.13"]},
    {"id": "Q21", "query": "Unauthorized use of credit card and maximum fifty dollar cardholder liability", "relevant": ["12 CFR 1026.12"]},
    {"id": "Q22", "query": "Credit card periodic statement requirements and payment due date disclosures", "relevant": ["12 CFR 1026.7"]},
    {"id": "Q23", "query": "Credit card application and solicitation APR and fee table disclosures", "relevant": ["12 CFR 1026.60"]},
    {"id": "Q24", "query": "Account-opening disclosures for open-end credit cards and home equity plans", "relevant": ["12 CFR 1026.6"]},
    {"id": "Q25", "query": "Advance notice required before increasing credit card interest rate or changing terms", "relevant": ["12 CFR 1026.9"]},
    {"id": "Q26", "query": "Prompt crediting of credit card and loan payments received by creditor", "relevant": ["12 CFR 1026.10"]},
    {"id": "Q27", "query": "Treatment of credit balances and refund of overpayments on open-end accounts", "relevant": ["12 CFR 1026.11"]},
    {"id": "Q28", "query": "Right of rescission on certain mortgage refinance or home equity loans", "relevant": ["12 CFR 1026.23", "12 CFR 1026.15"]},
    {"id": "Q29", "query": "Mortgage Loan Estimate and Closing Disclosure timing requirements", "relevant": ["12 CFR 1026.19", "12 CFR 1026.37", "12 CFR 1026.38"]},
    {"id": "Q30", "query": "Mortgage servicer failed to credit payment promptly or provide payoff statement", "relevant": ["12 CFR 1026.36"]},
    {"id": "Q31", "query": "Periodic billing statements for residential mortgage loans", "relevant": ["12 CFR 1026.41"]},
    {"id": "Q32", "query": "Ability to repay and qualified mortgage underwriting requirements", "relevant": ["12 CFR 1026.43"]},
    {"id": "Q33", "query": "Penalty fee limits and late payment fee caps on credit card accounts", "relevant": ["12 CFR 1026.52"]},
    {"id": "Q34", "query": "Evaluating consumer ability to pay before opening a credit card or raising limit", "relevant": ["12 CFR 1026.51"]},
    {"id": "Q35", "query": "Over-the-limit fee opt-in requirements for credit card transactions", "relevant": ["12 CFR 1026.56"]},
    {"id": "Q36", "query": "How credit card payments above the minimum must be allocated across balances", "relevant": ["12 CFR 1026.53"]},
    {"id": "Q37", "query": "Restrictions on increasing APR on existing credit card balances", "relevant": ["12 CFR 1026.55"]},
    {"id": "Q38", "query": "Private education loan disclosures and right to cancel", "relevant": ["12 CFR 1026.46", "12 CFR 1026.47"]},
    {"id": "Q39", "query": "High-cost mortgage prohibitions and counseling requirements", "relevant": ["12 CFR 1026.34", "12 CFR 1026.32"]},
    {"id": "Q40", "query": "Escrow account requirements for higher-priced mortgage loans", "relevant": ["12 CFR 1026.35"]},
    # Regulation V (12 CFR Part 1022 - Fair Credit Reporting)
    {"id": "Q41", "query": "Furnisher duties to provide accurate information and correct errors on credit reports", "relevant": ["12 CFR 1022.42", "12 CFR 1022.43"]},
    {"id": "Q42", "query": "Consumer direct dispute with credit furnisher over inaccurate tradeline", "relevant": ["12 CFR 1022.43"]},
    {"id": "Q43", "query": "Identity theft definitions and appropriate proof of identity for consumer reports", "relevant": ["12 CFR 1022.3", "12 CFR 1022.123"]},
    {"id": "Q44", "query": "Risk-based pricing notice when consumer receives worse credit terms due to credit report", "relevant": ["12 CFR 1022.72", "12 CFR 1022.73"]},
    {"id": "Q45", "query": "Affiliate marketing opt-out notice and solicitation restrictions", "relevant": ["12 CFR 1022.21", "12 CFR 1022.24"]},
    {"id": "Q46", "query": "Restrictions on obtaining or using medical information in credit decisions", "relevant": ["12 CFR 1022.30"]},
    {"id": "Q47", "query": "Free annual credit report and centralized source request procedures", "relevant": ["12 CFR 1022.136", "12 CFR 1022.137"]},
    {"id": "Q48", "query": "Prescreened credit offer opt-out notice requirements", "relevant": ["12 CFR 1022.54"]},
    {"id": "Q49", "query": "Credit reporting agency duties to provide free credit reports to active duty military consumers", "relevant": ["12 CFR 1022.138"]},
    {"id": "Q50", "query": "Address discrepancy duties for users of consumer credit reports", "relevant": ["12 CFR 1022.82"]},
]


def section_ranking(results):
    ranking, seen = [], set()
    for r in results:
        sec = (r.get("metadata") or {}).get("cfr_citation")
        if sec and sec not in seen:
            seen.add(sec)
            ranking.append(sec)
    return ranking


def evaluate(ranking, relevant, k):
    rel = set(relevant)
    hits = [s for s in ranking[:k] if s in rel]
    recall = len(set(hits)) / len(rel)
    first_rank = next((i for i, s in enumerate(ranking, 1) if s in rel), None)
    mrr = 1.0 / first_rank if first_rank else 0.0
    dcg = sum(1.0 / math.log2(i + 1) for i, s in enumerate(ranking[:k], 1) if s in rel)
    idcg = sum(1.0 / math.log2(i + 1) for i in range(1, min(len(rel), k) + 1))
    return {"recall": recall, "mrr": mrr, "ndcg": dcg / idcg if idcg else 0.0}


def weighted_rrf(dense_results, bm25_results, top_k=20, rrf_k=60, dense_weight=0.75, bm25_weight=0.25):
    merged = {}
    for method, weight, results in (("dense", dense_weight, dense_results), ("bm25", bm25_weight, bm25_results)):
        for rank, res in enumerate(results, start=1):
            cid = res.get("chunk_id")
            if not cid:
                continue
            if cid not in merged:
                merged[cid] = {
                    "chunk_id": cid,
                    "content": res.get("content", ""),
                    "metadata": res.get("metadata", {}),
                    "rrf_score": 0.0,
                }
            merged[cid]["rrf_score"] += weight / (rrf_k + rank)
    return sorted(merged.values(), key=lambda x: x["rrf_score"], reverse=True)[:top_k]


def main():
    chunks = [json.loads(line) for line in CHUNKS.read_text(encoding="utf-8").splitlines() if line.strip()]
    available_sections = {c.get("cfr_citation") for c in chunks if c.get("cfr_citation")}
    for item in EXTENDED_BENCHMARK:
        for sec in item["relevant"]:
            if sec not in available_sections:
                raise ValueError(f"Missing section {sec} in corpus")

    bm25 = BM25Retriever(CHUNKS)
    model = load_embedding_model()
    hybrid = HybridRetriever(CHUNKS, INDEX, model)

    scores = {m: [] for m in ("bm25", "dense", "hybrid_equal", "hybrid_weighted_75_25")}
    for item in EXTENDED_BENCHMARK:
        q = item["query"]
        rel = item["relevant"]
        bm25_res = bm25.search(q, top_k=20)
        dense_res = search_index(embed_query(q, model), INDEX, CHUNKS, top_k=20)
        hyb_eq = hybrid.search(q, top_k=20, dense_top_k=20, keyword_top_k=20)
        hyb_w = weighted_rrf(dense_res, bm25_res, top_k=20, dense_weight=0.75, bm25_weight=0.25)

        for name, res in (("bm25", bm25_res), ("dense", dense_res), ("hybrid_equal", hyb_eq), ("hybrid_weighted_75_25", hyb_w)):
            r = section_ranking(res)
            m1 = evaluate(r, rel, 1)
            m3 = evaluate(r, rel, 3)
            m5 = evaluate(r, rel, 5)
            m10 = evaluate(r, rel, 10)
            scores[name].append({
                "recall_at_1": m1["recall"],
                "recall_at_3": m3["recall"],
                "recall_at_5": m5["recall"],
                "mrr_at_10": evaluate(r[:10], rel, 10)["mrr"],
                "ndcg_at_10": m10["ndcg"],
            })

    summary = {}
    for name, rows in scores.items():
        n = len(rows)
        summary[name] = {
            k: round(sum(r[k] for r in rows) / n, 4)
            for k in ("recall_at_1", "recall_at_3", "recall_at_5", "mrr_at_10", "ndcg_at_10")
        }

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps({
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "query_count": len(EXTENDED_BENCHMARK),
        "chunk_count": len(chunks),
        "unique_sections": len(available_sections),
        "summary": summary,
    }, indent=2), encoding="utf-8")

    lines = [
        "# M12 Extended Regulatory Retrieval Benchmark (50 Queries)",
        "",
        f"- Queries evaluated: {len(EXTENDED_BENCHMARK)} (Reg E 1005, Reg Z 1026, Reg V 1022)",
        f"- Corpus: {len(chunks)} chunks across {len(available_sections)} CFR sections",
        "",
        "## Retrieval Method Comparison",
        "",
        "| Method | Recall@1 | Recall@3 | Recall@5 | MRR@10 | nDCG@10 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, s in summary.items():
        lines.append(f"| {name} | {s['recall_at_1']:.4f} | {s['recall_at_3']:.4f} | {s['recall_at_5']:.4f} | {s['mrr_at_10']:.4f} | {s['ndcg_at_10']:.4f} |")

    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
