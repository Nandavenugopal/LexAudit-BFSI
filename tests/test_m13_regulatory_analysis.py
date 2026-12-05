import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.api.routes import regulatory_analysis as regulatory_route
from app.core.config import settings
from app.core.security import get_current_identity
from app.main import app
from app.schemas.regulatory_analysis import RegulatoryAnalysisRequest
from app.services import regulatory_analysis as regulatory_service
from app.services.regulatory_analysis import (
    get_analysis_provider_status,
    get_analysis_service,
    run_analysis,
    run_local_analysis,
)


client = TestClient(app)


def analyst_headers(monkeypatch):
    app.dependency_overrides[get_current_identity] = lambda: {
        "user_id": 1,
        "role": "analyst",
        "actor": "test-m13-analyst",
    }
    return {}


class FakeRetriever:
    def __init__(self, results):
        self.results = results
        self.last_query = None

    def search(self, query, **kwargs):
        self.last_query = query
        return self.results


class FakeCompletions:
    def __init__(self, content):
        self.content = content
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        message = SimpleNamespace(content=self.content)
        choice = SimpleNamespace(message=message)
        return SimpleNamespace(choices=[choice])


class FakeClient:
    def __init__(self, content):
        self.completions = FakeCompletions(content)
        self.chat = SimpleNamespace(completions=self.completions)


def evidence():
    return [{
        "chunk_id": "chunk-1005-11",
        "content": (
            "12 CFR 1005.11 Procedures for resolving errors. "
            "A financial institution shall investigate promptly."
        ),
        "metadata": {
            "cfr_citation": "12 CFR 1005.11",
            "section_number": "1005.11",
            "regulation_name": "Regulation E",
            "source_url": "https://www.ecfr.gov/on/2026-11-24/title-12/section-1005-11",
            "snapshot_date": "2026-11-24",
            "effective_date": "2020-07-21",
            "amendment_date": "2020-07-21",
            "issue_date": "2023-03-29",
        },
    }]


def valid_model_output():
    return {
        "summary": "The reported issue may warrant review of error-resolution procedures.",
        "analysis_status": "completed",
        "relevant_regulations": [{
            "document": "Regulation E",
            "section": "12 CFR 1005.11",
            "citation_id": "chunk-1005-11",
            "relevance": "The reported facts may relate to the procedures described in this provision.",
            "evidence_quote": "A financial institution shall investigate promptly.",
        }],
        "observations": ["The complaint describes a disputed electronic transfer."],
        "missing_information": ["The date the institution received notice."],
        "limitations": ["The complaint allegations have not been independently verified."],
        "human_review_required": True,
        "human_review_questions": ["When was the error first reported?"],
        "abstention_reason": None,
    }


def valid_local_model_output():
    return {
        "summary": "The reported transfer dispute may merit review of error-resolution procedures.",
        "relevance": "The allegations may relate to this provision's procedures for resolving electronic transfer errors.",
        "citation_id": "chunk-1005-11",
        "abstain": False,
        "missing_information": "The date the institution received the error notice.",
    }


def request():
    return RegulatoryAnalysisRequest(
        complaint_text="I reported an electronic transfer error and have not received a response.",
        product="Checking or savings account",
        issue="Problem with an electronic funds transfer",
    )


def test_m13_accepts_valid_source_backed_citation():
    client = FakeClient(json.dumps(valid_model_output()))
    report = run_analysis(request(), FakeRetriever(evidence()), client, "test-model")

    assert report.analysis_status == "completed"
    assert len(report.relevant_regulations) == 1
    assert report.relevant_regulations[0].citation_id == "chunk-1005-11"
    assert report.relevant_regulations[0].source_url == (
        "https://www.ecfr.gov/on/2026-11-24/title-12/section-1005-11"
    )
    assert report.relevant_regulations[0].snapshot_date == "2026-11-24"
    assert report.relevant_regulations[0].effective_date == "2020-07-21"
    assert report.human_review_required is True
    assert len(client.completions.calls) == 1


