import json
import re
from pathlib import Path

from rank_bm25 import BM25Okapi

from retrieval.embeddings import embed_query
from retrieval.faiss_index import search_index


TOKEN_PATTERN = re.compile(r"[a-z0-9]+(?:\.[a-z0-9]+)*", re.IGNORECASE)


def tokenize(text):
    """Tokenize legal text while retaining section-number tokens."""
    if not isinstance(text, str):
        return []
    return [token.lower() for token in TOKEN_PATTERN.findall(text)]


def reciprocal_rank_fusion(
    dense_results,
    keyword_results,
    top_k=5,
    rrf_k=60,
):
    """Merge ranked dense and BM25 results using reciprocal rank fusion."""
    if top_k < 1:
        raise ValueError("top_k must be at least 1.")
    if rrf_k < 1:
        raise ValueError("rrf_k must be at least 1.")

    merged = {}

    for method, results in (
        ("dense", dense_results),
        ("bm25", keyword_results),
    ):
        for rank, result in enumerate(results, start=1):
            chunk_id = result.get("chunk_id")
            if not chunk_id:
                continue

            if chunk_id not in merged:
                merged[chunk_id] = {
                    "chunk_id": chunk_id,
                    "content": result.get("content", ""),
                    "metadata": result.get("metadata", {}),
                    "rrf_score": 0.0,
                    "dense_score": None,
                    "bm25_score": None,
                    "dense_rank": None,
                    "bm25_rank": None,
                }

            item = merged[chunk_id]
            item["rrf_score"] += 1.0 / (rrf_k + rank)

            if method == "dense":
                item["dense_score"] = result.get("score")
                item["dense_rank"] = rank
            else:
                item["bm25_score"] = result.get("score")
                item["bm25_rank"] = rank

            if not item["content"]:
                item["content"] = result.get("content", "")
            if not item["metadata"]:
                item["metadata"] = result.get("metadata", {})

    ranked = sorted(
        merged.values(),
        key=lambda item: item["rrf_score"],
        reverse=True,
    )

    return ranked[:top_k]


class HybridRetriever:
    """BM25 + BGE/FAISS hybrid retrieval over verified eCFR chunks."""

    def __init__(self, chunks_path, index_dir, model):
        self.chunks_path = Path(chunks_path)
        self.index_dir = Path(index_dir)
        self.model = model

        if not self.chunks_path.is_file():
            raise FileNotFoundError(
                f"Regulatory chunks not found: {self.chunks_path}"
            )

        self.chunks = []
        with self.chunks_path.open("r", encoding="utf-8") as file:
            for line_number, line in enumerate(file, start=1):
                if not line.strip():
                    continue
                chunk = json.loads(line)
                if not chunk.get("chunk_id") or not chunk.get("content"):
                    raise ValueError(
                        f"Invalid regulatory chunk at line {line_number}."
                    )
                self.chunks.append(chunk)

        if not self.chunks:
            raise ValueError("No regulatory chunks were loaded.")

        chunk_ids = [chunk["chunk_id"] for chunk in self.chunks]
        if len(chunk_ids) != len(set(chunk_ids)):
            raise ValueError("Duplicate chunk IDs found in source data.")

        self.chunk_by_id = {
            chunk["chunk_id"]: chunk for chunk in self.chunks
        }

        corpus = [tokenize(chunk["content"]) for chunk in self.chunks]
        if not any(corpus):
            raise ValueError("Regulatory corpus contains no searchable tokens.")

        self.bm25 = BM25Okapi(corpus)

    def keyword_search(self, query, top_k=20):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Query must be a non-empty string.")
        if top_k < 1:
            raise ValueError("top_k must be at least 1.")

        query_tokens = tokenize(query)
        if not query_tokens:
            return []

        scores = self.bm25.get_scores(query_tokens)
        ranked_indices = sorted(
            range(len(scores)),
            key=lambda index: float(scores[index]),
            reverse=True,
        )

        results = []
        for index in ranked_indices:
            score = float(scores[index])
            if score <= 0:
                continue

            chunk = self.chunks[index]
            results.append({
                "chunk_id": chunk["chunk_id"],
                "content": chunk["content"],
                "metadata": {
                    key: value
                    for key, value in chunk.items()
                    if key not in ("chunk_id", "content")
                },
                "score": score,
            })

            if len(results) >= top_k:
                break

        return results

    def search(
        self,
        query,
        top_k=5,
        dense_top_k=20,
        keyword_top_k=20,
        rrf_k=60,
    ):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Query must be a non-empty string.")

        query_vector = embed_query(query, self.model)

        dense_results = search_index(
            query_vector,
            self.index_dir,
            self.chunks_path,
            top_k=dense_top_k,
        )

        keyword_results = self.keyword_search(
            query,
            top_k=keyword_top_k,
        )

        fused = reciprocal_rank_fusion(
            dense_results=dense_results,
            keyword_results=keyword_results,
            top_k=top_k,
            rrf_k=rrf_k,
        )

        for item in fused:
            source_chunk = self.chunk_by_id.get(item["chunk_id"])
            if source_chunk is None:
                raise ValueError(
                    f"Retrieved chunk missing from source: {item['chunk_id']}"
                )

            item["content"] = source_chunk["content"]
            item["metadata"] = {
                key: value
                for key, value in source_chunk.items()
                if key not in ("chunk_id", "content")
            }

        return fused
