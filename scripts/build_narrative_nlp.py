import argparse
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

import duckdb
import joblib
import numpy as np
from huggingface_hub import hf_hub_download
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    precision_recall_fscore_support,
)


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.db.session import SessionLocal  # noqa: E402
from app.models.entities import Complaint  # noqa: E402
from app.services.narrative_preprocessing import (  # noqa: E402
    clean_narrative,
    sanitize_narrative,
)


DATASET_REPO = "vivekkopthsd/cfpb-consumer-complaints"
DATASET_REVISION = "280afed1c919ffc14802e0771b895da323b86a48"
DATASET_FILE_SHA256 = "6e0a76bea4a9f5481aba4f895e5fa8f9a55df0751969971035637954c0a8067d"
SNAPSHOT_DATE = "2026-08-11"
SOURCE_URL = f"https://huggingface.co/datasets/{DATASET_REPO}/resolve/{DATASET_REVISION}/complaints.parquet"
NARRATIVE_STORE_PATH = ROOT / "data" / "narrative_nlp" / "narratives.sqlite3"
ARTIFACT_DIR = ROOT / "artifacts" / "narrative_nlp"
MODEL_PATH = ARTIFACT_DIR / "narrative_models.joblib"
INDEX_PATH = ARTIFACT_DIR / "source_availability.npz"
METADATA_PATH = ARTIFACT_DIR / "dataset_metadata.json"
EVALUATION_PATH = ARTIFACT_DIR / "evaluation.json"

MODEL_LIMITATIONS = [
    "Narrative presence is self-selected and is not representative of all CFPB complaints.",
    "The source mirror is an August 2026 snapshot and may not include newer or amended records.",
    "Predictions classify historical CFPB product and issue labels; they do not detect fraud or legal violations.",
    "Scores are not calibrated probabilities; predictions require human review.",
    "Automated screening masks common direct identifiers but may miss personal information in source narratives.",
    "The temporal holdout evaluates one historical snapshot and does not establish future performance.",
]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _download_dataset() -> Path:
    return Path(
        hf_hub_download(
            repo_id=DATASET_REPO,
            filename="complaints.parquet",
            revision=DATASET_REVISION,
            repo_type="dataset",
        )
    )


def _source_counts(connection: duckdb.DuckDBPyConnection, parquet_path: Path) -> dict[str, Any]:
    row = connection.execute(
        """
        SELECT
            COUNT(*) AS row_count,
            COUNT(*) FILTER (
                WHERE narrative IS NOT NULL AND LENGTH(TRIM(narrative)) > 0
            ) AS nonempty_narratives,
            COUNT(*) FILTER (
                WHERE narrative IS NULL OR LENGTH(TRIM(narrative)) = 0
            ) AS empty_narratives,
            COUNT(DISTINCT complaint_id) AS unique_complaint_ids,
            COUNT(*) - COUNT(DISTINCT complaint_id) AS duplicate_id_rows,
            COUNT(*) FILTER (
                WHERE complaint_id IS NULL OR TRY_CAST(TRIM(complaint_id) AS UBIGINT) IS NULL
            ) AS invalid_complaint_ids,
            COUNT(*) FILTER (WHERE date_received IS NULL) AS missing_dates,
            CAST(MIN(date_received) AS VARCHAR) AS min_date,
            CAST(MAX(date_received) AS VARCHAR) AS max_date
        FROM read_parquet(?)
        """,
        [str(parquet_path)],
    ).fetchone()
    columns = [
        "row_count",
        "nonempty_narratives",
        "empty_narratives",
        "unique_complaint_ids",
        "duplicate_id_rows",
        "invalid_complaint_ids",
        "missing_dates",
        "min_date",
        "max_date",
    ]
    return dict(zip(columns, row, strict=True))


