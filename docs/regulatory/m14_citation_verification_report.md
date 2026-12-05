# M14 — Regulatory Citation Verification Report

- Validation status: **PASS**
- Valid: **True**
- Corpus chunks loaded: 457
- Corpus snapshot: 2026-11-24
- Citations in M13 report: 1
- Citations verified against corpus: 1
- Retrieval membership checked: True
- Retrieved evidence records: 8

## Scope and limitation

This audit checks citation membership against the exact saved M13 retrieval snapshot and the authoritative regulatory corpus.

The M13 integration used a mock LLM provider. This audit does not represent a live language-model evaluation or a legal determination.

## Verified citation records

- **e5acd49c127163ceef3b490a21ac8ca44ab66e8433407a73df7c3715eb1af3a7** — 12 CFR 1005.14
  - Source: https://www.ecfr.gov/on/2026-11-24/title-12/section-1005.14
  - Snapshot: 2026-11-24
  - SHA-256: `0669a14f83f836f4086de21514f3bcd40041784e50c444b415f4d8e1909a10d0`
  - Corpus membership: True
  - Retrieval membership: True

## Errors

- None.

## Warnings

- None.

## Interpretation

A PARTIAL result means the citation passed the available corpus and provenance checks, but the original retrieval list was unavailable. A PASS requires the exact retrieved-evidence list and successful membership checks. A FAIL means one or more validation checks failed.
