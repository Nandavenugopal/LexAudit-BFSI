import time

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.entities import (
    Complaint,
    LiveAnalysis,
    LiveComplaint,
    LiveComplaintAssignment,
    LiveEvidence,
    LiveReview,
    User,
)
from app.schemas.regulatory_analysis import RegulatoryAnalysisReport, RegulatoryEvidence
from app.services import live_analysis
from app.services.narrative_intelligence import NarrativeAssetsUnavailable


def _prediction_result():
    return {
        "untimely_response_probability": 0.41,
        "predicted_outcome": "Potentially untimely response",
        "threshold": 0.102,
        "operating_mode": "balanced_f1",
        "model_name": "LexAudit-BFSI M5 LightGBM V2",
        "model_version": "M5_V2",
        "calibration_applied": False,
        "top_factors": [{
            "feature": "issue",
            "value": "Billing dispute",
            "shap_value": 0.32,
            "direction": "increases_risk",
        }],
        "explanation_method": "TreeSHAP (raw LightGBM output)",
        "explanation_status": "available",
        "explanation_message": "Contribution fixture for this isolated test.",
        "model_limitations": ["Test-only model limitation."],
        "interpretation": "Historical outcome risk estimate; not a legal violation finding.",
    }


def _narrative_result():
    return {
        "narrative_availability": "available",
        "message": "Classified submitted text using the existing local NLP models.",
        "narrative": "PRIVATE NARRATIVE BODY MUST NOT BE PERSISTED",
        "source_product": None,
        "source_issue": None,
        "predicted_product": "Credit card",
        "predicted_issue": "Billing dispute",
        "important_keywords": ["billing", "dispute"],
        "model_name": "TF-IDF + Logistic Regression",
        "model_version": "test-narrative-model",
        "model_limitations": ["Test-only narrative limitation."],
    }


def _validated_report():
    return RegulatoryAnalysisReport(
        summary="The reported billing issue may merit human review.",
        analysis_status="completed",
        relevant_regulations=[
            RegulatoryEvidence(
                document="Regulation Z",
                section="12 CFR 1026.13",
                citation_id="test-chunk-1026-13",
                relevance="Test-only relevance statement.",
                evidence_quote="A billing error notice must be investigated.",
                source_url="https://www.ecfr.gov/on/2026-11-24/title-12/section-1026-13",
                snapshot_date="2026-11-24",
            )
        ],
        observations=[],
        missing_information=[],
        limitations=["Test-only regulatory limitation."],
        human_review_required=True,
        human_review_questions=["Verify the reported facts."],
    )


class FakeNarrativeService:
    error = None

    def analyze_text(self, _text):
        if self.error:
            raise self.error
        return _narrative_result()


class FakeAnalysisService:
    provider = "test-local-provider"
    error = None

    def analyze(self, _request):
        if self.error:
            raise self.error
        return _validated_report()


@pytest.fixture
def live_workflow(isolated_database, override_identity, monkeypatch):
    with isolated_database() as db:
        db.add_all([
            User(id=1, email="analyst@example.test", role="analyst", is_active=True),
            User(id=2, email="reviewer@example.test", role="reviewer", is_active=True),
            User(id=3, email="admin@example.test", role="admin", is_active=True),
            LiveComplaint(
                id=1,
                owner_id=1,
                title="Billing dispute",
                details="The consumer reports a billing dispute.",
                narrative="PRIVATE NARRATIVE BODY MUST NOT BE PERSISTED",
                product="Credit card",
                issue="Billing dispute",
                company="Example Bank",
                state="CA",
            ),
            Complaint(id=1, external_id="historical-1", product="Historical product"),
        ])
        db.add(LiveComplaintAssignment(
            complaint_id=1,
            reviewer_id=2,
            assigned_by_id=3,
        ))
        db.commit()

    narrative_service = FakeNarrativeService()
    analysis_service = FakeAnalysisService()
    monkeypatch.setattr(live_analysis, "narrative_intelligence_service", narrative_service)
    monkeypatch.setattr(live_analysis, "get_analysis_service", lambda: analysis_service)
    monkeypatch.setattr(live_analysis, "predict_records", lambda *args, **kwargs: [_prediction_result()])
    monkeypatch.setattr(live_analysis, "SessionLocal", isolated_database)
    override_identity("analyst", user_id=1, email="analyst@example.test")
    with TestClient(app) as client:
        yield client, isolated_database, override_identity, narrative_service, analysis_service


