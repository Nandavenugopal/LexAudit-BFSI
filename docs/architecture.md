# System Architecture

## Data Sources
- Consumer Financial Protection Bureau (CFPB) complaint data.
- Electronic Code of Federal Regulations (eCFR).

## Data Engineering
Python-based ingestion, schema validation, preprocessing, and exploratory analysis.

## Storage
- PostgreSQL for application and structured data.
- DuckDB for analytical workloads.

## Machine Learning
- Baseline classification model.
- LightGBM/XGBoost advanced models.
- Model evaluation and explainability.

## Regulatory RAG
- Official eCFR XML ingestion.
- Legal document parsing and chunking.
- BGE-small-en-v1.5 embeddings.
- FAISS dense retrieval.
- BM25 keyword retrieval.
- Reciprocal Rank Fusion.
- Evidence verification.

## Backend
FastAPI, Pydantic, SQLAlchemy, and Alembic.

## Frontend
React, TypeScript, Vite, Tailwind CSS, and Recharts.

## Deployment
Docker Compose.

## Architecture Flow
CFPB and eCFR sources -> Python ingestion and validation -> PostgreSQL/DuckDB -> ML and Regulatory RAG -> FastAPI -> React dashboard.
