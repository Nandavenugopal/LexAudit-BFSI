# LexAudit-BFSI Project Master Knowledge Base

**Purpose:** A source-grounded reference for understanding, demonstrating, maintaining, and learning the existing LexAudit-BFSI application.  
**Project root:** `C:\Users\vasil\Downloads\project`  
**Knowledge-base snapshot:** 2026-12-05  
**Authoritative project reference:** `Project Evaluation Feedback.pdf`, interpreted with the implementation and verification caveats in this document.

> This describes the application that exists in this workspace, not a proposed rebuild. Code presence is not proof of runtime behavior. Claims are labeled as source-inspected, runtime-verified, historical evidence, or unverified. No credentials or `.env` values are included.

## How to use this guide

- Start with **What the application does** and **Architecture at a glance** for a beginner overview.
- Use the **file-by-file inventory** and **file connection map** to find implementation details and line references.
- Use **API reference**, **database**, **ML/NLP**, and **regulatory analysis** when investigating a concrete workflow.
- Treat the **project feedback PDF** as the original direction and milestone blueprint. Its later pages contain generated guidance and conversational material as well as project content; they are not evidence that every suggested component was implemented.
- Check the **verification ledger** before describing a feature as working. Historical results are identified separately from the latest browser run.

### Evidence labels

| Label | Meaning |
|---|---|
| **Source-inspected** | Confirmed by reading an implementation, schema, configuration, migration, or test in this workspace. |
| **Runtime-verified** | Exercised in a recorded command or test run; the evidence and scope are stated. |
| **Historical evidence** | Reported by a previous audit or validation document; not re-executed for this knowledge-base task. |
| **Unverified** | The source or report suggests behavior, but current evidence does not establish that it works. |
| **Reference guidance** | A requirement or recommendation in the evaluation PDF; not necessarily implemented. |

## 1. What the application does

LexAudit-BFSI is a local financial-complaint decision-support application. Its intended use is to let an analyst inspect public CFPB complaint metadata, request an estimate of a historical complaint-response outcome, search official regulatory text, generate a cautious evidence-linked analysis, review that analysis as a human, and export audit/review information.

The application is **not** a legal decision-maker. A complaint is an allegation; a model score is not a probability of a violation; retrieved regulation is not proof of applicability; and neither AI output nor SHAP-style explanation establishes that an organization violated a law. Human review, source traceability, and uncertainty are integral to the intended workflow.

### Beginner summary

Think of the system as four connected tools:

1. **Complaint browser:** reads complaint records and lets the user search and inspect metadata.
2. **Historical outcome estimator:** applies the existing M5 V2 model to selected complaint-time metadata. Its target is the historical CFPB `timely_response` label, with `No` treated as the untimely class.
3. **Regulation evidence search and analysis:** searches an ingested eCFR corpus using lexical and vector retrieval; optionally asks a local Qwen model through Ollama to produce a structured analysis grounded in the retrieved passages.
4. **Review and reporting:** stores reviewer decisions and audit evidence, and provides JSON/CSV downloads.

The separate **Complaint Narrative Intelligence** module adds a small, locally sampled narrative corpus and TF-IDF/Logistic Regression classification. Its coverage is not the same as the full complaint database: an existing complaint may not have a verified narrative match.

As of 2026-12-05, a reviewer can select an existing complaint and run a unified workflow that connects M5 V2 prediction, narrative findings when available, the existing regulatory retrieval/analysis service, citation validation, and reviewer persistence. This is orchestration of the existing modules, not a second model or retrieval implementation. Module failures and unavailable evidence are surfaced as partial results and limitations where safe to continue.

## 2. Scope, evidence, and preservation

### Audit boundaries

- The project root and its project-owned source/configuration/documentation were inspected; dependency directories, virtual environments, caches, build outputs, and binary contents are not treated as source code.
- Large complaint datasets, Parquet files, SQLite databases, model binaries, FAISS indexes, and backup contents are inventoried by location/purpose without dumping their contents.
- `.env` and secret values are deliberately excluded. Environment-variable **names** may be documented.
- The prior final release report is a useful historical source, but this guide distinguishes its claims from direct source inspection and the latest recorded test evidence.
- The original PostgreSQL database, complaint records, model artifacts, regulatory corpus, FAISS index, and backups are protected assets; this documentation task does not intentionally modify them.

### Authoritative PDF caveat

The supplied PDF contains 96 pages. Page 1 introduces the project concept. Later pages include a mixture of project discussion, a proposed implementation handbook, milestone prompts, and unrelated hiring-program material. The PDF contains both aspirational architecture (for example, future NLI checks, calibrated models, or API shapes) and implementation guidance. This guide will not present those suggestions as implemented unless the current source or test evidence supports that claim.

### Workspace inventory snapshot

The 431-file inventory below is the **2026-12-02 snapshot** and was not recounted during this 2026-12-05 update. Of those files, 241 matched the source/configuration/documentation text-file set; 37 additional text-like files were data or visual assets (32 CSV files, 4 SVG files, and 1 JSONL corpus file). Three environment files (`.env`, `.env.example`, and `.env.port-backup`) were catalogued by filename only; their contents remain excluded. The count excluded dependency directories, virtual environments, caches, build/test output, logs, and `.env` values.

## 3. System architecture

```mermaid
flowchart LR
  User[Analyst or reviewer] --> UI[React + TypeScript SPA]
  UI -->|HTTP / JSON| API[FastAPI]
  API --> PG[(PostgreSQL)]
  API --> M5[M5 V2 LightGBM artifact]
  API --> NLP[Narrative sample SQLite + TF-IDF models]
  API --> RET[BM25 + BGE / FAISS + RRF]
  RET --> ECFR[Versioned eCFR JSONL corpus]
  API --> OLLAMA[Local Ollama / Qwen 2.5 3B]
  OLLAMA --> V[Structured output and citation checks]
  RET --> V
  V --> PG
  PG --> Review[Audit runs, evidence, decisions, logs]
  Review --> UI
  UI --> Export[Browser-generated JSON / CSV]
  CFPB[CFPB snapshots] --> ETL[Python / DuckDB ingestion and evaluation]
  ETL --> PG
  ETL --> NLP
```

