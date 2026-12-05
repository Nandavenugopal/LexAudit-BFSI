import sys
from pathlib import Path
from datetime import datetime, timezone

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from fastapi.testclient import TestClient

from app.main import app
from app.api.routes import predictions as prediction_route
from app.models.entities import Analysis, Complaint, LiveComplaint, User


client = TestClient(app)


@pytest.fixture
def analyst_headers(isolated_database, override_identity):
    override_identity("analyst")
    return {}


def test_prediction_api_returns_m5_v2_uncalibrated_score(analyst_headers):
    response = client.post(
        "/api/predictions/",
        json={
            "date_received": "2025-01-15",
            "product": "Credit card",
            "issue": "Billing dispute",
            "company": "Example Bank",
            "state": "CA",
        },
        headers=analyst_headers,
    )

    assert response.status_code == 200
    result = response.json()
    assert result["model_version"] == "M5_V2"
    assert result["score_label"] == "Uncalibrated model score"
    assert result["calibration_applied"] is False
    assert result["model_name"] == "LexAudit-BFSI M5 LightGBM V2"
    assert result["explanation_status"] in {"available", "unavailable"}
    assert result["explanation_message"]
    assert 0 <= result["untimely_response_score"] <= 1
    assert "not a legal violation finding" in result["interpretation"]


def test_prediction_api_rejects_target_and_post_outcome_fields(analyst_headers):
    response = client.post(
        "/api/predictions/",
        json={
            "date_received": "2025-01-15",
            "product": "Credit card",
            "timely_response": "No",
        },
        headers=analyst_headers,
    )

    assert response.status_code == 422


def test_prediction_api_requires_date_and_complaint_metadata(analyst_headers):
    response = client.post("/api/predictions/", json={"product": "Credit card"}, headers=analyst_headers)
    assert response.status_code == 422

    response = client.post(
        "/api/predictions/",
        json={
            "date_received": "2025-01-15",
            "product": " ",
            "issue": "",
        },
        headers=analyst_headers,
    )
    assert response.status_code == 422


def test_prediction_cannot_attach_to_a_historical_complaint(analyst_headers, isolated_database):
    with isolated_database() as db:
        db.add(Complaint(id=88, external_id="historical-88"))
        db.commit()

    response = client.post(
        "/api/predictions/",
        json={
            "complaint_id": 88,
            "date_received": "2025-01-15",
            "product": "Credit card",
            "issue": "Billing dispute",
        },
        headers=analyst_headers,
    )

    assert response.status_code == 404
    with isolated_database() as db:
        assert db.query(Analysis).count() == 0


def test_prediction_uses_authorized_live_complaint_metadata(analyst_headers, isolated_database, monkeypatch):
    with isolated_database() as db:
        db.add(User(id=1, email="analyst@example.test", role="analyst", is_active=True))
        db.add(LiveComplaint(
            id=17,
            owner_id=1,
            title="Stored complaint",
            details="Stored live complaint details.",
            product="Stored product",
            issue="Stored issue",
            submitted_at=datetime(2025, 1, 15, tzinfo=timezone.utc),
        ))
        db.commit()

    captured = {}

    def fake_predict(records, **kwargs):
        captured["records"] = records
        captured["kwargs"] = kwargs
        return [{
            "model_name": "Test M5",
            "model_version": "test-version",
            "predicted_outcome": "Potentially untimely response",
            "untimely_response_probability": 0.4,
            "threshold": 0.2,
            "operating_mode": "balanced_f1",
            "calibration_applied": False,
            "explanation_method": None,
            "explanation_status": "unavailable",
            "explanation_message": "Unavailable in this test.",
            "top_factors": [],
            "model_limitations": [],
            "interpretation": "Test-only decision support.",
        }]

    monkeypatch.setattr(prediction_route, "predict_records", fake_predict)
    response = client.post(
        "/api/predictions/",
        json={
            "complaint_id": 17,
            "date_received": "2000-01-01",
            "product": "Untrusted product",
            "issue": "Untrusted issue",
        },
        headers=analyst_headers,
    )

    assert response.status_code == 200
    assert captured["records"]["date_received"] == "2025-01-15"
    assert captured["records"]["product"] == "Stored product"
    assert captured["records"]["issue"] == "Stored issue"
    assert response.json()["analysis_id"] is None
