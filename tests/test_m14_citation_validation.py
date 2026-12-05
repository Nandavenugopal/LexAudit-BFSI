import copy

import pytest

from compliance.validator import (
    CorpusValidationError,
    load_corpus,
    verify_report,
)


SNAPSHOT = "2026-11-24"
SOURCE_HASH = "a" * 64
CHUNK_ID = "chunk-valid-1005-11"
CONTENT = (
    "§ 1005.11 Procedures for resolving errors. "
    "A financial institution shall investigate promptly."
)


@pytest.fixture
def corpus():
    return {
        CHUNK_ID: {
            "chunk_id": CHUNK_ID,
            "cfr_citation": "12 CFR 1005.11",
            "source_url": (
                "https://www.ecfr.gov/on/2026-11-24/title-12/section-1005-11"
            ),
            "snapshot_date": SNAPSHOT,
            "source_sha256": SOURCE_HASH,
            "content": CONTENT,
        }
    }


@pytest.fixture
def manifest():
    return {
        "milestone": "M8",
        "snapshot_date": SNAPSHOT,
        "parts": {
            "1005": {
                "source_sha256": SOURCE_HASH,
            }
        },
    }


@pytest.fixture
def report():
    return {
        "analysis_status": "completed",
        "relevant_regulations": [{
            "document": "Regulation E",
            "section": "12 CFR 1005.11",
            "citation_id": CHUNK_ID,
            "relevance": "Potentially relevant to the reported issue.",
            "evidence_quote": "A financial institution shall investigate promptly.",
        }],
    }


def test_m14_accepts_valid_corpus_and_retrieval_citation(
    report, corpus, manifest
):
    retrieved = [{
        "chunk_id": CHUNK_ID,
        "content": CONTENT,
        "metadata": {
            "cfr_citation": "12 CFR 1005.11",
        },
    }]

    result = verify_report(report, retrieved, corpus, manifest)

    assert result["valid"] is True
    assert result["validation_status"] == "PASS"
    assert result["retrieval_membership_checked"] is True
    assert result["verified_citation_count"] == 1


def test_m14_rejects_fabricated_citation_id(report, corpus, manifest):
    report["relevant_regulations"][0]["citation_id"] = "fabricated-id"

    result = verify_report(report, [], corpus, manifest)

    assert result["valid"] is False
    assert any("unknown/fabricated" in error for error in result["errors"])


def test_m14_rejects_citation_not_in_retrieval_result(
    report, corpus, manifest
):
    result = verify_report(report, [], corpus, manifest)

    assert result["valid"] is False
    assert any("not in the supplied retrieval result" in error
               for error in result["errors"])


def test_m14_marks_missing_retrieval_list_as_partial(
    report, corpus, manifest
):
    result = verify_report(report, None, corpus, manifest)

    assert result["valid"] is True
    assert result["validation_status"] == "PARTIAL"
    assert result["retrieval_membership_checked"] is False


def test_m14_rejects_wrong_section(report, corpus, manifest):
    report["relevant_regulations"][0]["section"] = "12 CFR 1005.6"

    result = verify_report(report, None, corpus, manifest)

    assert result["valid"] is False
    assert any("section mismatch" in error for error in result["errors"])


def test_m14_rejects_non_official_source_url(report, corpus, manifest):
    corpus[CHUNK_ID]["source_url"] = "https://example.com/fake-regulation"

    result = verify_report(report, None, corpus, manifest)

    assert result["valid"] is False
    assert any("non-official eCFR" in error for error in result["errors"])


def test_m14_rejects_wrong_snapshot_date(report, corpus, manifest):
    corpus[CHUNK_ID]["snapshot_date"] = "2025-01-01"

    result = verify_report(report, None, corpus, manifest)

    assert result["valid"] is False
    assert any("snapshot mismatch" in error for error in result["errors"])


def test_m14_rejects_wrong_source_hash(report, corpus, manifest):
    corpus[CHUNK_ID]["source_sha256"] = "b" * 64

    result = verify_report(report, None, corpus, manifest)

    assert result["valid"] is False
    assert any("SHA-256" in error for error in result["errors"])


def test_m14_rejects_fabricated_quote(report, corpus, manifest):
    report["relevant_regulations"][0]["evidence_quote"] = (
        "The bank must pay one million dollars immediately."
    )

    result = verify_report(report, None, corpus, manifest)

    assert result["valid"] is False
    assert any("not present in the stored source chunk" in error
               for error in result["errors"])


def test_m14_rejects_completed_report_without_citations(corpus, manifest):
    empty_report = {
        "analysis_status": "completed",
        "relevant_regulations": [],
    }

    result = verify_report(empty_report, None, corpus, manifest)

    assert result["valid"] is False
    assert any("missing-citation" in error for error in result["errors"])


def test_m14_rejects_abstained_report_with_citations(
    report, corpus, manifest
):
    report["analysis_status"] = "abstained"

    result = verify_report(report, None, corpus, manifest)

    assert result["valid"] is False
    assert any("Abstained report" in error for error in result["errors"])


def test_m14_rejects_duplicate_corpus_chunk_ids(tmp_path):
    chunk = {
        "chunk_id": "duplicate",
        "content": "text",
    }
    path = tmp_path / "chunks.jsonl"
    import json
    path.write_text(
        json.dumps(chunk) + "\n" + json.dumps(chunk) + "\n",
        encoding="utf-8",
    )

    with pytest.raises(CorpusValidationError):
        load_corpus(path)


def test_m14_checks_retrieved_quote_and_metadata(
    report, corpus, manifest
):
    retrieved = [{
        "chunk_id": CHUNK_ID,
        "content": "Different retrieved content.",
        "metadata": {
            "cfr_citation": "12 CFR 1005.11",
        },
    }]

    result = verify_report(report, retrieved, corpus, manifest)

    assert result["valid"] is False
    assert any("retrieved evidence content" in error
               for error in result["errors"])

def test_m14_accepts_official_dotted_ecfr_section_url():
    from compliance.citations import is_official_ecfr_url

    assert is_official_ecfr_url(
        "https://www.ecfr.gov/on/2026-11-24/title-12/section-1005.14"
    )


def test_m14_accepts_hyphenated_ecfr_section_url():
    from compliance.citations import is_official_ecfr_url

    assert is_official_ecfr_url(
        "https://www.ecfr.gov/on/2026-11-24/title-12/section-1005-14"
    )


def test_m14_rejects_unofficial_ecfr_lookalike_domain():
    from compliance.citations import is_official_ecfr_url

    assert not is_official_ecfr_url(
        "https://www.ecfr.gov.example.com/on/2026-11-24/title-12/section-1005.14"
    )


def test_m14_rejects_http_ecfr_url():
    from compliance.citations import is_official_ecfr_url

    assert not is_official_ecfr_url(
        "http://www.ecfr.gov/on/2026-11-24/title-12/section-1005.14"
    )