def _execute(session_factory, actor_id=1, actor_email="analyst@example.test"):
    with session_factory() as db:
        return live_analysis.execute_live_analysis(
            complaint_id=1,
            actor_id=actor_id,
            actor_email=actor_email,
            operating_mode="balanced_f1",
            db=db,
        )


def test_live_workflow_persists_findings_evidence_and_reviewer_decision(live_workflow):
    client, session_factory, override_identity, _, _ = live_workflow
    result = _execute(session_factory)
    report = result.report.model_dump(mode="json")

    assert result.workflow_status == "completed"
    assert report["prediction"]["model_version"] == "M5_V2"
    assert report["citation_validation_status"] == "validated"
    assert report["narrative_findings"]["predicted_issue"] == "Billing dispute"
    assert "narrative" not in report["narrative_findings"]
    assert report["module_statuses"]["ml"]["status"] == "completed"
    assert report["human_review_required"] is True
    assert "not a finding" in report["human_review_recommendation"]

    with session_factory() as db:
        analysis = db.query(LiveAnalysis).filter(LiveAnalysis.id == result.id).one()
        evidence = db.query(LiveEvidence).filter(LiveEvidence.analysis_id == result.id).all()
        assert analysis.model_version == "M5_V2"
        assert len(evidence) == 1
        assert evidence[0].validation_status == "validated"
        assert "PRIVATE NARRATIVE BODY" not in str(analysis.report)

    override_identity("reviewer", user_id=2, email="reviewer@example.test")
    decision = client.post(
        f"/api/reviews/audits/{result.id}/decision",
        json={"decision": "approved", "comments": "Reviewed in isolated test."},
    )
    assert decision.status_code == 200
    assert decision.json()["analysis_id"] == result.id
    with session_factory() as db:
        assert db.query(LiveReview).filter(LiveReview.analysis_id == result.id).count() == 1


def test_live_analysis_job_completes_for_ui_polling(live_workflow):
    client, _, _, _, _ = live_workflow
    started = client.post("/api/complaints/1/analysis/jobs", json={})
    assert started.status_code == 202
    job = started.json()
    deadline = time.monotonic() + 5
    while job["status"] in {"queued", "running"} and time.monotonic() < deadline:
        time.sleep(0.01)
        job = client.get(f"/api/complaints/analysis/jobs/{job['job_id']}").json()

    assert job["status"] == "completed"
    assert job["result"]["report"]["citation_validation_status"] == "validated"


def test_module_failures_and_unavailable_narrative_produce_partial_report(live_workflow, monkeypatch):
    _, session_factory, _, narrative_service, analysis_service = live_workflow
    narrative_service.error = NarrativeAssetsUnavailable("Test narrative assets unavailable.")
    analysis_service.error = RuntimeError("Test retrieval unavailable.")

    def fail_prediction(*args, **kwargs):
        raise RuntimeError("Test model unavailable.")

    monkeypatch.setattr(live_analysis, "predict_records", fail_prediction)
    result = _execute(session_factory)
    report = result.report.model_dump(mode="json")

    assert report["workflow_status"] == "partial"
    assert report["prediction"] is None
    assert report["module_statuses"]["ml"]["status"] == "unavailable"
    assert report["module_statuses"]["narrative"]["status"] == "unavailable"
    assert report["module_statuses"]["regulatory"]["status"] == "unavailable"
    assert report["citation_validation_status"] == "unavailable"
    assert report["relevant_regulations"] == []

    with session_factory() as db:
        assert db.query(LiveAnalysis).count() == 1
        assert db.query(LiveEvidence).count() == 0


def test_missing_narrative_is_reported_without_aborting(live_workflow):
    _, session_factory, _, _, _ = live_workflow
    with session_factory() as db:
        complaint = db.query(LiveComplaint).filter(LiveComplaint.id == 1).one()
        complaint.narrative = None
        db.commit()

    result = _execute(session_factory)
    report = result.report.model_dump(mode="json")
    assert report["workflow_status"] == "completed"
    assert report["narrative_findings"] is None
    assert report["module_statuses"]["narrative"]["status"] == "not_publicly_available"


