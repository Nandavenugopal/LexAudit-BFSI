# LexAudit-BFSI Final Release Readiness Audit

**Audit date:** 2026-12-02  
**Mode:** Final isolated Playwright regression; no project application or test source was changed. Browser writes were directed to a temporary SQLite database in the session workspace.

## Verdict

**A. Complete for academic demonstration.**

The corrected isolated run passed all six Playwright journeys, including M5 V2, both narrative states, persisted review decisions, JSON/CSV exports, and desktop/mobile screenshots. The original shared sign-in failure was caused by a misspelled base-URL environment variable in the earlier invocation, not by the assertion or application authentication.

**B. Requires fixes before academic demonstration:** not selected based on the verified academic-demo scope.  
**C. Production-ready:** not selected; see model-quality, privacy, operational, and deployment limitations below.

## Current audit results

| Requirement | Status | Evidence |
|---|---|---|
| 1. PostgreSQL complaint count | **PASS** | Read-only `COUNT(*)`: **19,495,305** |
| 2. Narrative source metadata | **PASS** | **17,021,062** rows and **3,835,352** non-empty narratives in metadata and source Parquet |
| 3. Sample size and matching | **PASS** | **20,000** sample rows; all **20,000** source IDs matched |
| 4. Narrative/complaint association | **PASS** | Read-only batched comparison of the sample's internal complaint ID and CFPB external ID matched **20,000/20,000** |
| 5. Narrative model load/inference | **PASS** | Actual local inference returned product and issue predictions; no narrative text was printed |
| 6. Documented model metrics | **PASS, low quality** | `evaluation.json` reports product macro-F1 **0.2994** and issue macro-F1 **0.1708**, matching the documented rounded values |
| 7. Narrative API authorization | **PASS with prior live evidence** | Current backend tests pass; the immediately preceding release check exercised authenticated **200** and unauthenticated **401** against the rebuilt API |
| 8. Missing narratives | **PASS in backend tests** | Tests distinguish confirmed unavailable, out-of-sample, and unverified/out-of-snapshot records |
| 9. M5 V2 behavior and target | **PASS** | Full suite passes; M5 tests assert `M5_V2`. Metadata and `ml/features.py` retain `timely_response = No` as positive class and the existing nine feature inputs |
| 10. BM25, FAISS, hybrid retrieval | **PASS** | Read-only local test returned 3 BM25 and 3 hybrid results; native FAISS loaded 457 vectors, dimension 384; hybrid URLs passed official eCFR validation |
| 11. Local Qwen analysis | **PASS, with latency limitation** | `qwen2.5:3b` was available; a real `/api/regulatory/analyze` request generated and persisted a completed `ollama:qwen2.5:3b` analysis, with one validated official eCFR citation. The initial HTTP client timed out before receiving the response; authenticated API read-back succeeded |
| 12. Persisted human-review decisions | **PASS** | Browser journey recorded an approved decision and verified it after reload; review suite also exercised rejection of unauthorized access |
| 13. JSON/CSV exports | **PASS** | Browser reports journey generated and downloaded JSON and CSV exports |
| 14. All six frontend screens | **PASS** | Responsive browser test captured all six screens at desktop and mobile sizes: 12 screenshots total |
| 15. Frontend production build/lint | **PASS** | `npm run build` and `npm run lint` both exited 0 |
| 16. Complete backend suite | **PASS** | **97 passed**, exit code 0; five existing SHAP warnings |
| 17. Complete Playwright suite | **PASS** | **6 passed, 0 failed, 0 skipped**, exit code **0**, against an isolated SQLite database; all six journeys completed |
| 18. Docker/runtime health | **PASS** | Compose API and PostgreSQL healthy; API `/health` returned healthy; frontend returned HTTP 200 |
| 19. Existing asset integrity | **PASS for assets inspected** | Live complaint count remained **19,495,305** after the browser run; original screenshot directory remained at **12 PNGs**. Browser writes and new screenshots were confined to the isolated test database/workspace |

## Commands and evidence

Commands were run from the project root unless noted.

