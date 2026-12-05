# M12 — Regulatory Retrieval Benchmark

- Snapshot: 2026-11-24
- Chunks: 457
- Unique CFR sections: 131
- Queries: 7
- Evaluation unit: unique CFR sections
- Metrics: Recall@3, Recall@5, MRR@10, nDCG@10

## Aggregate results

| Method | Recall@3 | Recall@5 | MRR@10 | nDCG@10 |
|---|---:|---:|---:|---:|
| BM25 | 0.4286 | 0.7143 | 0.4048 | 0.4802 |
| DENSE | 1.0000 | 1.0000 | 1.0000 | 0.9885 |
| HYBRID | 0.7143 | 0.9286 | 0.6357 | 0.7295 |

## Query-level rankings

### Q01 — What initial disclosures must a financial institution provide under Regulation E?

Relevant sections: 12 CFR 1005.7

- **BM25**: 12 CFR 1005.18, 12 CFR 1005.15, 12 CFR 1026.42, 12 CFR 1005.7, 12 CFR 1005.10, 12 CFR 1005.17, 12 CFR 1005.33, 12 CFR 1005.12, 12 CFR 1005.9
- **DENSE**: 12 CFR 1005.7, 12 CFR 1005.4, 12 CFR 1005.18, 12 CFR 1026.20, 12 CFR 1026.17, 12 CFR 1026.31, 12 CFR 1026.6, 12 CFR 1026.5, 12 CFR 1026.46, 12 CFR 1026.19
- **HYBRID**: 12 CFR 1005.18, 12 CFR 1005.7, 12 CFR 1005.4, 12 CFR 1005.15, 12 CFR 1026.20, 12 CFR 1026.42, 12 CFR 1026.17, 12 CFR 1026.31, 12 CFR 1026.6, 12 CFR 1005.10

### Q02 — What are the general disclosure requirements under Regulation E?

Relevant sections: 12 CFR 1005.4

- **BM25**: 12 CFR 1026.28, 12 CFR 1026.25, 12 CFR 1026.1, 12 CFR 1026.31, 12 CFR 1005.33, 12 CFR 1026.46, 12 CFR 1005.12, 12 CFR 1005.15, 12 CFR 1022.74, 12 CFR 1026.38
- **DENSE**: 12 CFR 1005.4, 12 CFR 1026.17, 12 CFR 1026.5, 12 CFR 1026.46, 12 CFR 1026.31, 12 CFR 1026.27, 12 CFR 1005.31, 12 CFR 1005.18, 12 CFR 1022.137, 12 CFR 1005.7
- **HYBRID**: 12 CFR 1026.46, 12 CFR 1026.17, 12 CFR 1026.5, 12 CFR 1005.18, 12 CFR 1005.4, 12 CFR 1026.28, 12 CFR 1026.25, 12 CFR 1026.1, 12 CFR 1026.31, 12 CFR 1005.33

### Q03 — What are the general disclosure requirements under Regulation Z?

Relevant sections: 12 CFR 1026.5, 12 CFR 1026.17

- **BM25**: 12 CFR 1005.12, 12 CFR 1005.33, 12 CFR 1026.46, 12 CFR 1026.1, 12 CFR 1026.31, 12 CFR 1005.18, 12 CFR 1005.10, 12 CFR 1005.17, 12 CFR 1026.28, 12 CFR 1022.30
- **DENSE**: 12 CFR 1026.5, 12 CFR 1005.4, 12 CFR 1026.17, 12 CFR 1026.31, 12 CFR 1026.1, 12 CFR 1005.31, 12 CFR 1005.18, 12 CFR 1022.137, 12 CFR 1026.46, 12 CFR 1022.136
- **HYBRID**: 12 CFR 1026.1, 12 CFR 1026.46, 12 CFR 1005.18, 12 CFR 1026.5, 12 CFR 1005.12, 12 CFR 1005.4, 12 CFR 1005.33, 12 CFR 1026.17, 12 CFR 1026.31, 12 CFR 1005.31

### Q04 — What procedures must a creditor follow to resolve credit card billing errors?

Relevant sections: 12 CFR 1026.13