def test_invalid_citation_abstention_does_not_persist_evidence(live_workflow):
    _, session_factory, _, _, analysis_service = live_workflow
    analysis_service.analyze = lambda _request: RegulatoryAnalysisReport(
        summary="Analysis withheld after citation validation failure.",
        analysis_status="abstained",
        relevant_regulations=[],
        observations=[],
        missing_information=[],
        limitations=["Citation validation failed; evidence was withheld."],
        human_review_required=True,
        human_review_questions=[],
        abstention_reason="Citation validation failed: source quote mismatch.",
    )

    result = _execute(session_factory)
    assert result.report.citation_validation_status == "failed"
    assert result.report.relevant_regulations == []
    with session_factory() as db:
        assert db.query(LiveEvidence).count() == 0


def test_live_access_is_user_scoped_and_historical_rows_stay_out_of_operational_data(live_workflow):
    client, session_factory, override_identity, _, _ = live_workflow
    with session_factory() as db:
        db.add(User(id=4, email="other@example.test", role="analyst", is_active=True))
        db.add(LiveComplaint(
            id=2,
            owner_id=4,
            title="Other user's complaint",
            details="Private complaint details.",
        ))
        db.commit()

    listed = client.get("/api/complaints/search")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["items"]] == [1]
    assert client.get("/api/complaints/2").status_code == 404
    stats = client.get("/api/complaints/stats")
    assert stats.status_code == 200
    assert stats.json()["total_submitted_complaints"] == 1

    override_identity("reviewer", user_id=2, email="reviewer@example.test")
    reviewer_rows = client.get("/api/complaints/")
    assert reviewer_rows.status_code == 200
    assert [item["id"] for item in reviewer_rows.json()] == [1]


def test_analyst_cannot_access_reviewer_or_administrator_controls(live_workflow):
    client, _, _, _, _ = live_workflow
    assert client.get("/api/reviews/audits").status_code == 403
    assert client.get("/api/admin/users").status_code == 403


def test_new_complaint_is_owned_and_analysis_job_is_started(live_workflow):
    client, session_factory, _, _, _ = live_workflow
    response = client.post(
        "/api/complaints/",
        json={
            "title": "New consumer submission",
            "details": "A consumer reports a payment posting issue.",
            "narrative": "The payment has not posted to the account.",
            "product": "Checking account",
            "issue": "Payment posting",
        },
    )

    assert response.status_code == 201
    created = response.json()
    assert created["is_owner"] is True
    assert created["analysis_job_id"]
    job = client.get(f"/api/complaints/analysis/jobs/{created['analysis_job_id']}")
    assert job.status_code == 200
    deadline = time.monotonic() + 5
    while job.json()["status"] in {"queued", "running"} and time.monotonic() < deadline:
        time.sleep(0.01)
        job = client.get(f"/api/complaints/analysis/jobs/{created['analysis_job_id']}")
    assert job.json()["status"] == "completed"

    with session_factory() as db:
        stored = db.query(LiveComplaint).filter(LiveComplaint.id == created["id"]).one()
        assert stored.owner_id == 1
        assert stored.narrative == "The payment has not posted to the account."


def test_only_admin_can_assign_roles_and_publicly_assignable_roles_exclude_admin(live_workflow):
    client, _, override_identity, _, _ = live_workflow
    payload = {"email": "analyst@example.test", "role": "reviewer"}

    denied_analyst = client.patch("/api/admin/users/role", json=payload)
    assert denied_analyst.status_code == 403

    override_identity("reviewer", user_id=2, email="reviewer@example.test")
    denied_reviewer = client.patch("/api/admin/users/role", json=payload)
    assert denied_reviewer.status_code == 403

    override_identity("admin", user_id=3, email="admin@example.test")
    promoted = client.patch("/api/admin/users/role", json=payload)
    assert promoted.status_code == 200
    assert promoted.json()["role"] == "reviewer"
    forbidden_admin_assignment = client.patch(
        "/api/admin/users/role",
        json={"email": "analyst@example.test", "role": "admin"},
    )
    assert forbidden_admin_assignment.status_code == 422