### Backend

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m pytest -q --ignore=artifacts\backups
```

**Result:** 97 passed, exit code 0, in 160.55 seconds. Five warnings came from existing SHAP deprecation/behavior notices; no test failed.

### Frontend

```powershell
Set-Location frontend
npm run build
npm run lint
```

**Result:** TypeScript/Vite production build passed; Oxlint passed. The build regenerated ignored `frontend/dist` files as part of the requested check.

### Narrative dataset, association, and inference

Read-only Python verification compared the source metadata, SQLite sample, PostgreSQL complaint count, and source/internal IDs. Actual local inference returned:

- Availability: `available`
- Published labels: `Money transfers` / `Other transaction issues`
- Predictions: `Money transfers` / `Other transaction problem`
- Model version: `narrative-tfidf-logistic-v1`
- Inference time for this fresh process: **37.17 seconds**

Counts: 20,000 sampled rows, 20,000 non-empty screened store rows, 20,000 ID associations, and 19,495,305 complaints. The audit did not print consumer narrative text.

| Test target | Scored/test rows | Macro precision | Macro recall | Macro-F1 | Weighted-F1 | Accuracy |
|---|---:|---:|---:|---:|---:|---:|
| Product (19 classes) | 2,509 / 2,509 | 0.3533 | 0.2968 | **0.2994** | 0.7452 | 0.7083 |
| Issue (90 classes) | 2,496 / 2,509 | 0.2037 | 0.1899 | **0.1708** | 0.3587 | 0.3470 |

Full confusion matrices are in `artifacts/narrative_nlp/evaluation.json`. These are sample-only metrics; issue classification is particularly weak and must not be used without human review.

### Regulatory retrieval

The read-only local check ran with Hugging Face/Transformers offline mode enabled. It loaded the cached BGE model, returned 3 BM25 results and 3 hybrid results, and verified the hybrid results had official eCFR URLs. FAISS contained 457 vectors and 457 mapping rows at dimension 384. No regulatory corpus or index was modified.

### Docker and service state

```powershell
docker info
docker compose ps
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-WebRequest http://127.0.0.1:8080
```

**Result:** Docker daemon available; API and PostgreSQL healthy; API health returned `healthy`; frontend returned HTTP 200. Current Compose ports are API `127.0.0.1:8000`, frontend `127.0.0.1:8080`, and PostgreSQL `127.0.0.1:5433`.

## Final requested verification

### Playwright regression

The complete suite was rerun from an isolated frontend/backend copy. The Vite proxy sent complaint reads to the existing API (read-only) for the real dashboard count and complaint explorer; authentication, predictions, audit/review operations, regulatory routes, and exports targeted an isolated API using `e2e-test.sqlite3` in the session workspace. No `.env` file or production credential was copied, and no project source/test files were changed.

Command:

```powershell
Set-Location "C:\Users\vasil\.copilot\session-state\c75dd912-de41-481e-a478-c7fbdd29ad48\release-audit-rerun-2026-12-02\frontend"
$env:LEXAUDIT_E2E_BASE_URL = 'http://127.0.0.1:5174'
$env:LEXAUDIT_E2E_CREDENTIAL = '<isolated reviewer credential>'
$env:LEXAUDIT_E2E_PYTHON = 'C:\Users\vasil\OneDrive\Documents\project\.venv\Scripts\python.exe'
$env:DATABASE_URL = 'sqlite:///C:/Users/vasil/.copilot/session-state/c75dd912-de41-481e-a478-c7fbdd29ad48/release-audit-rerun-2026-12-02/e2e-test.sqlite3'
npm.cmd run test:e2e
```

The run was executed by the standalone runtime validator; the eval plan also ran `npm.cmd run build` and `npm.cmd run lint`. Test environment used the isolated frontend at `http://127.0.0.1:5174`, isolated API at `http://127.0.0.1:8002`, and isolated SQLite database. Test-only credentials and the Python executable were supplied through environment variables.

**Result:** **6 passed, 0 failed, 0 skipped**, exit code **0**. Playwright's `.last-run.json` reports `status: passed` and an empty failure list. The runtime validator also reports successful build, lint, and E2E assertions.

| Test | Result | Last reached step |
|---|---|---|
| `dashboard.spec.ts` | PASS | Real complaint count/search, unauthorized prediction rejection, reviewer sign-in, M5 V2 result, and approved review persistence after reload |
| `narrative_intelligence.spec.ts` — matched narrative | PASS | Matched narrative and classification rendered |
| `narrative_intelligence.spec.ts` — unavailable narrative | PASS | Exact public-unavailability message rendered |
| `reports.spec.ts` | PASS | Persisted audit/review data exported as JSON and CSV |
| `review_queue.spec.ts` | PASS | Unauthorized access rejected; reviewer decision persisted across reload and sign-out |
| `ui_screenshots.spec.ts` | PASS | All six screens rendered at desktop/mobile sizes with horizontal overflow checks |

Screenshots produced in the isolated copy (all 12 files):

- Desktop: `desktop-overview.png`, `desktop-complaints.png`, `desktop-outcome-estimate.png`, `desktop-regulatory-analysis.png`, `desktop-review-queue.png`, `desktop-reports.png`
- Mobile: `mobile-overview.png`, `mobile-complaints.png`, `mobile-outcome-estimate.png`, `mobile-regulatory-analysis.png`, `mobile-review-queue.png`, `mobile-reports.png`
- Directory: `C:\Users\vasil\.copilot\session-state\c75dd912-de41-481e-a478-c7fbdd29ad48\release-audit-rerun-2026-12-02\frontend\screenshots\ui-redesign`