def test_local_analysis_attaches_and_validates_retrieved_citation():
    retrieved = evidence()
    client = FakeClient(json.dumps(valid_local_model_output()))

    report = run_local_analysis(
        request(),
        FakeRetriever(retrieved),
        client,
        "qwen2.5:3b",
    )

    citation = report.relevant_regulations[0]
    assert report.analysis_status == "completed"
    assert citation.citation_id == "chunk-1005-11"
    assert citation.section == "12 CFR 1005.11"
    assert citation.evidence_quote in retrieved[0]["content"]
    assert citation.source_url == retrieved[0]["metadata"]["source_url"]
    assert report.human_review_required is True
    assert client.completions.calls[0]["max_tokens"] == 192


def test_local_analysis_uses_only_the_retrieved_citation():
    output = valid_local_model_output()
    output["citation_id"] = "invented-id"
    report = run_local_analysis(
        request(),
        FakeRetriever(evidence()),
        FakeClient(json.dumps(output)),
        "qwen2.5:3b",
    )

    assert report.analysis_status == "completed"
    assert report.relevant_regulations[0].citation_id == "chunk-1005-11"


def test_m13_abstains_on_unknown_citation_id():
    output = valid_model_output()
    output["relevant_regulations"][0]["citation_id"] = "invented-id"

    report = run_analysis(
        request(),
        FakeRetriever(evidence()),
        FakeClient(json.dumps(output)),
        "test-model",
    )

    assert report.analysis_status == "abstained"
    assert report.relevant_regulations == []
    assert "Citation validation failed" in report.abstention_reason


def test_m13_abstains_on_fabricated_quote():
    output = valid_model_output()
    output["relevant_regulations"][0]["evidence_quote"] = (
        "The institution must pay the consumer one million dollars."
    )

    report = run_analysis(
        request(),
        FakeRetriever(evidence()),
        FakeClient(json.dumps(output)),
        "test-model",
    )

    assert report.analysis_status == "abstained"
    assert report.relevant_regulations == []


def test_m13_abstains_on_non_ecfr_https_citation():
    source = evidence()
    source[0]["metadata"]["source_url"] = "https://example.com/fake"
    report = run_analysis(
        request(),
        FakeRetriever(source),
        FakeClient(json.dumps(valid_model_output())),
        "test-model",
    )

    assert report.analysis_status == "abstained"
    assert report.relevant_regulations == []


def test_retrieval_only_endpoint_returns_source_evidence_without_llm(monkeypatch):
    headers = analyst_headers(monkeypatch)
    monkeypatch.setattr(
        regulatory_route,
        "get_retrieval_service",
        lambda: FakeRetriever(evidence()),
    )

    response = client.post(
        "/api/regulatory/search",
        json={"query": "electronic fund transfer error", "top_k": 1},
        headers=headers,
    )

    assert response.status_code == 200
    result = response.json()
    assert result["mode"] == "retrieval_only"
    assert result["llm_analysis_performed"] is False
    assert result["human_review_required"] is True
    assert len(result["results"]) == 1
    assert result["results"][0]["section"] == "12 CFR 1005.11"
    assert result["results"][0]["source_url"] == (
        "https://www.ecfr.gov/on/2026-11-24/title-12/section-1005-11"
    )


def test_retrieval_only_endpoint_validates_query(monkeypatch):
    headers = analyst_headers(monkeypatch)
    response = client.post(
        "/api/regulatory/search",
        json={"query": "   "},
        headers=headers,
    )

    assert response.status_code == 422


def test_retrieval_only_endpoint_rejects_non_ecfr_source(monkeypatch):
    headers = analyst_headers(monkeypatch)
    source = evidence()
    source[0]["metadata"]["source_url"] = "https://example.com/fake"
    monkeypatch.setattr(
        regulatory_route,
        "get_retrieval_service",
        lambda: FakeRetriever(source),
    )

    response = client.post(
        "/api/regulatory/search",
        json={"query": "electronic fund transfer error", "top_k": 1},
        headers=headers,
    )

    assert response.status_code == 502
    assert response.json()["detail"] == "Regulatory retrieval failed source validation."


