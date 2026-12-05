from sentence_transformers import SentenceTransformer
import numpy as np

MODEL_NAME = "BAAI/bge-small-en-v1.5"

QUERY_PREFIX = (
    "Represent this sentence for searching relevant passages: "
)


def load_embedding_model(model_name=MODEL_NAME):
    return SentenceTransformer(model_name, device="cpu")


def _validate_embeddings(embeddings):
    embeddings = np.asarray(embeddings, dtype=np.float32)

    if embeddings.ndim != 2:
        raise ValueError("Embeddings must be a 2D matrix.")

    if embeddings.shape[0] == 0:
        raise ValueError("Embedding matrix is empty.")

    if not np.isfinite(embeddings).all():
        raise ValueError("Embeddings contain NaN or infinite values.")

    return np.ascontiguousarray(embeddings)


def embed_documents(texts, model, batch_size=32):
    if not texts or any(not str(text).strip() for text in texts):
        raise ValueError("Document texts must be non-empty.")

    embeddings = model.encode(
        texts,
        batch_size=batch_size,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )

    embeddings = _validate_embeddings(embeddings)

    if embeddings.shape[0] != len(texts):
        raise ValueError("Embedding count does not match document count.")

    return embeddings


def embed_query(query, model):
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Query must be a non-empty string.")

    text = QUERY_PREFIX + query.strip()

    embedding = model.encode(
        [text],
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    )

    embedding = _validate_embeddings(embedding)

    if embedding.shape[0] != 1:
        raise ValueError("Expected exactly one query embedding.")

    return embedding
