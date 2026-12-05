import json

import pytest

from retrieval.bm25 import BM25Retriever, tokenize


def create_corpus(path):
    chunks = [
        {
            "chunk_id": "payment-1",
            "content": "Electronic fund transfer initial disclosure requirements.",
            "cfr_citation": "12 CFR 1005.7",
            "part_number": "1005",
        },
        {
            "chunk_id": "payment-2",
            "content": "Electronic fund transfer error resolution procedures.",
            "cfr_citation": "12 CFR 1005.11",
            "part_number": "1005",
        },
        {
            "chunk_id": "credit-1",
            "content": "Credit card billing error resolution requirements.",
            "cfr_citation": "12 CFR 1026.13",
            "part_number": "1026",
        },
    ]

    path.write_text(
        "\n".join(json.dumps(chunk) for chunk in chunks) + "\n",
        encoding="utf-8",
    )


def test_tokenizer_preserves_cfr_section_numbers():
    tokens = tokenize("See 12 CFR 1005.7 and section 1026.13.")

    assert "1005.7" in tokens
    assert "1026.13" in tokens
    assert "cfr" in tokens


def test_bm25_returns_relevant_results(tmp_path):
    source = tmp_path / "chunks.jsonl"
    create_corpus(source)

    retriever = BM25Retriever(source)
    results = retriever.search("electronic fund transfer disclosure")

    assert results
    assert results[0]["chunk_id"] == "payment-1"
    assert results[0]["metadata"]["cfr_citation"] == "12 CFR 1005.7"


def test_bm25_returns_scores_and_metadata(tmp_path):
    source = tmp_path / "chunks.jsonl"
    create_corpus(source)

    results = BM25Retriever(source).search("billing error", top_k=5)

    assert results
    import math
    assert all(math.isfinite(result["score"]) for result in results)
    assert all("cfr_citation" in result["metadata"] for result in results)


def test_bm25_respects_top_k(tmp_path):
    source = tmp_path / "chunks.jsonl"
    create_corpus(source)

    results = BM25Retriever(source).search(
        "electronic fund transfer",
        top_k=1,
    )

    assert len(results) == 1


def test_bm25_rejects_empty_query(tmp_path):
    source = tmp_path / "chunks.jsonl"
    create_corpus(source)

    retriever = BM25Retriever(source)

    with pytest.raises(ValueError, match="non-empty"):
        retriever.search("  ")


def test_bm25_rejects_invalid_top_k(tmp_path):
    source = tmp_path / "chunks.jsonl"
    create_corpus(source)

    retriever = BM25Retriever(source)

    with pytest.raises(ValueError, match="positive integer"):
        retriever.search("payment", top_k=0)


def test_bm25_rejects_missing_source():
    with pytest.raises(FileNotFoundError):
        BM25Retriever("missing_regulatory_chunks.jsonl")


def test_bm25_rejects_duplicate_chunk_ids(tmp_path):
    source = tmp_path / "chunks.jsonl"

    chunks = [
        {"chunk_id": "same", "content": "Payment disclosure"},
        {"chunk_id": "same", "content": "Credit disclosure"},
    ]

    source.write_text(
        "\n".join(json.dumps(chunk) for chunk in chunks) + "\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Duplicate"):
        BM25Retriever(source)


def test_bm25_rejects_invalid_json(tmp_path):
    source = tmp_path / "chunks.jsonl"
    source.write_text("{invalid json}\n", encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid JSON"):
        BM25Retriever(source)