**Diagram note:** The front end calls FastAPI; it does not connect directly to CFPB. The complaint source snapshots and processed data are local project assets. Retrieval currently reads the versioned JSONL corpus and FAISS index from files, even though regulatory document/chunk tables also exist in PostgreSQL. The narrative sample and model are isolated from the main complaint table. Sources: [backend/app/main.py](./backend/app/main.py#L1), [backend/app/services/regulatory_analysis.py](./backend/app/services/regulatory_analysis.py#L457), [backend/app/services/narrative_intelligence.py](./backend/app/services/narrative_intelligence.py#L11), [docker-compose.yml](./docker-compose.yml).

### Runtime components and responsibilities

| Component | Responsibility | Evidence |
|---|---|---|
| React SPA | Six workspace screens, API calls, authentication session in browser `sessionStorage`, client-side exports, responsive navigation. | [frontend/src/App.tsx](./frontend/src/App.tsx#L276), [frontend/src/components/AppNavigation.tsx](./frontend/src/components/AppNavigation.tsx#L1) |
| FastAPI | Public complaint lookup and health routes; authenticated prediction, narrative, regulatory, review, and integrated-triage operations. | [backend/app/main.py](./backend/app/main.py#L14) |
| PostgreSQL | Complaint metadata, prediction analyses, audit reports/evidence, review decisions, and audit-log records. | [backend/app/models/entities.py](./backend/app/models/entities.py#L10) |
| M5 V2 | Loads the existing serialized preprocessor and LightGBM model at inference; it is not retrained by the API. | [ml/inference.py](./ml/inference.py#L13) |
| Narrative NLP | Queries a separate, matched sample store and loads separate TF-IDF/Logistic Regression artifacts. | [backend/app/services/narrative_intelligence.py](./backend/app/services/narrative_intelligence.py#L11) |
| Regulatory retrieval | Combines dense and lexical rankings; returns original source chunk text and metadata after fusion. | [retrieval/hybrid.py](./retrieval/hybrid.py#L80) |
| Local model | Ollama exposes an OpenAI-compatible local API. Local is the default; OpenAI is used only when explicitly selected. | [backend/app/services/regulatory_analysis.py](./backend/app/services/regulatory_analysis.py#L476) |
| Docker Compose | Runs PostgreSQL, API, and Nginx-served front end; health checks gate API/front-end startup. | [docker-compose.yml](./docker-compose.yml) |

### Unified complaint-to-evidence workflow

The reviewer/admin-protected `POST /api/triage/{complaint_id}` endpoint and its job/polling routes orchestrate the existing components:

1. Load the selected complaint's structured metadata and run the existing M5 V2 inference pipeline.
2. Request narrative analysis from the existing narrative service. It records source availability and classifier findings without including raw narrative text in the consolidated report.
3. Call the existing regulatory analysis/retrieval service and retain only source-validated citations and evidence.
4. Return a consolidated report with complaint details, prediction/threshold, narrative and regulatory module statuses, citation-validation result, limitations, and a human-review recommendation.
5. Continue with explicit partial/unavailable states when a module fails. Citation-validation failure abstains and does not persist unvalidated evidence.
6. Persist the report in `audit_runs`, the prediction in `analyses`, validated source excerpts in `audit_evidence`, and reviewer decisions in `human_reviews` with audit-log entries. No new database table or migration was added.

The UI starts the workflow for a selected complaint, polls the existing in-process job endpoint, renders module/result states, and links the saved audit into the review queue. Job status is process-local; the completed report/evidence and reviewer decision are persisted. This remains decision support: the M5 target is response timeliness, not fraud, misconduct, or a legal violation.

### Implemented stack versus PDF proposal

- **Present in source/config:** Python 3.11 in the API image, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL, DuckDB for batch/analytical work, pandas, LightGBM, scikit-learn, BGE embeddings, native FAISS, `rank-bm25`, React 19, TypeScript, Vite, Playwright, Nginx, and Docker Compose.
- **Not evidenced as the current front-end stack:** the PDF architecture description mentions Tailwind and Recharts, but `frontend/package.json` has no such dependencies. Current visuals use the project's own CSS and reusable SVG/CSS components; charts are distribution bars rather than Recharts visualizations.
- **Not evidenced as an implemented compliance capability:** the PDF discusses NLI verification and “breach” identification. The shipped code validates citation provenance and requires human review; it does not establish a legal violation and does not run an NLI model in the API.
- **Model scope differs from the original proposal:** M5 V2 is a structured-metadata historical response-timeliness model, not an outcome/monetary-relief model with narrative embeddings.

## 4. Verification ledger

### Latest implementation and verification (2026-12-05)

| Area | Evidence status | Recorded result / limitation |
|---|---|---|
| Backend test suite | Runtime-verified | PowerShell: `$env:PYTHONPATH = 'backend'; .\.venv\Scripts\python.exe -m pytest -q` → **103 passed**; five non-failing SHAP/LightGBM warnings. |
| Frontend build and lint | Runtime-verified | `npm run build` and `npm run lint` passed. |
| Playwright regression | Runtime-verified | All **7 tests passed** after the API/frontend images were rebuilt and force-recreated; `.last-run.json` reported `passed`, zero failed. |
| Unified workflow API | Runtime-verified | A direct API run used the real M5 V2 model/TreeSHAP, matched local narrative sample, existing eCFR retrieval, and local Ollama. It returned HTTP 200, validated citations, and persisted validated evidence/report in temporary SQLite. Raw narrative text was not included in the persisted consolidated report. |
| Playwright UI workflow and reviewer journey | Runtime-verified | UI workflow state rendering, review sign-in, persisted decisions after reload/sign-out, exports, narrative states, and responsive screens passed. The triage UI test uses an explicitly synthetic intercepted async-job response; it is not itself a live browser-to-Ollama test. Screenshots went to a unique temporary directory, not the existing project screenshots. |
| Docker services | Runtime-verified | `docker compose build api frontend` and `docker compose up -d --no-deps --force-recreate api frontend` succeeded; API/PostgreSQL health checks were healthy and frontend returned HTTP 200. Both app containers ran the built images. PostgreSQL container and `project_postgres_data` volume were not recreated. |
| CFPB complaint data | Runtime-verified | Exact count endpoint returned **19,495,305** before and after E2E and after deployment. The E2E helper temporarily seeds marker-tagged audit/review rows and cleans up those rows; complaint records were not modified. |
| Preserved assets and configuration | Runtime-verified | `.env` hash unchanged; existing PostgreSQL container/volume remained attached. No model or retrieval-index artifact was trained, rebuilt, or overwritten. |

The Playwright seed helper uses the configured database session, inserts marker-tagged test audit rows, and removes only those marked rows in cleanup. Run it only against a database where temporary test audit/review records are acceptable; its test fixture is not a separate SQLite store in the 2026-12-05 Compose run.

### Earlier verification snapshot (2026-12-02; retained for history)

The previous report recorded an isolated SQLite setup for one earlier browser run. The 2026-12-05 run above is the current evidence and used the local Compose services.

| Area | Historical result / limitation |
|---|---|
| Complaint database count | 19,495,305 before and after the earlier E2E run. |
| Frontend build and lint | Passed in the earlier standalone validation. |
| Playwright | Six tests passed, zero failed, zero skipped in the earlier run. |
| Backend tests | The earlier release report records 97 passed; an older runtime report records 88. |
| Local Qwen / citation validation | An earlier report records a real local Qwen analysis, persisted audit evidence, and validated eCFR citation. |
| Docker health | An earlier report records healthy Compose API/PostgreSQL and HTTP responses. |

### Root cause of earlier Playwright sign-in failures

The earlier runner invocation misspelled `LEXAUDIT_E2E_BASE_URL` as `LEAUDIT_E2E_BASE_URL`. The Playwright config therefore used its default base URL instead of the isolated Vite server. The shared reviewer assertion itself was not defective, and no authentication or test-source weakening was made. An intermediate corrected run also found the isolated SQLite file had no schema; that schema was initialized only in the temporary test database. The final full suite then passed.

## 5. Original project requirements versus current implementation

This section maps the evaluation PDF's concepts and milestones to actual source evidence, marking each as implemented, partial/changed, future guidance, or not evidenced. The original concept mentions broader ambitions such as outcome calibration, text embeddings in the main risk model, NLI consistency verification, and additional regulatory coverage. Those are not automatically equivalent to the current implementation.

### What the evaluation PDF asks for

The PDF presents a project idea and an evolving build blueprint, not a single normalized specification:

- **Pages 1 and 4–7:** introduce a CFPB/eCFR complaint-intelligence system; recommend an outcome model plus regulatory evidence retrieval; caution against equating model predictions or complaint allegations with legal violations.
- **Pages 23–27:** describe source verification, ETL, PostgreSQL/DuckDB, LightGBM, BGE embeddings, FAISS/BM25, FastAPI, React, and Docker as the intended technology areas.
- **Pages 36–42:** require a verified prediction target, prediction-time definition, leakage control, time-aware splits, baseline comparisons, appropriate metrics, calibration where justified, and non-causal interpretation of SHAP.
- **Pages 43–51:** describe official eCFR ingestion, section-aware chunks, dense and lexical retrieval, reciprocal-rank fusion, structured analysis, citation validation, prompt-injection safeguards, and abstention.
- **Pages 52–67:** give illustrative—not current—API routes, database tables, UI pages, security controls, and testing recommendations.
- **Pages 68–87:** contain implementation prompts and a 21-stage sequence, M0–M20. These are instructions for a staged build; their presence does not establish that each milestone was implemented or evaluated.
- **Pages 88–96:** include a conceptual demo/interview guide and unrelated or conversational content. This material is not a substitute for source verification.

The project has since been narrowed and corrected in important ways: prediction means a historical CFPB response-timeliness estimate, not legal risk; narrative data availability is treated as source-dependent; local Qwen is the normal regulatory-analysis provider; paid OpenAI remains optional; and analysis requires citations and human review. The implementation status below is grounded in the repository.

### Reference milestone sequence (planned work, not completion status)

| Milestone | PDF topic |
|---|---|
| M0 | Repository initialization |
| M1 | Data source verification |
| M2 | ETL pipeline |
| M3 | Data exploration |
| M4 | ML baseline |
| M5 | LightGBM model |
| M6 | SHAP explainability |
| M7 | Regulatory ingestion |
| M8 | Regulatory chunking |
| M9 | Dense retrieval |
| M10 | BM25 |
| M11 | Hybrid retrieval |
| M12 | Retrieval evaluation |
| M13 | Evidence-grounded AI analysis |
| M14 | Citation verification |
| M15 | Backend API |
| M16 | PostgreSQL integration |
| M17 | React frontend |
| M18 | Human review |
| M19 | Reports |
| M20 | Docker deployment |

The PDF calls most stages essential and labels SHAP and report generation recommended in its roadmap (pages 86–87). The implementation-status matrix later in this document is the authoritative place to see which behavior is present and what has runtime evidence.

### Requirement-to-implementation status

| Project area | Current implementation | Assessment |
|---|---|---|
| CFPB ingestion and schema checks | Chunked CSV/Parquet ingestion and preflight scripts; separate source snapshots are documented. | Implemented as ETL tooling; rerunning import is a data operation and is not part of ordinary startup. |
| Main complaint store | PostgreSQL `complaints` rows with indexed internal and external identifiers and JSON source payload. | Present; latest recorded exact count is 19,495,305. |
| Baseline and M5 | Baseline scripts plus M5 V2 LightGBM, target-specific feature preparation, validation-selected threshold, and an independent 2026 evaluation report. | Implemented; evaluation exposes poor M5 recall at its operating threshold. |
| Complaint narratives | Separate 20,000-row sample, matched to existing complaint IDs, with separate product/issue classifiers. | Implemented, limited sample; low macro-F1, especially issue classification. |
| eCFR ingestion/chunking | Three Title 12 regulatory parts, paragraph-aware chunks, source URL/hash/snapshot metadata. | Implemented for parts 1005, 1022, and 1026; not all Title 12 or all appendices. |
| Dense/lexical retrieval | BGE-small embeddings, FAISS, BM25, reciprocal-rank fusion. | Implemented; index/corpus are file artifacts. |
| Regulatory analysis | Local Qwen default; structured response validation, citation/source checks, explicit abstention, audit persistence. | Implemented; CPU latency and factual/legal limitations remain. |
| Unified complaint-to-evidence analysis | Reviewer/admin triage endpoint composes M5 V2, existing narrative NLP, existing regulatory retrieval/analysis and citation validation; supports partial module results and persisted reviewer decisions. | Implemented without a duplicate model/retriever or new database tables; the M5 output remains a timeliness signal, not proof of a violation. |
| Citation verification | Runtime checks bind returned citations to retrieved chunks; standalone M14 verifier additionally checks corpus, snapshot, source hash, and retrieval membership. | Implemented as evidence validation, not legal validation or NLI. |
| Human review and reports | Persisted decision history, audit log, JSON/CSV browser exports. | Implemented and covered by the 2026-12-05 Playwright run. |
| Front end and deployment | Six responsive pages, Docker Compose, loopback defaults and Nginx headers/rate limiting. | Implemented for local academic use; not a hardened public production deployment. |
| Authentication | Shared role credentials from environment exchanged for signed JWT sessions. | Implemented; no individual identity provider/account-management flow. |

## 6. Database and data

### Different datasets are not interchangeable

The workspace includes multiple snapshots and representations. Their row counts describe different assets and must not be conflated:

| Asset/report | Documented size and date | How it is used |
|---|---:|---|
| Main PostgreSQL complaint table | 19,495,305 rows, rechecked 2026-12-05 | Complaint search/detail and model input lookup. This is the preserved operational data set. |
| Full narrative mirror | 17,021,062 source rows; 3,835,352 non-empty narratives; snapshot 2026-08-11 | Pinned Hugging Face Parquet source for the separate narrative sample and availability index. |
| Narrative local sample | 20,000 non-empty narratives, all 20,000 matched in recorded build metadata | Local narrative detail lookup and classifier training/evaluation sample; not a PostgreSQL import. |
| `cfpb_august_2026.zip` source profile | 667,140 rows, 16 fields in the data-source report | A separately documented archive/profile, not the count of the main PostgreSQL table or the narrative mirror. |

Sources: [FINAL_RELEASE_READINESS_REPORT.md](./FINAL_RELEASE_READINESS_REPORT.md), [artifacts/narrative_nlp/dataset_metadata.json](./artifacts/narrative_nlp/dataset_metadata.json), [docs/data_source_report.md](./docs/data_source_report.md), [docs/data_dictionary.md](./docs/data_dictionary.md). The narrative-source and archive sizes come from those reports; the live PostgreSQL count was rechecked through the exact-count endpoint on 2026-12-05 (see section 4).

### ETL and data-quality flow

1. [scripts/ingest_cfpb_full.py](./scripts/ingest_cfpb_full.py#L1) reads the archived CFPB CSV ZIP in 200,000-row chunks, verifies the expected field names, converts blanks/dates, and writes compressed Parquet chunks. It refuses to mix with existing chunk outputs.
2. The schema audit, target audit, and EDA scripts profile missingness, duplicate complaint IDs, response labels, distributions, and leakage-sensitive fields. See the [scripts/](./scripts) inventory in section 10 and the generated reports under [docs/](./docs).
3. [scripts/import_cfpb_complaints_to_db.py](./scripts/import_cfpb_complaints_to_db.py#L1) stages batches in a temporary PostgreSQL table, checks ID lengths first, and uses `ON CONFLICT (external_id) DO NOTHING`; it compares before/after counts and refuses to accept a decreased or empty database. It is an import command, not a startup step. Do not rerun it without understanding its scope and the active database URL.
4. Narrative sampling uses DuckDB directly against pinned Parquet and read-only database queries for the sample's complaint-ID match. It writes the sample to an isolated local SQLite database and writes separate artifacts; metadata records `database_mutations: 0`.
5. Regulatory chunking preserves source snapshot, official URL, section, source hash, hierarchy, and paragraph labels. The narrative availability index is streamed in batches instead of loading the complete Parquet file into memory.

### PostgreSQL entities and relationships

The current SQLAlchemy definitions are in [backend/app/models/entities.py](./backend/app/models/entities.py#L10). Model classes are mapped as follows:

| Table | Key fields / purpose | Relationships |
|---|---|---|
| `complaints` | Internal integer key, unique external complaint ID, date/product/issue/company/state, JSON raw payload. | Parent of `analyses` and optionally `audit_runs`. |
| `analyses` | Prediction label, uncalibrated risk score, model version, serialized explanation. | Foreign key to `complaints`. |
| `feedback` | Legacy analysis feedback decision and comments. | Foreign key to `analyses`; current review UI uses `human_reviews` instead. |
| `regulatory_documents` | Title/part, regulation name, snapshot, source URL and SHA-256. | Parent of optional `regulatory_chunks`. |
| `regulatory_chunks` | Chunk ID, CFR citation, heading, content, source URL, snapshot/effective date, metadata JSON. | Optional foreign key to `regulatory_documents`. The active retriever reads JSONL/FAISS files, not this table. |
| `audit_runs` | Complaint link, completed/abstained status, corpus snapshot, provider, complete JSON report. | Parent of `audit_evidence` and `human_reviews`. |
| `audit_evidence` | Citation/chunk ID, CFR citation, official source URL, exact quote, validation status and source metadata. | Foreign key to `audit_runs`. |
| `human_reviews` | Reviewer actor label, decision, comments, timestamp. | Foreign key to `audit_runs`; repeated decisions are appended. |
| `users` | Unique email, role, active flag. | Present in schema; the current login code does not authenticate from this table. |
| `audit_logs` | Actor label, action, entity type/ID, JSON details. | Written alongside regulatory runs and human decisions. |

The first migration creates complaint/analysis/feedback tables; the second adds audit, regulatory, user, and review tables; the third adds complaint search indexes. See [backend/migrations/versions/6e7a3909ece9_create_complaint_analysis_feedback_.py](./backend/migrations/versions/6e7a3909ece9_create_complaint_analysis_feedback_.py), [backend/migrations/versions/b5c352d92950_add_regulatory_audit_and_review_.py](./backend/migrations/versions/b5c352d92950_add_regulatory_audit_and_review_.py), and [backend/migrations/versions/c8d4e1f2a301_add_complaint_search_indexes.py](./backend/migrations/versions/c8d4e1f2a301_add_complaint_search_indexes.py). Compose starts the API with `alembic upgrade head` before Uvicorn; do not edit or reset a live database as a substitute for migrations.

### Data and artifact boundaries

- The main complaint dataset is in PostgreSQL. Complaint list/search endpoints select only response fields; detail reads supplemental attributes from `raw_payload`.
- Prediction runs are optionally persisted in `analyses` when an existing `complaint_id` is supplied.
- Unified triage persists the consolidated report in `audit_runs`, its M5 prediction in `analyses`, and source-validated citation excerpts in `audit_evidence`; raw narrative text is excluded from that consolidated report. Reviewer decisions are appended to `human_reviews` with audit-log entries. Invalid citations are not persisted as validated evidence.
- The triage feature reuses the existing tables and migrations; no schema/table migration was added for it.
- Standalone regulatory analysis reports and associated citation records are persisted together in one database transaction, then the reviewer decision is stored separately and appended to the audit log.
- Narrative content is in [data/narrative_nlp/](./data/narrative_nlp), with classifier/source-availability metadata in [artifacts/narrative_nlp/](./artifacts/narrative_nlp). It is not added to PostgreSQL complaint rows.
- Regulatory source chunks and FAISS artifacts are under [data/regulatory/](./data/regulatory) and [artifacts/retrieval/indexes/](./artifacts/retrieval/indexes). These are not rebuilt on ordinary API requests.
- Docker stores PostgreSQL data in the named `postgres_data` volume. Use `docker compose down` to stop services; never use `docker compose down -v` unless intentionally deleting persistent database data.
- The Playwright seed helper uses the database configured for its host Python process and is not automatically isolated. It temporarily writes marker-tagged audit/review fixtures and removes only the marked rows. On 2026-12-05 the complaint count stayed exact before/after; run E2E only against a database where temporary test audit rows are acceptable.

## 7. Machine learning and narrative NLP

### M5 V2 structured prediction

**Purpose:** estimate whether a historical CFPB complaint received a timely company response, using information intended to be available at receipt time. The positive class is `timely_response = No` (untimely). This is not a complaint severity, fraud, legal-risk, or violation prediction.

**Feature flow:** [ml/features.py](./ml/features.py#L25) maps `Yes` to class 0 and `No` to class 1. It derives `received_year` and `received_month` from `date_received`; the model uses product, sub-product, issue, sub-issue, company, state, submission channel, year, and month. It excludes the response outcome and post-receipt/response-related fields, complaint ID, ZIP, and tags. [ml/preprocessing.py](./ml/preprocessing.py#L21) imputes/categories and one-hot encodes with infrequent-category handling; the numeric date parts are imputed/scaled.

**Training design:** [ml/train_m5_v2.py](./ml/train_m5_v2.py#L195) reads the saved M4 sample and makes chronological partitions: training through 2023, 2024 validation, 2025 diagnostic test. It samples all untimely rows and 10% of timely training rows, applies inverse inclusion weights 1 and 10 respectively, chooses model parameters by validation PR-AUC, and tunes the threshold only on validation data. No post-hoc calibration is applied. The model bundle is stored separately at [artifacts/models/lexaudit_m5_lightgbm_v2.joblib](./artifacts/models/lexaudit_m5_lightgbm_v2.joblib); the API's [ml/inference.py](./ml/inference.py#L13) loads it lazily and returns the model name/version, score, threshold, operating mode, explanation status/method/message, limitations, and top SHAP factors when available.

**Prediction API input:** required `date_received` and at least one of the model metadata fields; optional `complaint_id`; optional operating mode `balanced_f1` or `high_recall_triage`. `high_recall_triage` uses a fixed 0.03 threshold. The standard mode uses the stored validation threshold (0.102 in the V2 metadata). The response calls the score uncalibrated and uses a non-legal interpretation string. If a valid complaint ID is supplied, the API writes an `Analysis` record; an unknown optional ID does not create one.

**Evaluation evidence (not a promise of future performance):**

| Evaluation | M5 V2 result | Interpretation |
|---|---|---|
| 2024 validation sample | 136,636 rows; threshold 0.102; precision 0.6239, recall 0.1873, F1 0.2881, PR-AUC 0.1896, ROC-AUC 0.9749, Brier 0.00249. | Threshold selected on validation; class distribution is highly imbalanced. |
| 2025 diagnostic sample | 272,587 rows; precision 0.1026, recall 0.0183, F1 0.0310, PR-AUC 0.0801, ROC-AUC 0.9623. | Diagnostic only; 2025 had already been inspected and is not an untouched holdout. |
| 2026 temporal evaluation | 6,812,989 records; precision 0.1545, recall 0.0242, F1 0.0419, PR-AUC 0.0878, ROC-AUC 0.9706, Brier 0.00386 at threshold 0.102. | The report states no training/tuning/calibration on 2026; November was incomplete. At the standard threshold, recall is very low. |

Metric sources: [docs/ml/m5_model_card_v2.md](./docs/ml/m5_model_card_v2.md), [docs/ml/2026_holdout_evaluation.md](./docs/ml/2026_holdout_evaluation.md), and [artifacts/models/lexaudit_m5_metadata_v2.json](./artifacts/models/lexaudit_m5_metadata_v2.json). A high ROC-AUC does not negate weak precision/recall at an operating threshold or prove causal effects. The in-app score is not calibrated as a real-world probability. Company identity may contribute to memorization/drift.

#### Per-prediction SHAP explainability (added 2026-12-05)

- Prediction uses the existing M5 V2 artifact, preprocessing pipeline, and feature order; this change does not train or replace a model.
- The existing TreeSHAP path explains the individual inference using the transformed model input and groups contributions back to complaint-level feature names for display. Positive/negative direction is relative to the model's untimely-response class.
- The API exposes model name/version, decision threshold, score label, explanation method/status/message, top factors, and model limitations. A failed or unsupported SHAP calculation returns an explicit `unavailable` state and no fabricated factors.
- The score is explicitly uncalibrated. SHAP contributions are based on raw LightGBM output, not percentage-point changes in probability, causation, fraud, misconduct, or legal compliance. The UI presents them as decision-support explanations and displays the limitation/warning.

### Complaint Narrative Intelligence (independent module)

- Source: pinned Hugging Face mirror [`vivekkopthsd/cfpb-consumer-complaints`](https://huggingface.co/datasets/vivekkopthsd/cfpb-consumer-complaints), revision `280afed1c919ffc14802e0771b895da323b86a48`, snapshot 2026-08-11. The source metadata records 17,021,062 rows, 3,835,352 non-empty narratives, zero duplicate ID rows, and zero invalid IDs.
- Sample: DuckDB selects 20,000 non-empty narratives deterministically; the recorded build matched 20,000/20,000 source complaint IDs to existing PostgreSQL `external_id` values. It deduplicates normalized text and excludes conflicting text/label duplicates, leaving 16,724 unique training texts.
- Preprocessing: Unicode NFKC, HTML/URL cleanup, whitespace normalization, common email/SSN/phone/long-number masking. This is a best-effort scrub, not a guarantee of anonymity.
- Model: a TF-IDF word unigram/bigram vectorizer (max 50,000 features) and separate balanced Logistic Regression models for product (19 classes) and issue (90 classes). Chronological split; vectorizer fitted on training only. Scores are class labels, not calibrated confidence values.
- Test metrics: product macro-F1 0.2994 (weighted-F1 0.7452, accuracy 0.7083); issue macro-F1 0.1708 (weighted-F1 0.3587, accuracy 0.3470). Issue classification is weak; classes not seen in training cannot be predicted/scored normally.
- API returns the screened published narrative only for a verified match in the local sample, source labels, predicted labels, important TF-IDF terms, snapshot/model metadata, and limitations. It distinguishes `available`, `not_publicly_available`, `available_not_in_local_sample`, and `not_in_source_snapshot`. The exact unavailability text is “Complaint narrative is not publicly available for this record.”
- A record outside the 20,000-row local sample is not equivalent to a record without a public narrative. A complaint outside the pinned snapshot is unverified, not “unavailable.”
- Summary and sentiment are not implemented. The module does not send narrative text to Ollama/OpenAI and does not detect fraud or legal violations.
- The API route is reviewer/admin protected. The UI shows the module in the complaint detail drawer and states that common direct identifiers were screened; source narratives can still contain personal information.

Builder and service: [scripts/build_narrative_nlp.py](./scripts/build_narrative_nlp.py#L1), [backend/app/services/narrative_preprocessing.py](./backend/app/services/narrative_preprocessing.py#L16), [backend/app/services/narrative_intelligence.py](./backend/app/services/narrative_intelligence.py#L27), [tests/test_narrative_intelligence.py](./tests/test_narrative_intelligence.py). Full provenance and measurements are in [NARRATIVE_NLP_IMPLEMENTATION_REPORT.md](./NARRATIVE_NLP_IMPLEMENTATION_REPORT.md).

## 8. Regulatory retrieval and local LLM

### Official corpus and retrieval path

- The chunking report describes a 2026-11-24 Title 12 snapshot from official eCFR XML, scoped to Parts 1005 (Regulation E), 1022 (Regulation V), and 1026 (Regulation Z).
- The chunker produces 457 unique paragraph-aware chunks from 131 sections, targeting at most 3,500 characters without splitting paragraphs. It retains section citations/headings, paragraph labels, hierarchy, snapshot date, source URL, part/source SHA-256, and amendment history. `effective_date` is explicitly null because the current chunking script does not independently extract it. Appendices/material outside the targeted section elements are excluded.
- Dense path: `BAAI/bge-small-en-v1.5` embeddings on CPU, normalized vectors, FAISS `IndexFlatIP` similarity over normalized vectors. The existing saved index is loaded; normal search does not rebuild it.
- Lexical path: BM25 tokenizes legal terms while retaining section-number forms. Hybrid mode merges dense and keyword rankings with Reciprocal Rank Fusion (default RRF constant 60), then restores the source text/metadata by exact chunk ID.
- The active service reads `data/regulatory/processed/ecfr_regulatory_chunks.jsonl` and `artifacts/retrieval/indexes/m9_bge_small_v1`; it does not depend on loading a PostgreSQL regulatory-chunk table for search.

Sources: [scripts/chunk_ecfr_regulations.py](./scripts/chunk_ecfr_regulations.py#L1), [scripts/build_m9_index.py](./scripts/build_m9_index.py#L1), [retrieval/embeddings.py](./retrieval/embeddings.py#L1), [retrieval/faiss_index.py](./retrieval/faiss_index.py#L1), [retrieval/bm25.py](./retrieval/bm25.py#L1), [retrieval/hybrid.py](./retrieval/hybrid.py#L1), [docs/regulatory/m8_regulatory_chunking_report.md](./docs/regulatory/m8_regulatory_chunking_report.md).

### Retrieval-only and model-assisted behavior

1. `POST /api/regulatory/search` performs hybrid retrieval only. It validates official eCFR source URLs, returns source passages, marks `llm_analysis_performed=false`, and does not call an LLM.
2. `POST /api/regulatory/analyze` uses local Ollama by default. The provider-status endpoint probes the configured local model; when Ollama/model is unavailable, analysis reports the issue while retrieval-only search remains available. There is no automatic paid-provider fallback.
3. Local Qwen receives a concise complaint context and one top retrieved passage. It may return cautious summary/relevance text or abstain. The server attaches the citation ID, exact section, source URL, snapshot dates, and quote from the retrieved source itself, then validates the citation against that retrieval result before returning it.
4. A structured report contains summary, `completed`/`abstained` status, relevant source passages, observations, missing information, limitations, and human-review questions. It is not a legal finding; user-provided complaint facts are not independently verified.
5. Analysis, evidence, provider/source metadata, and audit log are persisted in PostgreSQL. Human decisions are submitted separately.

Provider configuration: [backend/app/core/config.py](./backend/app/core/config.py#L1) defaults `REGULATORY_LLM_PROVIDER=local`, `LOCAL_LLM_BASE_URL=http://127.0.0.1:11434/v1`, and model `qwen2.5:3b`. In Docker the Compose override points to the host Ollama service. OpenAI remains available only when explicitly selected and `OPENAI_API_KEY` is configured; local operation does not require that key. The frontend displays provider/model availability.

### Two citation-check layers and their limits

- API-time checks in [backend/app/services/regulatory_analysis.py](./backend/app/services/regulatory_analysis.py#L81) ensure each citation ID belongs to retrieved results, section metadata agrees, URL is on the official eCFR domain/path, and quote text is present in the retrieved chunk. The local flow derives the quote from the source chunk rather than trusting a model-generated quotation.
- The separate M14 verifier in [compliance/validator.py](./compliance/validator.py#L17) can check citation membership against an authoritative JSONL corpus, exact retrieval list, M8 manifest snapshot, part/source SHA-256, official URL, section, and quote. If the original retrieval list is unavailable, it reports `PARTIAL`, not full validation.
- The API persists evidence rows with `validation_status="validated"` only after the runtime service returns its source-checked report. The M14 utility is a separate audit tool; do not infer that every runtime request invokes all manifest/hash checks unless its call path says so.
- The code does not implement NLI entailment, an adjudicator, a legal expert system, or proof of applicability. Valid source provenance proves where a passage came from, not that it applies to the case.

The final release report documents one real local Qwen analysis, source-linked citation validation, and audit persistence. It also documents an initial synchronous client timeout despite completion/persistence; local CPU inference can take roughly a minute. Treat latency and external Ollama availability as demonstration constraints, not as evidence of a paid provider fallback.

## 9. API, frontend, tests, and execution

### API reference

All route registrations are in [backend/app/main.py](./backend/app/main.py#L14); request/response validation is in [backend/app/schemas/](./backend/app/schemas). “Authenticated” means a bearer JWT is required. Complaint browse and health endpoints do not depend on a session.

| Method and path | Access in source | Purpose and persistent effect |
|---|---|---|
| `GET /`, `GET /health`, `GET /api/health/database` | Public | Basic API and SQL connectivity status. |
| `POST /api/auth/login` | Public credential exchange | Shared configured credential → role-scoped, expiring JWT. |
| `POST /api/auth/logout` | Authenticated | Adds current token ID to the process-local revocation map. |
| `GET /api/complaints/stats`, `/filters`, `/search`, `/`, `/{complaint_id}` | Public | Dataset stats/filter options, paginated/filterable search, list and detail. Complaint endpoints cap `limit` at 200. |
| `GET /api/complaints/{id}/narrative-intelligence` | Reviewer/admin | Checks complaint ID, source-availability index and local sample; returns narrative/labels/predictions or differentiated unavailable/unverified state. |
| `POST /api/predictions/` | Authenticated | M5 V2 prediction from structured metadata; response includes model/version, uncalibrated score and threshold, SHAP status/method/message/factors, and limitations; optionally persists an `Analysis` for a valid complaint ID. |
| `GET /api/regulatory/provider-status` | Authenticated | Reports selected LLM provider/model and availability. |
| `POST /api/regulatory/search` | Authenticated | Hybrid retrieval-only, no generation. |
| `POST /api/regulatory/analyze` | Authenticated | Structured regulatory analysis, citation checks, and persisted audit/evidence/log records. |
| `POST /api/regulatory/jobs`, `GET /api/regulatory/jobs/{job_id}` | Authenticated | In-process background analysis job and status lookup. Job state is in memory. |
| `POST /api/triage/{complaint_id}`, `POST /api/triage/{complaint_id}/jobs`, `GET /api/triage/jobs/{job_id}` | Reviewer/admin | Runs M5 V2, narrative NLP when available, regulatory retrieval/analysis and citation validation; returns completed/partial module statuses and persists the report, prediction, validated evidence, and audit records. Background job state is in memory. |
| `GET /api/reviews/stats`, `/audits`, `/decisions` | Reviewer/admin | Audit counts, audit report pages, reviewer decision history. |
| `POST /api/reviews/audits/{audit_run_id}/decision` | Reviewer/admin | Appends decision/comments and audit-log event. |

Role nuance: the `require_reviewer` dependency explicitly permits only reviewer/admin and protects triage and review routes; `require_admin` explicitly checks admin. The current `require_analyst` helper checks that a session exists but does not check the role value, so prediction/regulatory endpoints are authenticated but not technically analyst-exclusive. The `users` database table is not the login source. Shared API credentials map the audit actor to the role string, rather than a unique person. If `AUTH_JWT_SECRET` is omitted, the API creates a random process-local signing key, so tokens will not survive an API restart. These are source facts and limitations, not a change to the auth system.

Request contracts: predictions require `date_received` plus at least one metadata field; regulatory analysis requires at least one complaint text/product/issue field; review decisions are one of `approved`, `rejected`, `escalated`, `needs_information`. Narrative detail returns `404` for an unknown complaint ID and `503` if required local narrative assets are missing. Schemas enforce field lengths and response shapes.

### Frontend screens and their data

The app is a single React stateful workspace in [frontend/src/App.tsx](./frontend/src/App.tsx#L276); navigation uses local `page` state, not a URL router. The API helper sends JSON and bearer headers and turns non-2xx response details into user-visible errors.

| Screen | Behavior |
|---|---|
| Overview | Dataset count/date coverage/distributions, recent complaint rows, audit/review totals, shortcuts. Unfiltered complaint total uses verified EDA metadata when valid; date bounds come from the database. |
| Complaints | Server-side ID/text metadata search, product/issue/company/state/date filters, sorting, page sizes 25–200, record detail drawer, optional selected-row CSV, links into analysis/prediction. Narrative Intelligence loads only for reviewer/admin sessions. Assignment and bulk analysis controls are intentionally disabled. |
| Outcome estimate | Manual or selected-record fields, two operating modes, M5 V2 score/threshold, calibration state, target, model/version, SHAP status and directional top factors, model limitations, and decision-support warning. |
| Regulatory analysis | Local provider status, manual or selected complaint context, retrieval-only action, and a selected-complaint unified workflow action with job progress, partial/error states, consolidated evidence/report, citation status, and a link into review. |
| Review queue | Reviewer sign-in, audit status filters/search, audit evidence details, decision/comments entry, persisted-decision display. Assignment, bulk delete, and priority filters are disabled/unsupported. |
| Reports | Search/status filter, details, JSON/CSV export of the currently loaded/filtered audit page and associated reviews. Exports are generated in the browser rather than by a backend export route. |

Responsive navigation and components are in [frontend/src/components/AppNavigation.tsx](./frontend/src/components/AppNavigation.tsx) and [frontend/src/components/DesignSystem.tsx](./frontend/src/components/DesignSystem.tsx); custom styles and breakpoints are in [frontend/src/DesignSystem.css](./frontend/src/DesignSystem.css#L579) and [frontend/src/App.css](./frontend/src/App.css). The narrative panel explicitly shows screened published text, source and predicted labels, keywords, sample/model version, and limitations; it does not show fabricated replacement text or generate a summary.

### Tests and recorded verification

The backend tests cover API/auth, M5 features/inference, complaint routes/search, narrative preprocessing/matching/permissions, retrieval/chunking, citation validation, and integrated workflow persistence/failure behavior. The latest 2026-12-05 test results are recorded in section 4. In particular, [tests/test_triage_workflow.py](./tests/test_triage_workflow.py) covers successful persistence and reviewer decisions, async job polling, unavailable narrative, narrative/retrieval failures, invalid-citation abstention, and role restrictions.

The six Playwright spec files run **seven tests**: dashboard/M5 and review persistence, narrative available/unavailable states, report exports, review-queue authorization/persistence, unified workflow presentation, and desktop/mobile UI. [frontend/e2e/triage_workflow.spec.ts](./frontend/e2e/triage_workflow.spec.ts) intercepts the async triage response with an explicitly synthetic fixture; the actual integrated API path was separately run with the real local services and temporary SQLite persistence. Thus browser presentation and actual module integration have separate evidence.

Historical reports: [FINAL_RELEASE_READINESS_REPORT.md](./FINAL_RELEASE_READINESS_REPORT.md) records the earlier 97-test release run; [runtime-validation-report.md](./runtime-validation-report.md) records an earlier implementation run with 88 backend tests and four E2E tests. These counts are retained as history and superseded by the 2026-12-05 results above.

### Local Windows setup

Use the existing project environment and root directory. Do not copy secret values into documentation or commands.

**Docker (recommended local demonstration):**

1. Ensure Docker Desktop is running. Create `.env` from [.env.example](./.env.example) only if no local `.env` exists, then configure the required database password, distinct analyst/reviewer/admin credentials, and a random JWT signing secret of at least 32 characters. Keep `.env` private.
2. Ensure Ollama is installed/running and `qwen2.5:3b` is present if local generated analysis is required. The retrieval-only feature works independently of the LLM.
3. If local port 8000 is occupied, set `$env:API_HOST_PORT = '8001'`.
4. From the project root run `docker compose up --build -d`, then `docker compose ps`. Open the front end at `http://127.0.0.1:8080`; API docs are at `http://127.0.0.1:8001/docs` when using the port override. The default PostgreSQL host port is 5433.
5. Verify health through the UI or `/health` and `/api/health/database`. Do not run destructive migrations or import scripts against a database you did not intend to modify.

**Native developer mode:** use the project Python environment; set `$env:PYTHONPATH = 'backend'`; run `uvicorn app.main:app --reload --app-dir backend --host 127.0.0.1 --port 8000` from root. In a second terminal run `Set-Location frontend; npm run dev`; Vite serves port 5173 and proxies `/api` to port 8000. Local analysis requires Ollama at the configured native URL.

**Checks:** from the project root, set `$env:PYTHONPATH = 'backend'` and run `.\.venv\Scripts\python.exe -m pytest -q`; from `frontend`, run `npm run build`, `npm run lint`, and `npm run test:e2e`. Playwright's `seed_audit.py` uses the database configured for the host Python process and temporarily writes marker-tagged audit/review rows; cleanup deletes only rows matching that fixture marker. It is not automatically isolated. Run it only against a database where temporary test audit data is acceptable, and verify cleanup/counts afterward.

**Stop services safely:** `docker compose down` stops containers but leaves the named database volume. Do not append `-v` when preserving database records.

### Environment variables (names only)

`DATABASE_URL`, `LOG_LEVEL`, `APP_ENV`, `DEBUG`, `API_ADMIN_TOKEN`, `API_REVIEWER_TOKEN`, `API_ANALYST_TOKEN`, `AUTH_JWT_SECRET`, `AUTH_TOKEN_TTL_MINUTES`, `REGULATORY_LLM_PROVIDER`, `LOCAL_LLM_BASE_URL`, `LOCAL_LLM_MODEL`, `OPENAI_API_KEY`, and `OPENAI_MODEL`. Compose additionally consumes password/host-port/bind and Docker Ollama URL settings. Values are intentionally omitted.

## 10. File-by-file map

This is a navigation map of maintained project files, not a claim that every line of every ETL or evaluation script was executed. Large data, backups, SQLite stores, model binaries, indexes, caches, `node_modules`, and `.venv` are not expanded. The 2026-12-02 inventory snapshot counted 431 non-excluded files, including 241 source/configuration/documentation candidates and 37 CSV/SVG/JSONL data or visual files; it was not recounted for this update.

### Backend application

| File | Responsibility |
|---|---|
| [backend/app/main.py](./backend/app/main.py#L1) | FastAPI construction, logging and router mounting. |
| [backend/app/core/config.py](./backend/app/core/config.py#L1) | Pydantic environment settings; local LLM defaults. |
| [backend/app/core/security.py](./backend/app/core/security.py#L1) | Shared-token authentication, JWT issue/verify/revoke, role dependencies. |
| [backend/app/db/session.py](./backend/app/db/session.py#L1) | SQLAlchemy engine/session/Base and request-scoped DB dependency. |
| [backend/app/models/entities.py](./backend/app/models/entities.py#L10) | All ORM entity/table definitions. |
| [backend/app/models/__init__.py](./backend/app/models/__init__.py) | Re-exports entities for Alembic metadata loading. |
| [backend/app/api/routes/auth.py](./backend/app/api/routes/auth.py#L17) | Credential login and logout. |
| [backend/app/api/routes/health.py](./backend/app/api/routes/health.py#L10) | PostgreSQL connectivity health check. |
| [backend/app/api/routes/complaints.py](./backend/app/api/routes/complaints.py#L115) | Stats, filters, search, paginated complaint reads and details. |
| [backend/app/api/routes/narrative_intelligence.py](./backend/app/api/routes/narrative_intelligence.py#L17) | Reviewer-protected narrative endpoint. |
| [backend/app/api/routes/predictions.py](./backend/app/api/routes/predictions.py#L17) | M5 V2 endpoint and optional prediction persistence. |
| [backend/app/api/routes/regulatory_analysis.py](./backend/app/api/routes/regulatory_analysis.py#L39) | Provider status, retrieval-only, analysis and background jobs. |
| [backend/app/api/routes/reviews.py](./backend/app/api/routes/reviews.py#L13) | Audit/review history, stats, decision writes and audit log. |
| [backend/app/api/routes/triage.py](./backend/app/api/routes/triage.py#L33) | Reviewer/admin orchestration of M5 V2, narrative NLP, existing regulatory analysis/citation validation, partial results, persisted audit/evidence and in-process jobs. |
| [backend/app/services/regulatory_analysis.py](./backend/app/services/regulatory_analysis.py#L31) | Prompt construction, local/optional provider selection, retrieval, abstention and citation checks. |
| [backend/app/services/narrative_preprocessing.py](./backend/app/services/narrative_preprocessing.py#L16) | Narrative normalization, cleaning and common direct-identifier masking. |
| [backend/app/services/narrative_intelligence.py](./backend/app/services/narrative_intelligence.py#L27) | Read-only SQLite lookup, availability-index match, model loading and inference. |
| [backend/app/schemas/](./backend/app/schemas) | Typed request/response contracts in `auth.py`, `complaint.py`, `narrative_intelligence.py`, `prediction.py`, `regulatory_analysis.py`, `review.py`, and `triage.py`. |
| [backend/migrations/env.py](./backend/migrations/env.py) | Alembic environment and SQLAlchemy metadata setup. |
| [backend/migrations/versions/6e7a3909ece9_create_complaint_analysis_feedback_.py](./backend/migrations/versions/6e7a3909ece9_create_complaint_analysis_feedback_.py) | Initial complaints/analyses/feedback schema. |
| [backend/migrations/versions/b5c352d92950_add_regulatory_audit_and_review_.py](./backend/migrations/versions/b5c352d92950_add_regulatory_audit_and_review_.py) | Audit, evidence, review, regulatory and user tables. |
| [backend/migrations/versions/c8d4e1f2a301_add_complaint_search_indexes.py](./backend/migrations/versions/c8d4e1f2a301_add_complaint_search_indexes.py) | PostgreSQL search indexes. |

### ML, retrieval, compliance, data and tests

| File/group | Responsibility |
|---|---|
| [ml/features.py](./ml/features.py) | M5 target mapping, receipt-time fields, excluded leakage columns. |
| [ml/preprocessing.py](./ml/preprocessing.py) | Categorical/numeric transformer pipeline. |
| [ml/inference.py](./ml/inference.py) | Cached M5 V2 artifact loading, prediction, transformed-feature TreeSHAP factors and explicit explanation availability. |
| [ml/train_m5_v2.py](./ml/train_m5_v2.py) | V2 sampling correction, chronological validation, threshold selection and bundle writing. |
| [ml/train.py](./ml/train.py), [ml/train_m5.py](./ml/train_m5.py), [ml/train_m5_v2.py](./ml/train_m5_v2.py) | Baseline/M5 training paths; do not run to serve inference. |
| [ml/evaluate.py](./ml/evaluate.py), [ml/evaluate_2026_holdout.py](./ml/evaluate_2026_holdout.py), [ml/explain_m6.py](./ml/explain_m6.py) | Baseline/holdout evaluation and M6 SHAP analysis. |
| [retrieval/embeddings.py](./retrieval/embeddings.py) | BGE model loading and normalized document/query embeddings. |
| [retrieval/faiss_index.py](./retrieval/faiss_index.py) | Native FAISS build/load/search and artifact consistency validation. |
| [retrieval/bm25.py](./retrieval/bm25.py) | Standalone BM25 search. |
| [retrieval/hybrid.py](./retrieval/hybrid.py) | Dense + BM25 retrieval, RRF and source metadata restoration. |
| [compliance/citations.py](./compliance/citations.py) | URL, citation-part and normalized quote helpers. |
| [compliance/validator.py](./compliance/validator.py) | Standalone M14 corpus/manifest/retrieval citation audit. |
| [scripts/ingest_cfpb_full.py](./scripts/ingest_cfpb_full.py), [scripts/verify_and_prepare_cfpb.py](./scripts/verify_and_prepare_cfpb.py), [scripts/import_cfpb_complaints_to_db.py](./scripts/import_cfpb_complaints_to_db.py), [scripts/inspect_cfpb_archive.py](./scripts/inspect_cfpb_archive.py), [scripts/verify_live_data.py](./scripts/verify_live_data.py) | CFPB source/ETL/preflight/import/live data tools. |
| [scripts/run_full_eda.py](./scripts/run_full_eda.py), [scripts/eda_and_target_audit.py](./scripts/eda_and_target_audit.py), [scripts/verify_m4_sample.py](./scripts/verify_m4_sample.py), [scripts/run_m4.py](./scripts/run_m4.py) | EDA, target/leakage audit, sample validation and M4 baseline flow. |
| [scripts/train_timely_response.py](./scripts/train_timely_response.py), [scripts/evaluate_untimely_model.py](./scripts/evaluate_untimely_model.py), [scripts/evaluate_m5_calibration_thresholds.py](./scripts/evaluate_m5_calibration_thresholds.py) | Historical outcome model training/evaluation utilities. |
| [scripts/diagnose_ecfr_xml.py](./scripts/diagnose_ecfr_xml.py), [scripts/inspect_ecfr_structure.py](./scripts/inspect_ecfr_structure.py), [scripts/verify_ecfr_sources.py](./scripts/verify_ecfr_sources.py), [scripts/chunk_ecfr_regulations.py](./scripts/chunk_ecfr_regulations.py), [scripts/import_regulatory_chunks_to_db.py](./scripts/import_regulatory_chunks_to_db.py), [scripts/build_m9_index.py](./scripts/build_m9_index.py) | eCFR verification, parsing, chunking, optional import and dense-index build. |
| [scripts/evaluate_m12_extended_benchmark.py](./scripts/evaluate_m12_extended_benchmark.py), [scripts/evaluate_m12_retrieval.py](./scripts/evaluate_m12_retrieval.py), [scripts/evaluate_m12_reviewed_candidates.py](./scripts/evaluate_m12_reviewed_candidates.py), [scripts/export_m12_candidate_review.py](./scripts/export_m12_candidate_review.py), [scripts/export_m12_label_review.py](./scripts/export_m12_label_review.py), [scripts/export_m12_review_workbook.py](./scripts/export_m12_review_workbook.py), [scripts/create_m12_review_csv.py](./scripts/create_m12_review_csv.py) | Retrieval benchmarking and human relevance-review exports. |
| [scripts/run_m13_offline_integration.py](./scripts/run_m13_offline_integration.py), [scripts/run_m14_citation_audit.py](./scripts/run_m14_citation_audit.py) | M13 integration and M14 citation audit scripts. |
| [scripts/build_narrative_nlp.py](./scripts/build_narrative_nlp.py#L1) | Pinned Parquet sampling, matching, training, evaluation and isolated output creation; refuses to overwrite existing outputs. |
| [scripts/apply_m13_m14_capture_patch.py](./scripts/apply_m13_m14_capture_patch.py), [scripts/apply_m13_m14_evidence_patch.py](./scripts/apply_m13_m14_evidence_patch.py), [scripts/check_openai_connection.py](./scripts/check_openai_connection.py) | One-off M13/M14 patch and provider diagnostic utilities. Review their contents and side effects before use. |
| [tests/test_api.py](./tests/test_api.py), [tests/test_authentication.py](./tests/test_authentication.py), [tests/test_ml_baseline.py](./tests/test_ml_baseline.py), [tests/test_m5_inference.py](./tests/test_m5_inference.py), [tests/test_m17_predictions.py](./tests/test_m17_predictions.py), [tests/test_m15_m16_backend.py](./tests/test_m15_m16_backend.py), [tests/test_narrative_intelligence.py](./tests/test_narrative_intelligence.py), [tests/test_regulatory_chunker.py](./tests/test_regulatory_chunker.py), [tests/test_m13_regulatory_analysis.py](./tests/test_m13_regulatory_analysis.py), [tests/test_m14_citation_validation.py](./tests/test_m14_citation_validation.py), [tests/test_bm25_retrieval.py](./tests/test_bm25_retrieval.py), [tests/test_dense_retrieval.py](./tests/test_dense_retrieval.py), [tests/test_hybrid_retrieval.py](./tests/test_hybrid_retrieval.py), [tests/test_triage_workflow.py](./tests/test_triage_workflow.py) | 14 focused Python test modules covering API/auth, M5/SHAP, narrative, M13/M14, integrated triage and persistence, BM25/FAISS/hybrid retrieval, and regulatory chunking. |

**Script inventory note:** ETL, model training, migration, corpus chunking, and index-building scripts may overwrite, append, import, or otherwise mutate data/artifacts. Read each script and confirm its target paths/database before execution. The API uses previously built artifacts and does not need those build commands for ordinary operation.

### Front end and project configuration

| File | Responsibility |
|---|---|
| [frontend/src/main.tsx](./frontend/src/main.tsx) | React root mount. |
| [frontend/src/App.tsx](./frontend/src/App.tsx#L1) | API types/helper, state, actions, six screen renderers, selected-complaint unified workflow, job polling, and prediction/evidence result panels. |
| [frontend/src/components/AppNavigation.tsx](./frontend/src/components/AppNavigation.tsx) | Six-screen navigation, sign-in state, responsive drawer and top bar. |
| [frontend/src/components/DesignSystem.tsx](./frontend/src/components/DesignSystem.tsx) | SVG icons, metric cards, pills, empty states and distribution bars. |
| [frontend/src/App.css](./frontend/src/App.css), [frontend/src/DesignSystem.css](./frontend/src/DesignSystem.css), [frontend/src/components/PublicAuthPage.css](./frontend/src/components/PublicAuthPage.css) and [frontend/src/index.css](./frontend/src/index.css) | App layout, shared design tokens, public authentication screens, responsive styles and global resets. |
| [frontend/e2e/support.ts](./frontend/e2e/support.ts) | Reviewer sign-in/decision helpers and marker-tagged audit seed/cleanup in the configured database. |
| [frontend/e2e/seed_audit.py](./frontend/e2e/seed_audit.py) | E2E fixture seeding and marker-guarded cleanup; uses `SessionLocal` from the host Python environment. |
| [frontend/e2e/auth_flow.spec.ts](./frontend/e2e/auth_flow.spec.ts), [frontend/e2e/public_auth_layout.spec.ts](./frontend/e2e/public_auth_layout.spec.ts), [frontend/e2e/dashboard.spec.ts](./frontend/e2e/dashboard.spec.ts), [frontend/e2e/narrative_intelligence.spec.ts](./frontend/e2e/narrative_intelligence.spec.ts), [frontend/e2e/reports.spec.ts](./frontend/e2e/reports.spec.ts), [frontend/e2e/review_queue.spec.ts](./frontend/e2e/review_queue.spec.ts), [frontend/e2e/triage_workflow.spec.ts](./frontend/e2e/triage_workflow.spec.ts), [frontend/e2e/ui_screenshots.spec.ts](./frontend/e2e/ui_screenshots.spec.ts) | Eight Playwright tests cover signup, actual live intake/analysis, public responsive layout, dashboard/M5, narrative, exports, reviewer access/persistence, triage, and authenticated responsive screens. |
| [frontend/playwright.config.ts](./frontend/playwright.config.ts) | E2E base URL, worker count, timeouts and trace-on-failure settings. |
| [frontend/vite.config.ts](./frontend/vite.config.ts) | Vite server and `/api` development proxy. |
| [frontend/package.json](./frontend/package.json), [frontend/package-lock.json](./frontend/package-lock.json) | Build, lint, E2E scripts, direct dependencies and locked npm dependency graph. |
| [frontend/Dockerfile](./frontend/Dockerfile), [frontend/nginx.conf](./frontend/nginx.conf) | Production front-end image, CSP/security headers, API proxy and request limit. |
| [frontend/index.html](./frontend/index.html), [frontend/tsconfig.json](./frontend/tsconfig.json), [frontend/tsconfig.app.json](./frontend/tsconfig.app.json), [frontend/tsconfig.node.json](./frontend/tsconfig.node.json), [frontend/.oxlintrc.json](./frontend/.oxlintrc.json) | SPA document entry, TypeScript build configuration and Oxlint rules. |
| [backend/Dockerfile](./backend/Dockerfile) | Python API image and artifact/data copy boundaries. |
| [docker-compose.yml](./docker-compose.yml) | Local PostgreSQL/API/frontend services, health checks and named volume. |
| [alembic.ini](./alembic.ini), [pytest.ini](./pytest.ini), [requirements.txt](./requirements.txt), [backend/requirements-docker.txt](./backend/requirements-docker.txt) | Migration, test discovery and Python dependency configuration. |
| [README.md](./README.md), [frontend/README.md](./frontend/README.md), [.github/copilot-instructions.md](./.github/copilot-instructions.md) | Setup, application guidance and project-specific assistant instructions. |

### Documentation and generated reports

- Project/source overview: [docs/project_overview.md](./docs/project_overview.md), [docs/architecture.md](./docs/architecture.md), [docs/data_source_report.md](./docs/data_source_report.md), [docs/data_dictionary.md](./docs/data_dictionary.md), [docs/cfpb_full_data_profile.md](./docs/cfpb_full_data_profile.md), [docs/eda/eda_report.md](./docs/eda/eda_report.md).
- Data/EDA machine-readable outputs: [docs/eda/](./docs/eda) contains schema, cardinality, missingness, target, company/product/issue and yearly/monthly distribution reports. Root `docs/` also holds CFPB profiles, target/outcome reports and CSV summaries.
- ML docs: [docs/ml/m4_baseline_report.md](./docs/ml/m4_baseline_report.md), [docs/ml/m5_model_card.md](./docs/ml/m5_model_card.md), [docs/ml/m5_model_card_v2.md](./docs/ml/m5_model_card_v2.md), [docs/ml/m5_calibration_threshold_study.md](./docs/ml/m5_calibration_threshold_study.md), [docs/ml/m6_shap_explainability.md](./docs/ml/m6_shap_explainability.md), and [docs/ml/2026_holdout_evaluation.md](./docs/ml/2026_holdout_evaluation.md).
- Regulatory docs: [docs/regulatory/m7_ecfr_source_verification.md](./docs/regulatory/m7_ecfr_source_verification.md), [docs/regulatory/m8_regulatory_chunking_report.md](./docs/regulatory/m8_regulatory_chunking_report.md), [docs/regulatory/m13_offline_integration_report.md](./docs/regulatory/m13_offline_integration_report.md), [docs/regulatory/m14_citation_verification_report.md](./docs/regulatory/m14_citation_verification_report.md).
- Retrieval docs: [docs/retrieval/](./docs/retrieval) contains M12 benchmark results, provisional/assistant evaluations, relevance/section label review reports, and the dated pilot baseline. Their assessment labels should be read alongside the report caveats.
- Generated assets: [artifacts/ml/](./artifacts/ml), [artifacts/models/](./artifacts/models), [artifacts/regulatory/](./artifacts/regulatory), [artifacts/retrieval/](./artifacts/retrieval), and [artifacts/narrative_nlp/](./artifacts/narrative_nlp) hold result JSON, model metadata, corpus manifests, retrieval indexes and narrative models. Binary/model/index payloads were not inspected as text.
- Preservation/archive folders: [artifacts/backups/](./artifacts/backups) and [frontend/screenshots/](./frontend/screenshots) remain project assets. The knowledge-base task did not delete or rewrite backups/screenshots.

### Inspection caveat and known source defect

The one-off [scripts/apply_m13_m14_evidence_patch.py](./scripts/apply_m13_m14_evidence_patch.py#L174) fails Python AST parsing at line 174 (`unexpected character after line continuation character`). A targeted search found no references to that script from current scripts, tests, or docs. It is a maintenance patch script, not imported by the running API; it was not edited as part of this documentation task. Run/repair it only as a separate, explicitly scoped maintenance task.

## 11. Learning path and glossary

A beginner learning sequence and glossary are included so readers can learn the project from data and HTTP basics through the implemented ML, retrieval, auditing, and deployment flow.

### Suggested learning sequence

1. Learn what an HTTP request is, how a browser calls an API, what JSON is, and why authentication is checked on protected routes.
2. Read the actual root README, the frontend entry point, the backend application entry point, and the Compose file. Identify which process owns each port and how the frontend's API base/proxy is configured.
3. Learn the difference between public source data, an application database, a model artifact, a regulatory corpus, and an isolated test database. Trace complaint IDs and source metadata before interpreting any data.
4. Read the SQLAlchemy entities and Alembic migrations. Identify primary keys, foreign keys, indexes, transaction boundaries, and which records are persisted after analysis or review.
5. Understand the M5 V2 prediction contract: target label, prediction-time features, preprocessing, model artifact, response fields, and the limits of historical administrative labels.
6. Study the narrative module independently: source/sample limits, verified ID matching, text cleanup, TF-IDF vocabulary, Logistic Regression classes, metrics, and the difference between model predictions and source labels.
7. Learn RAG step by step: official eCFR text, metadata-preserving chunks, embeddings, FAISS similarity, BM25 lexical ranking, RRF fusion, and source-grounded result objects.
8. Trace a regulatory analysis through prompt construction, local provider selection, structured output validation, citation checks, abstention/error paths, persistence, and human review.
9. Follow the frontend from navigation/state to its API helper, typed request/response data, loading/error states, and persisted outputs.
10. Run tests only in the documented test environment. Learn how backend tests, Playwright flows, build/lint, and Docker health checks each prove different things.

### Glossary

| Term | Meaning in this project |
|---|---|
| **API** | A defined interface through which the frontend or another client sends a request to the FastAPI backend and receives a response. |
| **Alembic** | The migration tool used to version database schema changes. |
| **Audit run** | A persisted record of a regulatory-analysis attempt, its status, provider, and structured report. |
| **BM25** | A lexical search ranking method that scores documents based on query-term matches. |
| **BGE-small-en-v1.5** | The compact text-embedding model used by the dense regulatory retrieval path, where configured and available. |
| **CFPB** | Consumer Financial Protection Bureau, the U.S. agency that publishes the complaint dataset used by this project. |
| **Citation validation** | Checks that an analysis citation refers to retrieved/stored evidence and that its section, URL, and quoted text agree with source metadata. |
| **Chunk** | A bounded piece of a regulation document with identifiers and source metadata retained for retrieval and citation. |
| **Docker Compose** | A local orchestration configuration that starts related application services together. |
| **DuckDB** | An embedded analytical database useful for querying local CSV and Parquet data. |
| **eCFR** | Electronic Code of Federal Regulations, the official online codification used as the regulatory text source. |
| **ETL** | Extract, transform, load: a pipeline that obtains source data, validates/normalizes it, then stores it for use. |
| **FAISS** | A library for efficient nearest-neighbor search over vectors. |
| **Feature** | A model input derived from information available at the defined prediction time. |
| **Human review** | A reviewer’s persisted decision/notes on AI-generated analysis; it is required to maintain a human decision boundary. |
| **Inference** | Applying an already-trained model to input data to produce a prediction. |
| **JWT** | JSON Web Token; a signed token format used for authenticated sessions/API requests when configured. |
| **Leakage** | Use of data that would not be available at prediction time or directly reveals the target, making evaluation misleading. |
| **LightGBM** | Gradient-boosted decision-tree library used by the M5 V2 complaint outcome model. |
| **Macro-F1** | F1 score computed per class and averaged equally, so rare classes contribute as much as common classes to the aggregate. |
| **NLI** | Natural Language Inference, a model task that estimates entailment/contradiction/neutrality; this is a consistency heuristic, not legal proof. |
| **ORM** | Object-relational mapper; SQLAlchemy maps Python classes/objects to relational database tables/rows. |
| **Parquet** | A compressed, column-oriented file format suited to analytical data processing. |
| **PostgreSQL** | The relational database used for persistent application records in the deployment described by the project. |
| **RAG** | Retrieval-Augmented Generation: retrieve relevant source passages, then provide those passages as context to a language model. |
| **RRF** | Reciprocal Rank Fusion, a rank-based method that combines results from different retrieval systems without assuming their raw scores are comparable. |
| **SHAP** | A method for attributing model output to input features; it describes model associations, not causation. |
| **TF-IDF** | Term Frequency–Inverse Document Frequency, a sparse text representation that emphasizes terms important to a document relative to a corpus. |
| **Timely response target** | The historical CFPB administrative label predicted by M5 V2; `No` is the positive/untimely class in this project. It is not a legal-violation label. |

## 12. Live / Historical Separation and Authentication Update

This section records the production-architecture work completed after the
earlier M17 workflow notes. Where older sections describe shared-token
authentication, an operational complaint list backed by the historical
`complaints` table, or the old unscoped triage/regulatory-analysis APIs, this
section is the current design.

### Data and persistence boundaries

- The existing CFPB rows remain in the historical `complaints` table. Live
  submissions use the separate `live_complaints` table and retain their owner,
  optional organization, narrative, product, issue, company/state metadata,
  and submission timestamps.
- The additive Alembic migration
  [d12f8a6c4b90_add_live_complaint_accounts_and_workflow.py](./backend/migrations/versions/d12f8a6c4b90_add_live_complaint_accounts_and_workflow.py)
  follows `c8d4e1f2a301`. It adds credentials, revocable sessions,
  organizations/memberships, live complaints/assignments, analyses, evidence,
  and review-decision tables; it does not rewrite CFPB complaint rows.
- `live_analyses` stores workflow status, model/version, prediction label,
  risk score, threshold, and the consolidated report. `live_evidence` stores
  the retrieved citation/source/quote and validation status.
  `live_reviews` persists reviewer decisions/comments, while
  `live_complaint_assignments` records reviewer access.
- Operational dashboards, complaint search, and review queues use live
  records only. Historical access is separate and explicitly labeled as
  reference data. Historical counts must not be interpreted as signed-in user
  submissions or operational activity.
- Organization membership is checked when a complaint is submitted to an
  organization. Record access remains role-scoped: analysts see their own
  records, reviewers see assigned records, and administrators can access all
  live records.

### Authentication and authorization

- Public signup always creates an analyst. Password hashes are persisted in
  `user_credentials`; raw passwords are not stored.
- Login issues a JWT in the HttpOnly, SameSite=Lax `lexaudit_session` cookie,
  scoped to `/api`. The database-backed `auth_sessions` record allows
  expiry/revocation checks; logout revokes the session and clears the cookie.
- Backend dependencies enforce analyst, reviewer, and administrator
  capabilities. Complaint detail, analysis, evidence, and review operations
  check the authenticated identity against the authorized live complaint;
  frontend-only navigation is not the security boundary.
- Only administrators can change analyst/reviewer roles, add organizations
  and memberships, and assign/unassign reviewers. The role-update schema
  cannot grant the admin role. Bootstrap an administrator using the controlled
  `python -m app.cli provision-admin <email>` command; it prompts for the
  password. Never use public signup to provision privileged accounts.
- Configure a random `AUTH_JWT_SECRET` of at least 32 characters in
  production. Local development may persist a signing key in the Compose
  `auth_state` volume. The browser does not receive a privileged credential or
  store a bearer token in local storage.

### API and workflow boundaries

- Live complaint intake, list/search/statistics, detail, and analysis-history
  APIs are implemented in
  [live_complaints.py](./backend/app/api/routes/live_complaints.py) and use
  the shared scoping helper in
  [live_access.py](./backend/app/services/live_access.py).
- The complaint analysis workflow reuses the existing M5 V2 inference and
  SHAP pipeline, narrative NLP, regulatory retrieval, and citation validation.
  It records available partial results and explicit module limitations
  instead of fabricating outputs. Predictions concern response timeliness and
  are decision-support signals, not proof of fraud, misconduct, or legal
  violations.
- Reviewer decision endpoints are protected by reviewer/admin authorization
  and require access to the relevant assigned/authorized live complaint.
- `/api/regulatory/search` remains retrieval-only. The old unscoped
  `/api/regulatory/analyze` and job routes and historical triage router are not
  mounted. When a complaint ID is supplied to predictions, it must resolve to
  an authorized live complaint; historical IDs cannot be used to attach
  operational predictions.
- `/api/historical` exposes separately labeled historical reference
  analytics/search/audit access; it does not feed live metrics, user complaint
  lists, or pending-review queues.

### UI and current verification state

The React application has public landing, sign-in/sign-up, authenticated
workspace, live complaint intake/explorer, separate historical analytics,
role-aware navigation, saved-analysis history, and administrator controls.
Empty/error/loading/partial-result states are part of the application flow.
See the current [README.md](./README.md) for Docker, local development,
administrator provisioning, and test commands; preserve `.env` and the
`postgres_data` volume and never use `docker compose down -v` on data that
must remain.

After applying migration `d12f8a6c4b90`, the running PostgreSQL database was
queried through the API container and returned **19,495,305** rows in the
historical `complaints` table. The original PostgreSQL volume remained
`project_postgres_data`, and the `.env` SHA-256 matched the pre-migration
baseline. Final verification found zero live complaints and zero test-marker
accounts/complaints remaining after cleanup. The API and PostgreSQL report
healthy, and the frontend responds with HTTP 200. The full backend suite
passed (**106 passed**, five non-failing SHAP/deprecation warnings); frontend
TypeScript/production build and lint passed; and all **8 Playwright tests
passed**, including the browser-cookie logout check and an actual UI signup,
live complaint submission, analysis, and saved-history journey.

An additional real Docker API demonstration created a temporary analyst
account and synthetic live complaint, then exercised sign-in, submission,
asynchronous analysis, and saved-analysis retrieval against the deployed
services. The actual configured M5 V2 model and local narrative service ran;
the regulatory module completed and citation validation returned `validated`.
The persisted result retained the human-review requirement. The exact
synthetic complaint, analysis, evidence, session, credential, and account were
removed afterward. The final CFPB count remained **19,495,305**, migration
revision was `d12f8a6c4b90`, and the original PostgreSQL volume and `.env`
fingerprint were unchanged.

## 13. Frontend Design-System Repair

The public landing, sign-in, and sign-up screens had component class names but
no stylesheet defining their page layouts or form sizing. The shared UI also
had duplicate global resets in `index.css`, `App.css`, and `DesignSystem.css`;
the generic `.hero-kicker` selector unintentionally applied the authenticated
dashboard's low-contrast treatment to the public landing page.

The repair adds a responsive `PublicAuthPage.css` for the public shell, hero,
workflow card, authentication card, labels, inputs, buttons, and footer. It
removes duplicate global resets from the legacy app stylesheet, scopes the
dashboard hero selectors to `.hero-copy`, and adds Playwright assertions for
desktop/mobile layouts, visible form dimensions, and landing-page text contrast.
The existing design tokens and shared button styles remain the single visual
language across public and authenticated role-based pages.

Docker now keeps the existing API host mapping and additionally binds
`127.0.0.1:8081` to the FastAPI container port, so Swagger is available at
`http://127.0.0.1:8081/docs` without changing the frontend proxy or PostgreSQL
service/volume.

### Files and verification for this UI update

- Added [PublicAuthPage.css](./frontend/src/components/PublicAuthPage.css) and
  imported it from [PublicAuthPage.tsx](./frontend/src/components/PublicAuthPage.tsx).
- Removed duplicated global theme/reset declarations from
  [index.css](./frontend/src/index.css) and [App.css](./frontend/src/App.css);
  scoped the dashboard-only hero selectors in
  [DesignSystem.css](./frontend/src/DesignSystem.css).
- Added [public_auth_layout.spec.ts](./frontend/e2e/public_auth_layout.spec.ts)
  to verify landing/auth layout, field dimensions, contrast, and mobile overflow.
  Compose retains the API's existing host port and adds the requested
  `127.0.0.1:8081` mapping in [docker-compose.yml](./docker-compose.yml).

Final UI verification passed: frontend build, lint, and all **8 Playwright
tests**. The app returned HTTP 200 at `http://127.0.0.1:8080`, Swagger returned
HTTP 200 at both `http://127.0.0.1:8081/docs` and the existing
`http://127.0.0.1:8000/docs`, and the API/database health checks were healthy.
The CFPB `complaints` count remained **19,495,305**; the named PostgreSQL
volume and `.env` fingerprint were unchanged. Playwright's temporary live
records and accounts were cleaned up.

