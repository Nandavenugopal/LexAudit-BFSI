# GitHub Copilot Instructions — LexAudit-BFSI

## Project Identity
Build LexAudit-BFSI: Financial Complaint Risk Intelligence & Regulation-Grounded Evidence Engine.

Follow the architecture and requirements in Project Evaluation Feedback.pdf.

## Core Architecture
1. Data sources: CFPB complaint data and official eCFR regulations.
2. Data engineering: Python ETL, schema validation, preprocessing.
3. Storage: PostgreSQL and DuckDB.
4. Machine learning: baseline models, followed by LightGBM/XGBoost.
5. Regulatory RAG: official eCFR XML, document parsing, chunking, embeddings, and retrieval.
6. Retrieval: BGE-small-en-v1.5 embeddings, FAISS, BM25, and Reciprocal Rank Fusion.
7. Evidence verification: NLI-based verification and source-grounded evidence.
8. Backend: FastAPI, Pydantic, SQLAlchemy, and Alembic.
9. Frontend: React, TypeScript, Vite, Tailwind CSS, and Recharts.
10. Deployment: Docker Compose.

## Development Rules
- Implement one milestone at a time.
- Do not skip milestone verification.
- Do not generate the entire project in one step.
- Inspect existing files before modifying them.
- Prefer modular, readable, maintainable code.
- Use type hints and clear error handling.
- Write tests for important functionality.
- Never fabricate datasets, model metrics, regulatory provisions, or evidence.
- Use official data sources and preserve source URLs.
- Keep secrets in environment variables; never hardcode credentials.

## Data Rules
- Verify the current CFPB API and dataset schema before implementing ETL.
- Do not assume complaint narratives are available.
- Begin with verified structured metadata if narratives are unavailable.
- Validate fields, missing values, duplicates, and data types.
- Make ingestion repeatable and idempotent.
- Preserve raw source snapshots and document transformations.
- Avoid target leakage.
- Use chronological train, validation, and test splits where appropriate.

## Machine Learning Rules
- Establish a baseline before advanced models.
- Evaluate with suitable classification metrics and calibration.
- Use only features available at prediction time.
- Document limitations and class imbalance.
- Use SHAP for model explainability where appropriate.
- Never report fabricated evaluation results.

## Regulatory RAG Rules
- Ingest official eCFR XML sources.
- Preserve title, chapter, part, section, subsection, effective date, and source URL.
- Use BGE-small-en-v1.5 embeddings.
- Implement dense and BM25 retrieval with Reciprocal Rank Fusion.
- Verify generated claims against retrieved regulatory evidence.
- Include citations and uncertainty.
- Do not declare that a legal violation has occurred.
- Allow abstention and human review when evidence is insufficient.

## Backend Rules
- Use FastAPI and Pydantic for API development.
- Use SQLAlchemy and Alembic for database operations and migrations.
- Validate inputs and outputs.
- Implement secure authentication and authorization where required.
- Never expose secrets or sensitive complaint information.

## Frontend Rules
- Use React and TypeScript.
- Build clear enterprise dashboard components.
- Do not display fabricated metrics or mock results as real production data.
- Show loading, empty, and error states.
- Include human review workflows.

## Testing and Deployment
- Use Pytest and HTTPX for backend tests.
- Test data pipelines, ML components, retrieval, and API endpoints.
- Use Docker Compose for local services.
- Configure health checks and persistent database storage.
- Document setup and deployment instructions.

## Required Working Style
Before implementing a milestone:
1. Explain its purpose.
2. Inspect relevant files and existing code.
3. Implement only the requested milestone.
4. Run appropriate checks and tests.
5. Report what passed and what remains.
6. Wait before moving to the next milestone.