def test_unavailable_local_provider_keeps_retrieval_only_available(monkeypatch):
    headers = analyst_headers(monkeypatch)
    monkeypatch.setattr(
        settings,
        "LOCAL_LLM_BASE_URL",
        "http://127.0.0.1:1/v1",
    )
    monkeypatch.setattr(regulatory_route, "get_retrieval_service", lambda: FakeRetriever(evidence()))

    status_response = client.get(
        "/api/regulatory/provider-status",
        headers=headers,
    )
    search_response = client.post(
        "/api/regulatory/search",
        json={"query": "electronic fund transfer error", "top_k": 1},
        headers=headers,
    )

    assert status_response.status_code == 200
    assert status_response.json()["provider"] == "ollama"
    assert status_response.json()["available"] is False
    assert search_response.status_code == 200
    assert search_response.json()["llm_analysis_performed"] is False


def test_local_provider_status_does_not_require_openai_key(monkeypatch):
    monkeypatch.setattr(settings, "REGULATORY_LLM_PROVIDER", "local")
    monkeypatch.setattr(settings, "OPENAI_API_KEY", None)
    monkeypatch.setattr(settings, "LOCAL_LLM_BASE_URL", "http://127.0.0.1:1/v1")

    status = get_analysis_provider_status()

    assert status.provider == "ollama"
    assert status.status == "unavailable"
    assert "retrieval-only search remains available" in status.message


def test_local_analysis_service_uses_ollama_without_openai_key(monkeypatch):
    monkeypatch.setattr(settings, "REGULATORY_LLM_PROVIDER", "local")
    monkeypatch.setattr(settings, "OPENAI_API_KEY", None)
    monkeypatch.setattr(settings, "LOCAL_LLM_MODEL", "qwen2.5:3b")
    monkeypatch.setattr(
        regulatory_service,
        "_get_retriever",
        lambda: FakeRetriever(evidence()),
    )
    monkeypatch.setattr(
        regulatory_service,
        "get_analysis_provider_status",
        lambda: type("Status", (), {"available": True})(),
    )
    client_options = {}

    def fake_openai(**kwargs):
        client_options.update(kwargs)
        return FakeClient("{}")

    monkeypatch.setattr(regulatory_service, "OpenAI", fake_openai)
    get_analysis_service.cache_clear()
    try:
        service = get_analysis_service()
    finally:
        get_analysis_service.cache_clear()
        if client_options.get("http_client"):
            client_options["http_client"].close()

    assert service.provider == "ollama:qwen2.5:3b"
    assert client_options["api_key"] == "ollama"
    assert client_options["base_url"] == settings.LOCAL_LLM_BASE_URL


def test_unscoped_legacy_analysis_routes_are_not_exposed():
    assert client.post("/api/regulatory/analyze", json=request().model_dump(mode="json")).status_code == 404
    assert client.post("/api/regulatory/jobs", json=request().model_dump(mode="json")).status_code == 404


def test_m13_abstains_when_retrieval_returns_no_evidence():
    client = FakeClient("{}")
    report = run_analysis(request(), FakeRetriever([]), client, "test-model")

    assert report.analysis_status == "abstained"
    assert report.relevant_regulations == []
    assert client.completions.calls == []


def test_m13_abstains_when_model_returns_invalid_json():
    report = run_analysis(
        request(),
        FakeRetriever(evidence()),
        FakeClient("not valid JSON"),
        "test-model",
    )

    assert report.analysis_status == "abstained"
    assert report.relevant_regulations == []


def test_m13_abstained_model_output_cannot_keep_citations():
    output = valid_model_output()
    output["analysis_status"] = "abstained"
    output["abstention_reason"] = "Insufficient evidence."

    report = run_analysis(
        request(),
        FakeRetriever(evidence()),
        FakeClient(json.dumps(output)),
        "test-model",
    )

    assert report.analysis_status == "abstained"
    assert report.relevant_regulations == []


def test_m13_rejects_empty_complaint_context():
    from pydantic import ValidationError
    import pytest

    with pytest.raises(ValidationError):
        RegulatoryAnalysisRequest()