def _write_availability_index(
    connection: duckdb.DuckDBPyConnection,
    parquet_path: Path,
    output_path: Path,
    expected_count: int,
) -> int:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="narrative-index-", dir=output_path.parent) as temp_dir:
        temp_path = Path(temp_dir)
        raw_ids_path = temp_path / "ids.bin"
        raw_flags_path = temp_path / "flags.bin"
        count = 0
        query = """
            SELECT
                TRY_CAST(TRIM(complaint_id) AS UBIGINT) AS complaint_id,
                BOOL_OR(narrative IS NOT NULL AND LENGTH(TRIM(narrative)) > 0) AS has_narrative
            FROM read_parquet(?)
            WHERE complaint_id IS NOT NULL
              AND TRY_CAST(TRIM(complaint_id) AS UBIGINT) IS NOT NULL
            GROUP BY TRY_CAST(TRIM(complaint_id) AS UBIGINT)
            ORDER BY complaint_id
        """
        with raw_ids_path.open("wb") as ids_file, raw_flags_path.open("wb") as flags_file:
            result = connection.execute(query, [str(parquet_path)])
            while True:
                batch = result.fetchmany(500_000)
                if not batch:
                    break
                ids = np.fromiter((row[0] for row in batch), dtype="<u8", count=len(batch))
                flags = np.fromiter((row[1] for row in batch), dtype=np.uint8, count=len(batch))
                ids.tofile(ids_file)
                flags.tofile(flags_file)
                count += len(ids)

        if count != expected_count:
            raise RuntimeError(
                f"Availability index count mismatch: expected {expected_count}, wrote {count}."
            )

        ids = np.memmap(raw_ids_path, mode="r", dtype="<u8", shape=(count,))
        flags = np.memmap(raw_flags_path, mode="r", dtype=np.uint8, shape=(count,))
        packed_flags = np.packbits(flags, bitorder="little")
        temp_index_path = temp_path / "source_availability.npz"
        try:
            np.savez_compressed(
                temp_index_path,
                complaint_ids=ids,
                narrative_flags=packed_flags,
            )
        finally:
            ids._mmap.close()
            flags._mmap.close()
        os.replace(temp_index_path, output_path)
    return count


def _sample_records(
    connection: duckdb.DuckDBPyConnection,
    parquet_path: Path,
    sample_size: int,
    seed: int,
) -> list[dict[str, Any]]:
    candidate_limit = min(sample_size * 2, 100_000)
    rows = connection.execute(
        """
        SELECT complaint_id, date_received, product, issue, narrative
        FROM read_parquet(?)
        WHERE narrative IS NOT NULL
          AND LENGTH(TRIM(narrative)) > 0
          AND TRY_CAST(TRIM(complaint_id) AS UBIGINT) IS NOT NULL
        ORDER BY HASH(complaint_id || ?)
        LIMIT ?
        """,
        [str(parquet_path), f":{seed}", candidate_limit],
    ).fetchall()

    records: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for source_id, received, product, issue, narrative in rows:
        source_id = str(source_id).strip()
        if not source_id or source_id in seen_ids:
            continue
        seen_ids.add(source_id)
        records.append({
            "source_complaint_id": source_id,
            "date_received": received.date().isoformat() if received else None,
            "product": str(product).strip() if product is not None else "",
            "issue": str(issue).strip() if issue is not None else "",
            "narrative": str(narrative),
        })
        if len(records) >= sample_size:
            break
    if len(records) < min(10_000, sample_size):
        raise RuntimeError(
            f"Only {len(records)} unique narratives were selected; at least "
            f"{min(10_000, sample_size)} are required for this baseline."
        )
    return records


def _match_database(records: list[dict[str, Any]]) -> dict[str, int]:
    matched: dict[str, int] = {}
    session = SessionLocal()
    try:
        source_ids = [record["source_complaint_id"] for record in records]
        for offset in range(0, len(source_ids), 500):
            batch = source_ids[offset:offset + 500]
            rows = (
                session.query(Complaint.id, Complaint.external_id)
                .filter(Complaint.external_id.in_(batch))
                .all()
            )
            matched.update({external_id: int(complaint_id) for complaint_id, external_id in rows})
    except Exception as exc:
        session.rollback()
        raise RuntimeError(
            "Could not read the existing complaint database for sample matching; "
            "check that the configured database is running."
        ) from exc
    finally:
        session.close()
    return matched


