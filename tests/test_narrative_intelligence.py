import sys
from pathlib import Path

import joblib
import duckdb
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.api.routes import narrative_intelligence as narrative_route
from app.core.security import get_current_identity, require_reviewer
from app.db.session import get_db
from app.main import app
from app.models.entities import Complaint
from app.services.narrative_intelligence import (
    NO_PUBLIC_NARRATIVE_MESSAGE,
    NarrativeIntelligenceService,
)
from app.services.narrative_preprocessing import clean_narrative, sanitize_narrative
from scripts.build_narrative_nlp import (
    _train_models,
    _unique_training_rows,
    _write_availability_index,
    _write_sample_store,
)


def _write_test_assets(directory: Path) -> NarrativeIntelligenceService:
    store_path = directory / "narratives.sqlite3"
    model_path = directory / "models.joblib"
    index_path = directory / "availability.npz"
    metadata_path = directory / "metadata.json"

    import sqlite3
    with sqlite3.connect(store_path) as connection:
        connection.execute(
            """
            CREATE TABLE narratives (
                complaint_id INTEGER PRIMARY KEY,
                source_complaint_id TEXT NOT NULL UNIQUE,
                product TEXT NOT NULL,
                issue TEXT NOT NULL,
                date_received TEXT,
                narrative TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            INSERT INTO narratives
                (complaint_id, source_complaint_id, product, issue, date_received, narrative)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                1,
                "1001",
                "Credit card",
                "Billing dispute",
                "2025-01-15",
                "I emailed jane@example.com at 212-555-0199 about my credit card billing dispute.",
            ),
        )

    texts = [
        "credit card billing merchant charge dispute account",
        "credit card billing purchase merchant charge dispute",
        "mortgage escrow payment servicing account issue",
        "mortgage escrow payment servicing loan issue",
    ]
    labels = ["Credit card", "Credit card", "Mortgage", "Mortgage"]
    issues = ["Billing dispute", "Billing dispute", "Escrow issue", "Escrow issue"]
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
    matrix = vectorizer.fit_transform(texts)
    product_model = LogisticRegression(random_state=7).fit(matrix, labels)
    issue_model = LogisticRegression(random_state=7).fit(matrix, issues)
    joblib.dump(
        {
            "model_version": "test-narrative-model",
            "vectorizer": vectorizer,
            "models": {"product": product_model, "issue": issue_model},
        },
        model_path,
    )
    np.savez_compressed(
        index_path,
        complaint_ids=np.array([1001, 1002, 1003], dtype=np.uint64),
        narrative_flags=np.packbits(np.array([1, 0, 1], dtype=np.uint8), bitorder="little"),
    )
    metadata_path.write_text(
        '{"snapshot_date":"2026-08-11","sampled_nonempty_narratives":20000,'
        '"model_version":"test-narrative-model","model_limitations":["Test limitation."]}',
        encoding="utf-8",
    )
    return NarrativeIntelligenceService(store_path, model_path, index_path, metadata_path)


def test_preprocessing_masks_common_identifiers_and_handles_empty_text():
    assert sanitize_narrative(None) == ""
    assert sanitize_narrative(" \t ") == ""

    cleaned = clean_narrative(
        "Call 212-555-0199, email jane@example.com, account 123456789, "
        "SSN 123-45-6789 about a credit card billing dispute."
    )

    assert "212-555-0199" not in cleaned
    assert "jane@example.com" not in cleaned
    assert "123456789" not in cleaned
    assert "123-45-6789" not in cleaned
    assert "credit card billing dispute" in cleaned


def test_duplicate_texts_with_conflicting_labels_are_removed_from_training():
    rows = [
        {
            "source_complaint_id": "1",
            "product": "Credit card",
            "issue": "Billing dispute",
            "narrative": "same text for a card dispute",
        },
        {
            "source_complaint_id": "2",
            "product": "Mortgage",
            "issue": "Escrow",
            "narrative": "same text for a card dispute",
        },
    ]

    unique, counts = _unique_training_rows(rows)

    assert unique == []
    assert counts["conflicting_duplicate_texts"] == 1


def test_training_uses_temporal_splits_and_fits_vocabulary_on_training_only():
    records = []
    for index in range(300):
        category = "card" if index % 2 == 0 else "mortgage"
        issue = "billing" if category == "card" else "escrow"
        future_term = " futureonlyterm" if index >= 270 else ""
        records.append({
            "source_complaint_id": str(index + 1),
            "date_received": f"{2015 + index // 365:04d}-{(index // 30) % 12 + 1:02d}-{index % 28 + 1:02d}",
            "product": "Credit card" if category == "card" else "Mortgage",
            "issue": "Billing dispute" if issue == "billing" else "Escrow issue",
            "cleaned_narrative": f"{category} {issue} complaint payment account record {index}{future_term}",
        })

    bundle, metrics = _train_models(records, seed=7)

    assert metrics["split"]["train_rows"] + metrics["split"]["validation_rows"] + metrics["split"]["test_rows"] == 300
    assert metrics["targets"]["product"]["status"] == "trained"
    assert metrics["targets"]["issue"]["status"] == "trained"
    assert "futureonlyterm" not in bundle["vectorizer"].vocabulary_
    assert metrics["targets"]["product"]["test"]["confusion_matrix"]


def test_availability_index_streams_parquet_batches(tmp_path: Path):
    parquet_path = tmp_path / "source.parquet"
    escaped_path = parquet_path.as_posix().replace("'", "''")
    index_path = tmp_path / "availability.npz"
    connection = duckdb.connect()

    try:
        connection.execute(
            f"""
            COPY (
                SELECT * FROM (VALUES
                    ('101', 'published text'),
                    ('102', ' '),
                    ('103', NULL)
                ) AS source(complaint_id, narrative)
            ) TO '{escaped_path}' (FORMAT PARQUET)
            """
        )
        count = _write_availability_index(
            connection,
            parquet_path,
            index_path,
            expected_count=3,
        )
    finally:
        connection.close()

    with np.load(index_path, allow_pickle=False) as index:
        assert count == 3
        assert index["complaint_ids"].tolist() == [101, 102, 103]
        assert np.unpackbits(index["narrative_flags"], bitorder="little")[:3].tolist() == [1, 0, 0]


def test_sample_store_masks_common_identifiers_before_persisting(tmp_path: Path):
    output_path = tmp_path / "narratives.sqlite3"
    records = [{
        "source_complaint_id": "101",
        "product": "Credit card",
        "issue": "Billing dispute",
        "date_received": "2025-01-15",
        "narrative": "Email jane@example.com or call 212-555-0199 about the billing dispute.",
    }]

    count = _write_sample_store(records, {"101": 1}, output_path)

    import sqlite3
    with sqlite3.connect(output_path) as connection:
        stored_narrative = connection.execute(
            "SELECT narrative FROM narratives WHERE complaint_id = 1"
        ).fetchone()[0]

    assert count == 1
    assert "jane@example.com" not in stored_narrative
    assert "212-555-0199" not in stored_narrative
    assert "[redacted-email]" in stored_narrative
    assert "[redacted-phone]" in stored_narrative


@pytest.fixture
def api_with_narrative_sample(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Complaint.__table__.create(engine)
    db = Session(engine)
    db.add_all([
        Complaint(id=1, external_id="1001"),
        Complaint(id=2, external_id="1002"),
        Complaint(id=3, external_id="9999"),
    ])
    db.commit()
    service = _write_test_assets(tmp_path)
    monkeypatch.setattr(narrative_route, "narrative_intelligence_service", service)

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[require_reviewer] = lambda: {"role": "reviewer", "actor": "test"}
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_narrative_api_returns_matched_text_predictions_and_scrubs_identifiers(api_with_narrative_sample):
    response = api_with_narrative_sample.get("/api/historical/complaints/1/narrative-intelligence")

    assert response.status_code == 200
    result = response.json()
    assert result["narrative_availability"] == "available"
    assert result["predicted_product"]
    assert result["predicted_issue"]
    assert result["important_keywords"]
    assert "jane@example.com" not in result["narrative"]
    assert "212-555-0199" not in result["narrative"]
    assert result["model_version"] == "test-narrative-model"
    assert result["summary"] is None


def test_narrative_api_distinguishes_unavailable_unsampled_and_unknown(api_with_narrative_sample):
    unavailable = api_with_narrative_sample.get("/api/historical/complaints/2/narrative-intelligence")
    unknown = api_with_narrative_sample.get("/api/historical/complaints/3/narrative-intelligence")

    assert unavailable.status_code == 200
    assert unavailable.json()["narrative_availability"] == "not_publicly_available"
    assert unavailable.json()["message"] == NO_PUBLIC_NARRATIVE_MESSAGE
    assert unavailable.json()["narrative"] is None
    assert unknown.status_code == 200
    assert unknown.json()["narrative_availability"] == "not_in_source_snapshot"
    assert "unverified" in unknown.json()["message"]


def test_narrative_api_returns_404_for_invalid_complaint_id(api_with_narrative_sample):
    response = api_with_narrative_sample.get("/api/historical/complaints/4000/narrative-intelligence")

    assert response.status_code == 404


def test_narrative_api_requires_reviewer_or_admin(api_with_narrative_sample, monkeypatch):
    app.dependency_overrides.pop(require_reviewer)
    app.dependency_overrides[get_current_identity] = lambda: {
        "role": "analyst",
        "actor": "test-analyst",
    }

    response = api_with_narrative_sample.get("/api/historical/complaints/1/narrative-intelligence")

    assert response.status_code == 403

