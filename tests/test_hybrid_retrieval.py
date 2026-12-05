from retrieval.hybrid import (
    HybridRetriever,
    reciprocal_rank_fusion,
    tokenize,
)


def result(chunk_id, score=0.8):
    return {
        "chunk_id": chunk_id,
        "content": f"Legal content for {chunk_id}",
        "metadata": {"cfr_citation": "12 CFR 1005.7"},
        "score": score,
    }


def test_tokenizer_preserves_cfr_section_numbers():
    tokens = tokenize("See 12 CFR 1005.7 and § 1005.6.")
    assert "1005.7" in tokens
    assert "1005.6" in tokens
    assert "cfr" in tokens


def test_rrf_combines_dense_and_keyword_results():
    dense = [result("A"), result("B")]
    keyword = [result("B"), result("C")]

    fused = reciprocal_rank_fusion(dense, keyword, top_k=3)

    assert fused[0]["chunk_id"] == "B"
    assert fused[0]["dense_rank"] == 2
    assert fused[0]["bm25_rank"] == 1
    assert len(fused) == 3


def test_rrf_removes_duplicate_chunk_ids():
    dense = [result("A"), result("B")]
    keyword = [result("A"), result("C")]

    fused = reciprocal_rank_fusion(dense, keyword, top_k=5)

    ids = [item["chunk_id"] for item in fused]
    assert len(ids) == len(set(ids))
    assert set(ids) == {"A", "B", "C"}


def test_rrf_preserves_metadata():
    fused = reciprocal_rank_fusion(
        [result("A")],
        [],
        top_k=1,
    )

    assert fused[0]["metadata"]["cfr_citation"] == "12 CFR 1005.7"


def test_rrf_rejects_invalid_top_k():
    try:
        reciprocal_rank_fusion([], [], top_k=0)
    except ValueError:
        return
    raise AssertionError("Expected ValueError for top_k=0")


def test_hybrid_retriever_rejects_missing_chunks():
    try:
        HybridRetriever(
            chunks_path="missing_regulatory_chunks.jsonl",
            index_dir="missing_index",
            model=object(),
        )
    except FileNotFoundError:
        return
    raise AssertionError("Expected FileNotFoundError")


def test_rrf_retains_dense_and_keyword_scores():
    fused = reciprocal_rank_fusion(
        [result("A", 0.91)],
        [result("A", 4.25)],
        top_k=1,
    )

    assert fused[0]["dense_score"] == 0.91
    assert fused[0]["bm25_score"] == 4.25
    assert fused[0]["rrf_score"] > 0