def _unique_training_rows(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    unique: list[dict[str, Any]] = []
    seen_text: dict[str, dict[str, Any]] = {}
    conflicting_texts: set[str] = set()
    counts = Counter()
    for record in records:
        text = clean_narrative(record["narrative"])
        if not text:
            counts["empty_after_cleaning"] += 1
            continue
        key = text
        previous = seen_text.get(key)
        if previous is None and key not in conflicting_texts:
            prepared = {**record, "cleaned_narrative": text}
            seen_text[key] = prepared
            unique.append(prepared)
        elif previous is not None and (
            previous["product"] != record["product"] or previous["issue"] != record["issue"]
        ):
            unique.remove(previous)
            seen_text.pop(key, None)
            conflicting_texts.add(key)
            counts["conflicting_duplicate_texts"] += 1
        else:
            counts["duplicate_text_rows"] += 1
    return unique, dict(counts)


def _temporal_split(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    ordered = sorted(
        records,
        key=lambda item: (item["date_received"] or "", item["source_complaint_id"]),
    )
    if len(ordered) < 100:
        raise RuntimeError("Too few unique narratives remain after duplicate handling.")
    train_end = int(len(ordered) * 0.70)
    validation_end = int(len(ordered) * 0.85)
    if train_end < 2 or validation_end <= train_end or validation_end >= len(ordered):
        raise RuntimeError("Could not create non-empty chronological train/validation/test splits.")
    return ordered[:train_end], ordered[train_end:validation_end], ordered[validation_end:]


def _evaluate(
    model: LogisticRegression,
    matrix: Any,
    records: list[dict[str, Any]],
    target: str,
) -> dict[str, Any]:
    labels = [str(label) for label in model.classes_]
    relevant_positions = [
        position for position, record in enumerate(records)
        if record[target] in labels
    ]
    unseen = len(records) - len(relevant_positions)
    if not relevant_positions:
        return {
            "total_rows": len(records),
            "scored_rows": 0,
            "label_coverage": 0.0,
            "unseen_label_rows": unseen,
            "precision_macro": None,
            "recall_macro": None,
            "f1_macro": None,
            "f1_weighted": None,
            "accuracy": None,
            "labels": labels,
            "confusion_matrix": [],
        }

    truth = [records[position][target] for position in relevant_positions]
    predictions = model.predict(matrix[relevant_positions])
    precision_macro, recall_macro, f1_macro, _ = precision_recall_fscore_support(
        truth, predictions, labels=labels, average="macro", zero_division=0
    )
    _, _, f1_weighted, _ = precision_recall_fscore_support(
        truth, predictions, labels=labels, average="weighted", zero_division=0
    )
    return {
        "total_rows": len(records),
        "scored_rows": len(relevant_positions),
        "label_coverage": len(relevant_positions) / len(records) if records else 0.0,
        "unseen_label_rows": unseen,
        "precision_macro": float(precision_macro),
        "recall_macro": float(recall_macro),
        "f1_macro": float(f1_macro),
        "f1_weighted": float(f1_weighted),
        "accuracy": float(accuracy_score(truth, predictions)),
        "labels": labels,
        "confusion_matrix": confusion_matrix(truth, predictions, labels=labels).tolist(),
    }


def _train_models(
    records: list[dict[str, Any]],
    seed: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    train, validation, test = _temporal_split(records)
    vectorizer = TfidfVectorizer(
        lowercase=False,
        ngram_range=(1, 2),
        min_df=2,
        max_features=50_000,
        sublinear_tf=True,
        token_pattern=r"(?u)\b[\w'-]{2,}\b",
    )
    train_matrix = vectorizer.fit_transform([row["cleaned_narrative"] for row in train])
    validation_matrix = vectorizer.transform([row["cleaned_narrative"] for row in validation])
    test_matrix = vectorizer.transform([row["cleaned_narrative"] for row in test])
    models: dict[str, LogisticRegression] = {}
    metrics: dict[str, Any] = {
        "split": {
            "strategy": "chronological 70% train / 15% validation / 15% test",
            "train_rows": len(train),
            "validation_rows": len(validation),
            "test_rows": len(test),
            "train_date_end": train[-1]["date_received"],
            "validation_date_start": validation[0]["date_received"],
            "validation_date_end": validation[-1]["date_received"],
            "test_date_start": test[0]["date_received"],
            "test_date_end": test[-1]["date_received"],
            "unique_text_rows": len(records),
        },
        "classifier": {
            "type": "LogisticRegression",
            "solver": "lbfgs",
            "class_weight": "balanced",
            "max_iter": 300,
        },
        "targets": {},
        "vectorizer": {
            "type": "TfidfVectorizer",
            "ngram_range": [1, 2],
            "min_df": 2,
            "max_features": 50_000,
            "vocabulary_size": len(vectorizer.vocabulary_),
        },
    }

    for target in ("product", "issue"):
        counts = Counter(row[target] for row in train if row[target])
        supported_labels = {label for label, count in counts.items() if count >= 5}
        train_indices = [
            index for index, row in enumerate(train)
            if row[target] and row[target] in supported_labels
        ]
        y_train = [train[index][target] for index in train_indices]
        if len(set(y_train)) < 2:
            metrics["targets"][target] = {
                "status": "unavailable",
                "reason": "Fewer than two sufficiently represented training labels.",
            }
            continue

        classifier = LogisticRegression(
            class_weight="balanced",
            max_iter=300,
            random_state=seed,
            solver="lbfgs",
            tol=1e-3,
        )
        classifier.fit(train_matrix[train_indices], y_train)
        models[target] = classifier
        metrics["targets"][target] = {
            "status": "trained",
            "training_rows": len(train_indices),
            "excluded_training_rows": len(train) - len(train_indices),
            "class_count": len(classifier.classes_),
            "minimum_training_class_count": min(counts[label] for label in classifier.classes_),
            "validation": _evaluate(classifier, validation_matrix, validation, target),
            "test": _evaluate(classifier, test_matrix, test, target),
        }

    if not models:
        raise RuntimeError("Neither product nor issue labels had enough training examples.")
    return {
        "model_version": "narrative-tfidf-logistic-v1",
        "vectorizer": vectorizer,
        "models": models,
        "metrics": metrics,
    }, metrics


def _write_sample_store(
    records: list[dict[str, Any]],
    matched_ids: dict[str, int],
    output_path: Path,
) -> int:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_name(output_path.name + ".tmp")
    if temporary_path.exists():
        temporary_path.unlink()
    connection = sqlite3.connect(temporary_path)
    try:
        connection.execute("PRAGMA journal_mode=DELETE")
        connection.execute("PRAGMA synchronous=FULL")
        connection.execute(
            """
            CREATE TABLE narratives (
                complaint_id INTEGER PRIMARY KEY,
                source_complaint_id TEXT NOT NULL UNIQUE,
                product TEXT NOT NULL,
                issue TEXT NOT NULL,
                date_received TEXT,
                narrative TEXT NOT NULL
            )
            """
        )
        rows = [
            (
                matched_ids[record["source_complaint_id"]],
                record["source_complaint_id"],
                record["product"],
                record["issue"],
                record["date_received"],
                sanitize_narrative(record["narrative"]),
            )
            for record in records
            if record["source_complaint_id"] in matched_ids
        ]
        connection.executemany(
            """
            INSERT INTO narratives
                (complaint_id, source_complaint_id, product, issue, date_received, narrative)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        connection.execute(
            "CREATE INDEX ix_narratives_source_complaint_id ON narratives(source_complaint_id)"
        )
        connection.commit()
        count = connection.execute("SELECT COUNT(*) FROM narratives").fetchone()[0]
    except Exception:
        connection.rollback()
        connection.close()
        if temporary_path.exists():
            temporary_path.unlink()
        raise
    else:
        connection.close()
    os.replace(temporary_path, output_path)
    return int(count)


def build(sample_size: int, seed: int, parquet_path: Path | None = None) -> dict[str, Any]:
    if sample_size < 10_000 or sample_size > 20_000:
        raise ValueError("Sample size must be between 10,000 and 20,000 non-empty narratives.")
    targets = [NARRATIVE_STORE_PATH, MODEL_PATH, INDEX_PATH, METADATA_PATH, EVALUATION_PATH]
    existing = [str(path) for path in targets if path.exists()]
    if existing:
        raise FileExistsError(
            "Narrative outputs already exist; refusing to overwrite: " + ", ".join(existing)
        )

    source_path = parquet_path or _download_dataset()
    if not source_path.is_file():
        raise FileNotFoundError(f"Dataset Parquet file not found: {source_path}")
    actual_sha256 = _sha256(source_path)
    if actual_sha256 != DATASET_FILE_SHA256:
        raise ValueError("The Parquet SHA-256 does not match the pinned Hugging Face dataset snapshot.")

    connection = duckdb.connect()
    connection.execute("SET memory_limit='4GB'")
    connection.execute("SET threads=4")
    try:
        source = _source_counts(connection, source_path)
        sample = _sample_records(connection, source_path, sample_size, seed)
        source_unique_ids = int(source["unique_complaint_ids"])
    finally:
        connection.close()

    matched_ids = _match_database(sample)
    unique_training_records, duplicate_counts = _unique_training_rows(sample)
    bundle, evaluation = _train_models(unique_training_records, seed)
    with tempfile.TemporaryDirectory(prefix="narrative-nlp-build-", dir=ROOT) as temp_dir:
        staging = Path(temp_dir)
        staged_store = staging / "narratives.sqlite3"
        staged_model = staging / "narrative_models.joblib"
        staged_index = staging / "source_availability.npz"
        staged_metadata = staging / "dataset_metadata.json"
        staged_evaluation = staging / "evaluation.json"
        matched_count = _write_sample_store(sample, matched_ids, staged_store)
        connection = duckdb.connect()
        connection.execute("SET memory_limit='4GB'")
        connection.execute("SET threads=4")
        try:
            index_count = _write_availability_index(
                connection,
                source_path,
                staged_index,
                expected_count=source_unique_ids,
            )
        finally:
            connection.close()

        metadata = {
            "dataset_name": DATASET_REPO,
            "dataset_revision": DATASET_REVISION,
            "dataset_snapshot_date": SNAPSHOT_DATE,
            "snapshot_date": SNAPSHOT_DATE,
            "source_file": "complaints.parquet",
            "source_url": SOURCE_URL,
            "source_sha256": actual_sha256,
            "source_rows": int(source["row_count"]),
            "nonempty_narratives": int(source["nonempty_narratives"]),
            "empty_narratives": int(source["empty_narratives"]),
            "unique_complaint_ids": source_unique_ids,
            "duplicate_id_rows": int(source["duplicate_id_rows"]),
            "invalid_complaint_ids": int(source["invalid_complaint_ids"]),
            "missing_dates": int(source["missing_dates"]),
            "min_date": source["min_date"],
            "max_date": source["max_date"],
            "sample_seed": seed,
            "sample_selection": "Deterministic DuckDB hash-ranked sample of unique, non-empty narrative rows.",
            "sampled_nonempty_narratives": len(sample),
            "matched_narratives": matched_count,
            "unmatched_sample_narratives": len(sample) - matched_count,
            "database_match_rate": matched_count / len(sample),
            "availability_index_unique_ids": index_count,
            "model_training_unique_narratives": len(unique_training_records),
            "duplicate_handling": duplicate_counts,
            "model_version": bundle["model_version"],
            "model_limitations": MODEL_LIMITATIONS,
            "database_mutations": 0,
        }

        joblib.dump(bundle, staged_model, compress=3)
        staged_metadata.write_text(
            json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        staged_evaluation.write_text(
            json.dumps(evaluation, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

        NARRATIVE_STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
        ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
        staged_outputs = (
            (staged_store, NARRATIVE_STORE_PATH),
            (staged_model, MODEL_PATH),
            (staged_index, INDEX_PATH),
            (staged_metadata, METADATA_PATH),
            (staged_evaluation, EVALUATION_PATH),
        )
        for staged_path, target_path in staged_outputs:
            os.replace(staged_path, target_path)

    return {
        "dataset_rows": metadata["source_rows"],
        "nonempty_narratives": metadata["nonempty_narratives"],
        "sampled_nonempty_narratives": metadata["sampled_nonempty_narratives"],
        "matched_narratives": metadata["matched_narratives"],
        "database_match_rate": metadata["database_match_rate"],
        "model_training_unique_narratives": metadata["model_training_unique_narratives"],
        "targets": {
            name: details.get("status", "trained")
            for name, details in evaluation["targets"].items()
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build the separate, sampled CFPB complaint narrative classifiers."
    )
    parser.add_argument("--sample-size", type=int, default=20_000)
    parser.add_argument("--seed", type=int, default=20261129)
    parser.add_argument("--parquet", type=Path, help="Use a previously downloaded pinned Parquet file.")
    args = parser.parse_args()
    try:
        result = build(args.sample_size, args.seed, args.parquet)
    except Exception as exc:
        raise SystemExit(f"Narrative NLP build failed: {exc}") from None
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
