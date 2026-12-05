from pathlib import Path
import hashlib
import json
import logging

try:
    import faiss
except (ImportError, OSError) as exc:  # pragma: no cover
    logging.getLogger(__name__).exception(
        "FAISS native bindings could not be loaded."
    )
    raise ImportError(
        "FAISS native bindings are required; install the project's pinned faiss-cpu dependency."
    ) from exc

import numpy as np

INDEX_VERSION = "m9_bge_small_v1"


def sha256_file(path):
    digest = hashlib.sha256()

    with Path(path).open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)

    return digest.hexdigest()


def build_faiss_index(
    chunks,
    embeddings,
    output_dir,
    model_name,
    source_sha256=None,
):
    if not chunks:
        raise ValueError("No chunks supplied.")

    embeddings = np.asarray(embeddings, dtype=np.float32)

    if embeddings.ndim != 2:
        raise ValueError("Embeddings must be a 2D matrix.")

    if embeddings.shape[0] != len(chunks):
        raise ValueError("Chunk and embedding counts differ.")

    if not np.isfinite(embeddings).all():
        raise ValueError("Embeddings contain non-finite values.")

    chunk_ids = [item["chunk_id"] for item in chunks]

    if len(chunk_ids) != len(set(chunk_ids)):
        raise ValueError("Duplicate chunk IDs detected.")

    if any(not item.get("content", "").strip() for item in chunks):
        raise ValueError("A chunk has empty content.")

    norms = np.linalg.norm(embeddings, axis=1)

    if not np.allclose(norms, 1.0, atol=1e-3):
        raise ValueError("Document embeddings must be normalized.")

    embeddings = np.ascontiguousarray(embeddings)

    dimension = embeddings.shape[1]

    index = faiss.IndexFlatIP(dimension)
    index.add(embeddings)

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    index_path = output_dir / "index.faiss"
    mapping_path = output_dir / "chunk_mapping.json"
    manifest_path = output_dir / "manifest.json"

    faiss.write_index(index, str(index_path))

    mapping = {
        "index_version": INDEX_VERSION,
        "mapping": [
            {
                "faiss_position": position,
                "chunk_id": chunk["chunk_id"],
            }
            for position, chunk in enumerate(chunks)
        ],
    }

    mapping_path.write_text(
        json.dumps(mapping, indent=2),
        encoding="utf-8",
    )

    manifest = {
        "index_version": INDEX_VERSION,
        "model_name": model_name,
        "index_type": "IndexFlatIP",
        "similarity": "cosine_similarity_on_normalized_vectors",
        "embedding_dimension": dimension,
        "document_count": len(chunks),
        "normalized_embeddings": True,
        "source_sha256": source_sha256,
        "index_file": index_path.name,
        "mapping_file": mapping_path.name,
    }

    manifest_path.write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8",
    )

    return manifest


def load_index(index_dir):
    index_dir = Path(index_dir)

    index_path = index_dir / "index.faiss"
    mapping_path = index_dir / "chunk_mapping.json"
    manifest_path = index_dir / "manifest.json"

    for path in (index_path, mapping_path, manifest_path):
        if not path.exists():
            raise FileNotFoundError(f"Missing index artifact: {path}")

    index = faiss.read_index(str(index_path))

    mapping_data = json.loads(
        mapping_path.read_text(encoding="utf-8")
    )

    manifest = json.loads(
        manifest_path.read_text(encoding="utf-8")
    )

    mapping = mapping_data["mapping"]

    if index.ntotal != len(mapping):
        raise ValueError("FAISS index and mapping counts differ.")

    if index.ntotal != manifest["document_count"]:
        raise ValueError("Index count does not match manifest.")

    positions = [item["faiss_position"] for item in mapping]

    if positions != list(range(len(mapping))):
        raise ValueError("FAISS mapping positions are invalid.")

    return index, mapping, manifest


def search_index(
    query_embedding,
    index_dir,
    chunks_path,
    top_k=5,
):
    if top_k < 1:
        raise ValueError("top_k must be at least 1.")

    index, mapping, manifest = load_index(index_dir)

    query_embedding = np.asarray(
        query_embedding,
        dtype=np.float32,
    )

    if query_embedding.ndim == 1:
        query_embedding = query_embedding.reshape(1, -1)

    if query_embedding.ndim != 2 or query_embedding.shape[0] != 1:
        raise ValueError("Expected one query vector.")

    if query_embedding.shape[1] != index.d:
        raise ValueError("Query embedding dimension mismatch.")

    if not np.isfinite(query_embedding).all():
        raise ValueError("Query contains non-finite values.")

    query_norm = np.linalg.norm(query_embedding, axis=1)

    if not np.allclose(query_norm, 1.0, atol=1e-3):
        raise ValueError("Query embedding must be normalized.")

    query_embedding = np.ascontiguousarray(query_embedding)

    k = min(top_k, index.ntotal)

    scores, positions = index.search(query_embedding, k)

    chunks = {}

    with Path(chunks_path).open(encoding="utf-8") as file:
        for line in file:
            item = json.loads(line)
            chunks[item["chunk_id"]] = item

    results = []

    for score, position in zip(scores[0], positions[0]):
        if position < 0:
            continue

        chunk_id = mapping[int(position)]["chunk_id"]

        if chunk_id not in chunks:
            raise ValueError(
                f"Retrieved chunk ID not found in source: {chunk_id}"
            )

        chunk = chunks[chunk_id]

        results.append({
            "score": float(score),
            "chunk_id": chunk_id,
            "content": chunk["content"],
            "metadata": {
                key: value
                for key, value in chunk.items()
                if key not in ("content", "chunk_id")
            },
        })

    return results
