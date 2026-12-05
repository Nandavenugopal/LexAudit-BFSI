# Complaint Narrative Intelligence Implementation Report

**Generated:** 2026-12-01  
**Project:** LexAudit-BFSI  
**Scope:** Separate sampled complaint-narrative classification module. Existing M5 V2, complaint records, regulatory corpus, and retrieval index were not replaced.

## Summary

The module is implemented and deployed in the API and frontend. It retrieves a narrative only when a CFPB complaint ID matches an existing complaint record, screens common direct identifiers before returning text, and keeps narrative data in an isolated SQLite sample store. It does not write narratives to PostgreSQL, change complaint schemas, call OpenAI, or detect fraud or legal violations.

The measured baseline is weak for fine-grained classification, particularly for issue labels. Treat predictions as exploratory decision support only; human review is required.

## Dataset provenance and verification

- Dataset: [vivekkopthsd/cfpb-consumer-complaints](https://huggingface.co/datasets/vivekkopthsd/cfpb-consumer-complaints), a CFPB complaint-data mirror.
- CFPB source portal: [consumerfinance.gov/data-research/consumer-complaints](https://www.consumerfinance.gov/data-research/consumer-complaints/).
- Pinned Hub revision: `280afed1c919ffc14802e0771b895da323b86a48`.
- Snapshot described by the dataset card: 2026-08-11; card last modified 2026-08-16.
- Downloaded Parquet SHA-256: `6e0a76bea4a9f5481aba4f895e5fa8f9a55df0751969971035637954c0a8067d`.
- The dataset card's viewer was unavailable due to a Parquet footer error; the pinned Parquet itself was read and validated directly with DuckDB.
- Schema: 16 columns. `complaint_id` is `VARCHAR`, `date_received` and `date_sent_to_company` are `TIMESTAMP`; the remaining columns are `VARCHAR`.
- Source rows: **17,021,062**. Non-empty narratives: **3,835,352**. Empty/null narratives: **13,185,710**.
- Complaint IDs: **17,021,062 unique**, with **0 duplicate ID rows** and **0 invalid/missing IDs**. Missing received dates: **0**.
- Received-date range: 2011-12-01 through 2026-08-11.

## Sample, matching, and storage

- Sample selection: deterministic DuckDB hash-ranked selection of **20,000** non-empty narratives (seed `20261129`).
- Matching: **20,000/20,000** sampled CFPB complaint IDs matched existing PostgreSQL `external_id` values (**100%** for this sample).
- PostgreSQL complaint count before and after deployment: **19,495,305**. The builder records `database_mutations: 0`; database access for matching was read-only.
- Exact duplicate narrative texts were collapsed. Texts with conflicting product/issue labels were excluded from training.
- Unique narratives remaining for modeling: **16,724** (`2,948` repeated-text rows and `164` conflicting-text groups recorded).
- Local artifacts:
  - `data/narrative_nlp/narratives.sqlite3`: matched sample and original published narrative text; ignored by Git.
  - `artifacts/narrative_nlp/narrative_models.joblib`: TF-IDF vectorizer and trained classifiers.
  - `artifacts/narrative_nlp/source_availability.npz`: sorted source complaint IDs and packed narrative-presence flags.
  - `artifacts/narrative_nlp/dataset_metadata.json` and `evaluation.json`: provenance, split details, metrics, and confusion matrices.
- These assets are packaged into the Docker API image. PostgreSQL, its volume, the original M5 V2 artifact, regulatory corpus, and retrieval/FAISS assets were preserved.
- The SQLite sample stores the published narratives after the common-identifier screening pass; raw source text is not logged or persisted in this local sample.

## NLP architecture

- Preprocessing applies Unicode normalization, HTML removal, whitespace normalization, and masking for common emails, phone numbers, SSNs, URLs, and long numeric IDs. Raw narrative text is not logged. The screen is not a guarantee that every personal detail is removed.
- Separate product and issue classifiers use word/phrase TF-IDF (`ngram_range=(1, 2)`, `min_df=2`, maximum 50,000 features) and balanced Logistic Regression.
- Vocabulary is fitted on the training partition only. The split sorts by received date and then complaint ID, targeting 70% train, 15% validation, and 15% test. Because source dates have day-level granularity, records on a boundary date can fall on either side of a split.
- The training partition supports **19 product classes** and **90 issue classes**. Test rows with labels not represented in training are excluded from scored metrics and counted in label coverage.
- Keyword display uses high-weight TF-IDF terms from the screened text. The module does not generate a narrative summary or sentiment label.
- Model outputs are category predictions, not calibrated probabilities. They do not determine complaint merits, legal violations, or fraud.

## Test-set results

The temporal test set contains 2,509 rows. Metrics are measured only on the built sample and should not be generalized to all CFPB complaints.

| Target | Scored / test rows | Label coverage | Macro precision | Macro recall | Macro F1 | Weighted F1 | Accuracy |
|---|---:|---:|---:|---:|---:|---:|---:|
| Product (19 classes) | 2,509 / 2,509 | 100.00% | 0.3533 | 0.2968 | 0.2994 | 0.7452 | 0.7083 |
| Issue (90 classes) | 2,496 / 2,509 | 99.48% | 0.2037 | 0.1899 | 0.1708 | 0.3587 | 0.3470 |

Full confusion matrices and validation metrics are in the generated `evaluation.json`. The difference between weighted and macro scores reflects substantial class imbalance. In particular, issue classification is not accurate enough for unsupervised decision-making.

## Example verified output

Input: an actual matched CFPB record's screened narrative (full text intentionally omitted from this report):

- Source labels: `Money transfers` / `Other transaction issues`
- Model predictions: `Money transfers` / `Other transaction problem`
- API status: `available`; eight TF-IDF keywords returned
- Summary: `null` (not generated)

This example demonstrates a real local inference result. The complaint narrative itself is not reproduced here.

## API and frontend

- `GET /api/complaints/{complaint_id}/narrative-intelligence`
- Reviewer/admin authentication is required. An unauthenticated live API request returned **401**; an authenticated reviewer request returned a matched narrative and both predictions.
- A complaint ID absent from the source snapshot is reported as unverified. A source narrative outside the local sample is distinguished from a confirmed record with no public narrative.
- The Complaint Explorer detail view contains **Complaint Narrative Intelligence**, including availability, screened narrative, source and predicted labels, keywords, model information, and limitations. It displays the required unavailable message when the source confirms an empty narrative.
- The API does not send narrative text to an LLM or paid provider. The optional summary is not implemented.

## Verification evidence

| Check | Result |
|---|---|
| `.\.venv\Scripts\python.exe -m pytest -q --ignore=artifacts\backups` | **97 passed**, exit code 0; 5 existing SHAP deprecation/behavior warnings |
| `.\.venv\Scripts\python.exe -m pytest tests\test_narrative_intelligence.py -q` | **9 passed**, exit code 0 |
| `npm run build` in `frontend` | **Passed**, including TypeScript build |
| `npm run lint` in `frontend` | **Passed** |
| `npm run test:e2e -- --grep narrative` in `frontend` | **2 passed**, exit code 0; synthetic fixtures explicitly marked as fixtures |
| `docker compose build frontend` / frontend restart | **Passed** |
| `docker compose build api` / API-only restart | **Passed**; API and PostgreSQL healthy, frontend responding |
| Authenticated request to the deployed Docker API using the matched sample | **200**, both predictions returned |
| Unauthenticated request to the narrative API | **401** |
| Existing M5 V2 regression tests | **5 passed**; existing model artifact was not retrained or replaced |
| PostgreSQL complaint count after Docker API deployment | **19,495,305** |
| Paid API calls for this implementation/verification | **None** |

Browser tests intercept the new narrative endpoint with clearly labelled synthetic payloads to verify the available and unavailable UI states. The real endpoint and real model inference were separately exercised against the rebuilt Docker API and actual matched sample.

## Limitations and run instructions

- Narrative availability and labels reflect the pinned August 2026 snapshot; newer CFPB records are unverified until the module is deliberately rebuilt.
- Narrative presence is self-selected and not representative of all complaints. The models were trained on 20,000 narratives and have especially low issue macro-F1.
- Common direct identifiers are masked, but automated screening can miss personal information. Review before sharing narrative text.
- The first narrative request in a fresh Docker API process took **20.79 seconds** in this environment while loading the model and source-availability index. A cold local-process inference also completed in approximately **43 seconds**; a subsequent warm local analysis took under one second.
- Build the sample and artifacts from the project root (this downloads the pinned snapshot if it is not cached):

  ```powershell
  .\.venv\Scripts\python.exe scripts\build_narrative_nlp.py --sample-size 20000
  ```

- Then package/restart only the API service:

  ```powershell
  docker compose build api
  docker compose up -d --no-deps api
  ```

- No new Python or frontend dependency was added. Summary and sentiment remain intentionally unimplemented; narrative predictions require human review.
