import json
import re
from pathlib import Path

from rank_bm25 import BM25Okapi


TOKEN_PATTERN = re.compile(r"[a-z0-9]+(?:\.[a-z0-9]+)*", re.IGNORECASE)


def tokenize(text):
    """Tokenize legal text while preserving CFR section numbers."""
    if not isinstance(text, str):
        return []

    return [
        token.lower()
        for token in TOKEN_PATTERN.findall(text)
    ]


class BM25Retriever:
    """Standalone BM25 search over verified regulatory chunks."""

    def __init__(self, chunks_path):
        self.chunks_path = Path(chunks_path)

        if not self.chunks_path.is_file():
            raise FileNotFoundError(
                f"Regulatory chunks not found: {self.chunks_path}"
            )

        self.chunks = []

        with self.chunks_path.open("r", encoding="utf-8") as file:
            for line_number, line in enumerate(file, start=1):
                if not line.strip():
                    continue

                try:
                    chunk = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"Invalid JSON at line {line_number}"
                    ) from exc

                if (
                    not isinstance(chunk, dict)
                    or not chunk.get("chunk_id")
                    or not isinstance(chunk.get("content"), str)
                    or not chunk["content"].strip()
                ):
                    raise ValueError(
                        f"Invalid regulatory chunk at line {line_number}"
                    )

                self.chunks.append(chunk)

        if not self.chunks:
            raise ValueError("No regulatory chunks were loaded.")

        chunk_ids = [chunk["chunk_id"] for chunk in self.chunks]

        if len(chunk_ids) != len(set(chunk_ids)):
            raise ValueError("Duplicate chunk IDs found.")

        self.corpus = [
            tokenize(chunk["content"])
            for chunk in self.chunks
        ]

        if not any(self.corpus):
            raise ValueError("Corpus contains no searchable tokens.")

        self.bm25 = BM25Okapi(self.corpus)

    def search(self, query, top_k=10):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Query must be a non-empty string.")

        if not isinstance(top_k, int) or isinstance(top_k, bool) or top_k < 1:
            raise ValueError("top_k must be a positive integer.")

        query_tokens = tokenize(query)

        if not query_tokens:
            return []

        scores = self.bm25.get_scores(query_tokens)

        ranked_indices = sorted(
            range(len(scores)),
            key=lambda index: (-float(scores[index]), index),
        )

        results = []

        for index in ranked_indices:
            score = float(scores[index])

            # BM25 scores can be zero or negative for common terms.
            # Keep matching documents; do not discard them based on score.
            if not set(query_tokens).intersection(self.corpus[index]):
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