The original `frontend/screenshots/ui-redesign/` directory still contains 12 PNGs; the rerun wrote only to the isolated workspace.

#### Root cause and rerun notes

- The old shared assertion was correct: `support.ts` expects `SIGNED IN · REVIEWER`. `playwright.config.ts` reads `LEXAUDIT_E2E_BASE_URL`; an earlier invocation misspelled it as `LEAUDIT_E2E_BASE_URL`, so the test browser used its default `http://127.0.0.1:8080` instead of isolated Vite at port 5174. With the correctly spelled variable, reviewer sign-in and the assertion passed. No authentication or test-helper code was changed.
- The first corrected isolated run exposed an empty SQLite test database (`audit_runs` table missing). The schema was initialized only in that isolated file using existing SQLAlchemy model metadata; no production database or project migration was touched.
- One intermediate run stopped waiting for the browser's M5 result; its trace showed the request was still pending when the default 10-second locator wait ended. A direct authenticated request to the isolated API returned `model_version=M5_V2`, target `Historical CFPB complaint response timeliness (No = untimely)`, and a prediction in **0.38 seconds**. The subsequent complete browser rerun passed the M5 assertion without changing source or weakening authentication.

### Ollama / Qwen

- Ollama `/api/tags` reported `qwen2.5:3b` available. `/api/ps` confirmed the model loaded locally (reported size 2,168,371,280 bytes).
- Isolated API provider status: `provider=ollama`, `model=qwen2.5:3b`, `status=available`.
- `OPENAI_API_KEY` was unset/empty in the isolated API process; `REGULATORY_LLM_PROVIDER=local`. No paid API was selected or called.
- A real synthetic-context `POST /api/regulatory/analyze` reached the local Ollama OpenAI-compatible endpoint, which logged HTTP 200. The API persisted `AuditRun #4` with provider `ollama:qwen2.5:3b`, status `completed`, one `AuditEvidence` row, and one audit log row in the isolated PostgreSQL database.
- Authenticated `GET /api/reviews/audits` read the persisted analysis back. It returned one citation, **12 CFR 1026.13**, with official source URL `https://www.ecfr.gov/on/2026-11-24/title-12/section-1026.13`.
- The evidence row had `validation_status=validated`. An independent re-run of the application's citation validator against the retrieved eCFR chunk passed, including chunk-ID, section, official URL, and quoted-text matching.
- The initial synchronous PowerShell client timed out before receiving the response. The local model call nevertheless completed and the API persisted the completed report; subsequent authenticated API read-back succeeded. This latency/client-timeout behavior remains a usability limitation.

Commands exercised against the isolated API:

```powershell
GET  http://127.0.0.1:8002/api/regulatory/provider-status
POST http://127.0.0.1:8002/api/regulatory/analyze
GET  http://127.0.0.1:8002/api/reviews/audits?skip=0&limit=5
```

The analysis request used only a synthetic billing-error scenario and test complaint ID `987654321`; no consumer narrative or production complaint record was submitted.

The synthetic request and all audit/review database writes were confined to the temporary database. The production complaint-count endpoint still returned **19,495,305** after the browser tests.

## Model, data, and privacy limitations

- The narrative issue model's **0.1708 macro-F1** is not suitable for unsupervised decisions. The product score is also sample-only and reflects historical/source label limitations.
- The CFPB narrative snapshot is dated 2026-08-11. Records outside that snapshot are not confirmed unavailable.
- Common direct identifiers are masked before sample storage/API display, but automated screening can miss personal information.
- A fresh narrative inference took 37.17 seconds in this environment; first-load latency may be noticeable.
- The verified local Qwen analysis completed and persisted, but the synchronous request client timed out before receiving its response; investigate caller latency and timeouts before relying on this flow in a live demonstration.
- The selected `.env` text in the conversation appears credential-like. It is not reproduced here; rotate the corresponding credential if it is active.
- The older narrative implementation report has a wording inconsistency: it describes the SQLite sample as containing original text in one bullet and screened text later. This audit verified the current sample rows are screened; the previous report was left unchanged under the read-only instruction.

## Remaining limitations

1. The narrative issue model's sample-only macro-F1 remains low (0.1708), so predictions require human review.
2. The synchronous local-Qwen request client timed out on an earlier run even though inference and persistence completed; the local-model flow is verified, but caller latency remains a usability limitation.
3. This verification supports academic demonstration, not production readiness. Privacy controls, model quality, operational monitoring, and deployment hardening still require further work before real-world use.

**Overall:** The corrected isolated browser regression passed all six flows, local Qwen evidence and citation validation were verified, and the original complaint count remained unchanged. Classification: **A. Complete for academic demonstration**; **C. Not production-ready**.