- **BM25**: 12 CFR 1005.33, 12 CFR 1026.7, 12 CFR 1026.13, 12 CFR 1005.18, 12 CFR 1005.11, 12 CFR 1026.1, 12 CFR 1026.51, 12 CFR 1026.12, 12 CFR 1026.28, 12 CFR 1026.36
- **DENSE**: 12 CFR 1026.13, 12 CFR 1005.11, 12 CFR 1005.33, 12 CFR 1026.12, 12 CFR 1026.56, 12 CFR 1026.7, 12 CFR 1026.10, 12 CFR 1026.21, 12 CFR 1026.19, 12 CFR 1026.9
- **HYBRID**: 12 CFR 1026.13, 12 CFR 1005.33, 12 CFR 1026.12, 12 CFR 1005.11, 12 CFR 1026.7, 12 CFR 1026.10, 12 CFR 1005.18, 12 CFR 1026.1, 12 CFR 1026.56, 12 CFR 1026.51

### Q05 — What must a financial institution do when a consumer reports an electronic fund transfer error?

Relevant sections: 12 CFR 1005.11

- **BM25**: 12 CFR 1005.11, 12 CFR 1005.7, 12 CFR 1026.13, 12 CFR 1005.9, 12 CFR 1005.14, 12 CFR 1005.3, 12 CFR 1005.8, 12 CFR 1005.6, 12 CFR 1005.15, 12 CFR 1005.33
- **DENSE**: 12 CFR 1005.11, 12 CFR 1005.7, 12 CFR 1005.15, 12 CFR 1005.33, 12 CFR 1005.6, 12 CFR 1005.14, 12 CFR 1005.8, 12 CFR 1005.18, 12 CFR 1005.9, 12 CFR 1005.10
- **HYBRID**: 12 CFR 1005.11, 12 CFR 1005.7, 12 CFR 1005.9, 12 CFR 1005.6, 12 CFR 1005.33, 12 CFR 1005.8, 12 CFR 1005.14, 12 CFR 1026.13, 12 CFR 1005.15, 12 CFR 1005.10

### Q06 — When can a consumer be held liable for an unauthorized electronic fund transfer?

Relevant sections: 12 CFR 1005.6

- **BM25**: 12 CFR 1005.6, 12 CFR 1005.7, 12 CFR 1005.14, 12 CFR 1005.11, 12 CFR 1005.15, 12 CFR 1005.12, 12 CFR 1005.3, 12 CFR 1005.9, 12 CFR 1005.2, 12 CFR 1026.12
- **DENSE**: 12 CFR 1005.6, 12 CFR 1005.14, 12 CFR 1005.7, 12 CFR 1005.10, 12 CFR 1005.3, 12 CFR 1005.15, 12 CFR 1005.12, 12 CFR 1005.9, 12 CFR 1005.1, 12 CFR 1005.11
- **HYBRID**: 12 CFR 1005.6, 12 CFR 1005.14, 12 CFR 1005.7, 12 CFR 1005.15, 12 CFR 1005.3, 12 CFR 1005.11, 12 CFR 1005.10, 12 CFR 1005.9, 12 CFR 1005.12, 12 CFR 1005.2

### Q07 — What notice must be provided when terms or conditions of an electronic fund transfer service change?

Relevant sections: 12 CFR 1005.8

- **BM25**: 12 CFR 1005.7, 12 CFR 1005.3, 12 CFR 1005.14, 12 CFR 1005.8, 12 CFR 1005.6, 12 CFR 1005.16, 12 CFR 1005.18, 12 CFR 1005.12, 12 CFR 1005.11, 12 CFR 1005.10
- **DENSE**: 12 CFR 1005.8, 12 CFR 1005.7, 12 CFR 1005.10, 12 CFR 1005.3, 12 CFR 1005.15, 12 CFR 1005.14, 12 CFR 1005.6, 12 CFR 1005.11, 12 CFR 1026.9, 12 CFR 1005.9
- **HYBRID**: 12 CFR 1005.7, 12 CFR 1005.8, 12 CFR 1005.3, 12 CFR 1005.14, 12 CFR 1005.6, 12 CFR 1005.10, 12 CFR 1005.11, 12 CFR 1005.15, 12 CFR 1005.9, 12 CFR 1005.16

## Evaluation limitations

- Relevance labels are manually specified, not exhaustive judgments.
- Only the seven included queries are evaluated.
- Section-level scoring collapses multiple chunks from the same section.
- Results do not establish legal correctness or production readiness.
- Review labels and query coverage before treating aggregate metrics as representative.
