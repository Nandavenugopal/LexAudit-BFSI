from pathlib import Path
import json

from retrieval.embeddings import (
    MODEL_NAME,
    embed_documents,
    load_embedding_model,
)

from retrieval.faiss_index import (
    build_faiss_index,
    sha256_file,
)

ROOT = Path(__file__).resolve().parents[1]

CHUNKS_FILE = (
    ROOT / "data" / "regulatory" / "processed"
    / "ecfr_regulatory_chunks.jsonl"
)

INDEX_DIR = (
    ROOT / "artifacts" / "retrieval" / "indexes"
    / "m9_bge_small_v1"
)


def main():
    if not CHUNKS_FILE.exists():
        raise FileNotFoundError(CHUNKS_FILE)

    chunks = []

    with CHUNKS_FILE.open(encoding="utf-8") as file:
        for line in file:
            if line.strip():
                chunks.append(json.loads(line))

    if not chunks:
        raise RuntimeError("No regulatory chunks found.")

    ids = [chunk["chunk_id"] for chunk in chunks]

    if len(ids) != len(set(ids)):
        raise RuntimeError("Duplicate chunk IDs found.")

    texts = [chunk["content"] for chunk in chunks]

    print("=" * 65)
    print("M9 — BGE DENSE EMBEDDING AND FAISS INDEX")
    print("=" * 65)
    print("Real regulatory chunks:", len(chunks))
    print("Model:", MODEL_NAME)
    print("Device: CPU")

    print("\nLoading embedding model...")
    model = load_embedding_model()

    print("\nGenerating normalized document embeddings...")
    embeddings = embed_documents(
        texts,
        model,
        batch_size=32,
    )

    print("Embedding shape:", embeddings.shape)

    print("\nBuilding persistent FAISS index...")

    manifest = build_faiss_index(
        chunks=chunks,
        embeddings=embeddings,
        output_dir=INDEX_DIR,
        model_name=MODEL_NAME,
        source_sha256=sha256_file(CHUNKS_FILE),
    )

    print("\nM9 INDEX CREATED")
    print(json.dumps(manifest, indent=2))
    print("\nIndex directory:", INDEX_DIR)


if __name__ == "__main__":
    main()
