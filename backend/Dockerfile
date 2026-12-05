FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/backend:/app

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libgomp1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements-docker.txt /app/requirements-docker.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu "torch>=2.2" && \
    pip install --no-cache-dir -r /app/requirements-docker.txt

COPY backend /app/backend
COPY ml /app/ml
COPY retrieval /app/retrieval
COPY compliance /app/compliance
COPY alembic.ini /app/alembic.ini
COPY docs/eda/eda_summary.json /app/docs/eda/eda_summary.json
COPY docs/eda/product_distribution.csv /app/docs/eda/product_distribution.csv
COPY docs/eda/top_issue_distribution.csv /app/docs/eda/top_issue_distribution.csv
COPY docs/eda/yearly_complaint_trends.csv /app/docs/eda/yearly_complaint_trends.csv
COPY data/regulatory/processed /app/data/regulatory/processed
COPY artifacts/retrieval/indexes /app/artifacts/retrieval/indexes
COPY artifacts/models/lexaudit_m5_lightgbm_v2.joblib /app/artifacts/models/lexaudit_m5_lightgbm_v2.joblib
COPY artifacts/narrative_nlp /app/artifacts/narrative_nlp
COPY data/narrative_nlp /app/data/narrative_nlp

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
