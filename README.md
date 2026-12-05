# LexAudit-BFSI

Financial Complaint Risk Intelligence & Regulation-Grounded Evidence Engine.

## Run with Docker Compose

From the project root, copy the example configuration if needed and set a
unique PostgreSQL password in `.env`. Existing deployments should preserve
their current `.env` and named PostgreSQL volume.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up --build -d
docker compose ps
```

The application is at http://127.0.0.1:8080. The API remains available at
http://127.0.0.1:8000, with Swagger documentation also exposed at
http://127.0.0.1:8081/docs. The API container applies the additive Alembic
migrations during startup. Check the database health endpoint before use:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health/database
```

The existing CFPB rows remain in the historical `complaints` table. Live
submissions are stored separately in `live_complaints`; the migrations do not
delete or rewrite historical complaint rows. Do not run `docker compose down
-v` when preserving database data.

## Authentication and roles

The public landing page provides separate sign-in and sign-up flows. Public
registration creates analyst accounts only. Passwords are hashed; successful
login issues a revocable JWT in an HttpOnly, SameSite=Lax cookie scoped to
`/api`. The browser does not store or receive a bearer token.

Provision the first administrator through the controlled CLI; it prompts for
the password without echoing it:

```powershell
docker compose exec api python -m app.cli provision-admin admin@example.com
```

An administrator can assign analyst or reviewer roles, add organization
memberships, and assign reviewers to live complaints. Admin roles cannot be
assigned through public registration or the role-management API. Configure
`AUTH_JWT_SECRET` with at least 32 random characters for production and enable
`AUTH_COOKIE_SECURE` behind HTTPS. In local development, the API creates and
persists a signing key in the Compose `auth_state` volume when no secret is
configured. Keep `.env` credentials and passwords private.

## Live and historical data

- `GET /api/complaints`, `/search`, and `/stats` expose only complaints within
  the authenticated user's scope. Analysts see their own submissions,
  reviewers see assigned complaints, and administrators can access all live
  complaints.
- `POST /api/complaints/` stores the authenticated owner and starts the
  integrated analysis job. A complaint's saved analyses can be retrieved from
  `/api/complaints/{id}/analyses`.
- The existing M5 V2 model, local narrative NLP, and eCFR analysis pipeline
  are reused. The workflow records module availability, model/version and
  SHAP findings, validated evidence, limitations, and human-review guidance.
  Failures produce partial results where possible. Predictions estimate
  response timeliness only; they are not proof of fraud, misconduct, or legal
  violations.
- Review endpoints under `/api/reviews` are reviewer/admin-only and operate
  on live analyses. Reviewers must be assigned to the complaint. Decisions
  are persisted with the analysis.
- CFPB reference data is separately available under `/api/historical`, with
  explicit historical search, analytics, narrative reference lookup, and
  audit archive routes. Historical records are excluded from live dashboards,
  review queues, submissions, and operational complaint counts.
- `/api/predictions/` supports standalone metadata estimates. When a complaint
  ID is supplied, it must resolve to a live complaint authorized for that
  user; historical complaint IDs cannot be used for live analysis.
- `/api/regulatory/search` returns retrieved official passages only. Unified
  analysis is launched from the live complaint workflow; legacy unscoped
  analysis and historical triage routes are not exposed.

The local Ollama provider is the default and paid OpenAI access is optional.
Install Ollama and pull the configured model if local regulatory generation is
desired:

```powershell
ollama pull qwen2.5:3b
```

If Ollama is unavailable, the workflow reports the limitation and source-only
retrieval remains available.

## Development

The API uses the configured `DATABASE_URL`; run PostgreSQL before starting it.
From the project root:

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --app-dir backend --host 127.0.0.1 --port 8000
```

In another terminal:

```powershell
Set-Location frontend
npm run dev
```

Vite serves the frontend at http://localhost:5173 and proxies `/api` requests
to FastAPI on port 8000.

## Tests and checks

Run backend tests, frontend build, and lint from the project root:

```powershell
$env:OPENAI_API_KEY = ""
.\.venv\Scripts\python.exe -m pytest -q
Set-Location frontend
npm run build
npm run lint
```

For browser tests, start the Docker services and install Playwright's browser
once if needed:

```powershell
Set-Location frontend
npx playwright install chromium
npm run test:e2e
```

Playwright creates uniquely marked temporary accounts, live complaints,
analyses, and review decisions in the configured database. Test teardown
deletes only records with the matching test marker.

The narrative NLP sample is a separate local research artifact. To rebuild it
from the pinned source snapshot:

```powershell
Set-Location ..
$env:PYTHONDONTWRITEBYTECODE = "1"
.\.venv\Scripts\python.exe scripts\build_narrative_nlp.py --sample-size 20000
```

Narrative classifications are exploratory labels, not fraud or legal
conclusions. Automated screening may miss personal information; human review
is required.
