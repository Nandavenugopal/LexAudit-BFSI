import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from fastapi.testclient import TestClient
from app.main import app
from app.api.routes.complaints import _complaint_search_filter

client = TestClient(app)


def test_m15_root_and_health():
    assert client.get("/").status_code == 200
    assert client.get("/health").status_code == 200


def test_m15_openapi_contains_expected_routes():
    schema = client.get("/openapi.json").json()
    paths = schema["paths"]

    assert "/api/complaints/" in paths
    assert "/api/regulatory/search" in paths
    assert "/api/historical/complaints/search" in paths
    assert "/api/complaints/{complaint_id}/analysis/jobs" in paths
    assert "/api/regulatory/analyze" not in paths
    assert "/api/reviews/audits" in paths
    assert "/api/reviews/audits/{audit_run_id}/decision" in paths


def test_m15_complaint_pagination_rejects_negative_skip(override_identity):
    override_identity("analyst")
    response = client.get("/api/complaints/?skip=-1")
    assert response.status_code == 422


def test_m15_complaint_pagination_rejects_large_limit(override_identity):
    override_identity("analyst")
    response = client.get("/api/complaints/?limit=201")
    assert response.status_code == 422


def test_m15_complaint_search_rejects_large_limit(override_identity):
    override_identity("analyst")
    response = client.get("/api/complaints/search?limit=201")
    assert response.status_code == 422


def test_numeric_complaint_search_uses_indexable_exact_ids():
    sql = str(
        _complaint_search_filter("12345").compile(
            compile_kwargs={"literal_binds": True}
        )
    )

    assert "complaints.id = 12345" in sql
    assert "complaints.external_id = '12345'" in sql
    assert "complaints.company" not in sql
    assert "complaints.issue" not in sql


def test_complaint_search_paginates_and_matches_exact_id(override_identity):
    override_identity("analyst")
    first_page = client.get(
        "/api/historical/complaints/search?skip=0&limit=1&sort_by=id&sort_dir=desc"
    )
    assert first_page.status_code == 200
    first_row = first_page.json()["items"][0]

    match = client.get(
        f"/api/historical/complaints/search?q={first_row['id']}&skip=0&limit=10&sort_by=id"
    )

    assert match.status_code == 200
    result = match.json()
    assert result["total"] >= 1
    assert any(item["id"] == first_row["id"] for item in result["items"])
    assert "raw_payload" not in result["items"][0]


def test_live_stats_exclude_historical_records_and_historical_analytics_are_explicit(
    override_identity,
    isolated_database,
):
    override_identity("analyst")
    response = client.get("/api/complaints/stats")

    assert response.status_code == 200
    live_stats = response.json()
    assert "total_submitted_complaints" in live_stats
    assert "total_complaints" not in live_stats

    historical = client.get("/api/historical/analytics")
    assert historical.status_code == 200
    historical_stats = historical.json()
    assert historical_stats["total_records"] == 19_495_305
    assert historical_stats["total_is_exact"] is True
    assert historical_stats["data_label"].startswith("Historical CFPB")
    assert historical_stats["top_products"]
    assert historical_stats["top_issues"]
    assert historical_stats["yearly_counts"]


def test_m16_review_requires_authentication_or_configuration():
    response = client.get("/api/reviews/audits")
    assert response.status_code in (401, 503)
