# M12 — Provisional Assistant-Labeled Candidate Evaluation

**Status: PROVISIONAL — NOT HUMAN VALIDATED**

## Review set

- Queries: 7
- Candidate records: 131
- Unique sections: 53
- Judgments: {'PARTIALLY_RELEVANT': 37, 'RELEVANT': 8, 'NOT_RELEVANT': 86}
- Relevant labels matching existing gold: 8
- New positive labels beyond original gold: 0

## Macro-averaged retrieval metrics

| Method | Recall@3 | Recall@5 | MRR@10 | nDCG@10 |
|---|---:|---:|---:|---:|
| BM25 | 0.4286 | 0.7143 | 0.4048 | 0.4802 |
| DENSE | 1.0000 | 1.0000 | 1.0000 | 0.9885 |
| HYBRID | 0.7143 | 0.9286 | 0.6357 | 0.7295 |

## Label provenance and limitations

The assistant-generated positive labels are not independent human or domain-expert judgments. They must not be presented as final ground truth.

Only RELEVANT is counted as positive. PARTIALLY_RELEVANT and UNCERTAIN are not counted as positive in these strict binary metrics.

The candidate pool is the union of retrieved candidates. A relevant section absent from all candidate lists cannot be discovered by this review alone. The reported recall is therefore conditional on this pool.

The original M12 benchmark was not overwritten.

## Per-query relevant ranks

### BM25

| Query | Relevant candidate count | Relevant ranks |
|---|---:|---|
| Q01 | 1 | [4] |
| Q02 | 1 | [] |
| Q03 | 2 | [] |
| Q04 | 1 | [3] |
| Q05 | 1 | [1] |
| Q06 | 1 | [1] |
| Q07 | 1 | [4] |

### DENSE

| Query | Relevant candidate count | Relevant ranks |
|---|---:|---|
| Q01 | 1 | [1] |
| Q02 | 1 | [1] |
| Q03 | 2 | [1, 3] |
| Q04 | 1 | [1] |
| Q05 | 1 | [1] |
| Q06 | 1 | [1] |
| Q07 | 1 | [1] |

### HYBRID

| Query | Relevant candidate count | Relevant ranks |
|---|---:|---|
| Q01 | 1 | [2] |
| Q02 | 1 | [5] |
| Q03 | 2 | [4, 8] |
| Q04 | 1 | [1] |
| Q05 | 1 | [1] |
| Q06 | 1 | [1] |
| Q07 | 1 | [2] |
