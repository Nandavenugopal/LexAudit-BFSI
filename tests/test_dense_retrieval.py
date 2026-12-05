import builtins
import importlib
import json

import numpy as np
import pytest

from retrieval import faiss_index as faiss_index_module
from retrieval.embeddings import (
    embed_documents,
    embed_query,
)

from retrieval.faiss_index import (
    build_faiss_index,
    load_index,
    search_index,
)


def test_missing_faiss_binary_fails_explicitly(monkeypatch):
    original_import = builtins.__import__

    def import_without_faiss(name, *args, **kwargs):
        if name == "faiss":
            raise ModuleNotFoundError("No module named 'faiss'")
        return original_import(name, *args, **kwargs)

    try:
        with monkeypatch.context() as context:
            context.setattr(builtins, "__import__", import_without_faiss)
            with pytest.raises(ImportError, match="FAISS native bindings are required"):
                importlib.reload(faiss_index_module)
    finally:
        importlib.reload(faiss_index_module)


class FakeModel:
    def encode(
        self,
        texts,
        batch_size=32,
        show_progress_bar=False,
        convert_to_numpy=True,
        normalize_embeddings=True,
    ):
        vectors = []

        for text in texts:
            if "payment" in text.lower():
                vectors.append([1.0, 0.0, 0.0])
            elif "credit" in text.lower():
                vectors.append([0.0, 1.0, 0.0])
            else:
                vectors.append([0.0, 0.0, 1.0])

        values = np.asarray(vectors, dtype=np.float32)

        if normalize_embeddings:
            norms = np.linalg.norm(values, axis=1, keepdims=True)
            values = values / norms

        return values


def test_document_and_query_embeddings_are_normalized():
    model = FakeModel()

    documents = embed_documents(
        ["payment transfer", "credit reporting"],
        model,
    )

    query = embed_query("payment issue", model)

    assert documents.shape == (2, 3)
    assert query.shape == (1, 3)
    assert np.allclose(np.linalg.norm(documents, axis=1), 1.0)
    assert np.allclose(np.linalg.norm(query, axis=1), 1.0)


def test_faiss_build_and_real_chunk_mapping(tmp_path):
    chunks = [
        {
            "chunk_id": "chunk-payment",
            "content": "Payment transfer requirements.",
            "cfr_citation": "12 CFR 1005.11",
            "part_number": "1005",
        },
        {
            "chunk_id": "chunk-credit",
            "content": "Credit reporting requirements.",
            "cfr_citation": "12 CFR 1022.1",
            "part_number": "1022",
        },
    ]

    embeddings = np.asarray(
        [[1, 0, 0], [0, 1, 0]],
        dtype=np.float32,
    )

    source = tmp_path / "chunks.jsonl"

    source.write_text(
        "\n".join(json.dumps(item) for item in chunks) + "\n",
        encoding="utf-8",
    )

    index_dir = tmp_path / "index"

    manifest = build_faiss_index(
        chunks,
        embeddings,
        index_dir,
        "test-model",
        "test-source-hash",
    )

    assert manifest["document_count"] == 2
    assert manifest["embedding_dimension"] == 3

    index, mapping, loaded_manifest = load_index(index_dir)

    assert index.ntotal == 2
    assert len(mapping) == 2
    assert loaded_manifest["index_version"] == "m9_bge_small_v1"

    results = search_index(
        np.asarray([[1, 0, 0]], dtype=np.float32),
        index_dir,
        source,
        top_k=2,
    )

    assert len(results) == 2
    assert results[0]["chunk_id"] == "chunk-payment"
    assert results[0]["content"] == "Payment transfer requirements."
    assert results[0]["metadata"]["cfr_citation"] == "12 CFR 1005.11"


def test_duplicate_chunk_ids_rejected(tmp_path):
    chunks = [
        {"chunk_id": "same", "content": "First"},
        {"chunk_id": "same", "content": "Second"},
    ]

    embeddings = np.asarray(
        [[1, 0], [0, 1]],
        dtype=np.float32,
    )

    with pytest.raises(ValueError, match="Duplicate"):
        build_faiss_index(
            chunks,
            embeddings,
            tmp_path / "index",
            "test-model",
        )


def test_non_normalized_vectors_rejected(tmp_path):
    chunks = [
        {"chunk_id": "one", "content": "Example"}
    ]

    embeddings = np.asarray([[2, 0]], dtype=np.float32)

    with pytest.raises(ValueError, match="normalized"):
        build_faiss_index(
            chunks,
            embeddings,
            tmp_path / "index",
            "test-model",
        )


def test_unknown_chunk_mapping_rejected(tmp_path):
    chunks = [
        {"chunk_id": "chunk-one", "content": "Actual source"}
    ]

    embeddings = np.asarray([[1, 0]], dtype=np.float32)

    index_dir = tmp_path / "index"

    build_faiss_index(
        chunks,
        embeddings,
        index_dir,
        "test-model",
    )

    source = tmp_path / "wrong.jsonl"
    source.write_text(
        json.dumps({
            "chunk_id": "different-id",
            "content": "Different source",
        }) + "\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="not found"):
        search_index(
            np.asarray([[1, 0]], dtype=np.float32),
            index_dir,
            source,
        )
