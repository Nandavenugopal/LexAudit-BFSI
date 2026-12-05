import json
import logging
import sqlite3
from pathlib import Path
from typing import Any

import joblib
import numpy as np

from app.services.narrative_preprocessing import clean_narrative, sanitize_narrative


PROJECT_ROOT = Path(__file__).resolve().parents[3]
NARRATIVE_STORE_PATH = PROJECT_ROOT / "data" / "narrative_nlp" / "narratives.sqlite3"
NARRATIVE_MODEL_PATH = PROJECT_ROOT / "artifacts" / "narrative_nlp" / "narrative_models.joblib"
NARRATIVE_INDEX_PATH = PROJECT_ROOT / "artifacts" / "narrative_nlp" / "source_availability.npz"
NARRATIVE_METADATA_PATH = PROJECT_ROOT / "artifacts" / "narrative_nlp" / "dataset_metadata.json"
logger = logging.getLogger(__name__)

NO_PUBLIC_NARRATIVE_MESSAGE = "Complaint narrative is not publicly available for this record."


class NarrativeAssetsUnavailable(RuntimeError):
    """Raised when the independently built narrative assets are not installed."""


class NarrativeIntelligenceService:
    def __init__(
        self,
        store_path: Path = NARRATIVE_STORE_PATH,
        model_path: Path = NARRATIVE_MODEL_PATH,
        index_path: Path = NARRATIVE_INDEX_PATH,
        metadata_path: Path = NARRATIVE_METADATA_PATH,
    ) -> None:
        self.store_path = store_path
        self.model_path = model_path
        self.index_path = index_path
        self.metadata_path = metadata_path
        self._model_bundle: dict[str, Any] | None = None
        self._source_ids: np.ndarray | None = None
        self._narrative_flags: np.ndarray | None = None
        self._metadata: dict[str, Any] | None = None

    def _load_model(self) -> dict[str, Any]:
        if self._model_bundle is None:
            if not self.model_path.is_file():
                raise NarrativeAssetsUnavailable("Narrative classification model is not installed.")
            self._model_bundle = joblib.load(self.model_path)
        return self._model_bundle

    def _load_source_index(self) -> tuple[np.ndarray, np.ndarray]:
        if self._source_ids is None or self._narrative_flags is None:
            if not self.index_path.is_file():
                raise NarrativeAssetsUnavailable("Narrative source availability index is not installed.")
            with np.load(self.index_path, allow_pickle=False) as index:
                self._source_ids = index["complaint_ids"].astype(np.uint64, copy=False)
                packed_flags = index["narrative_flags"].astype(np.uint8, copy=False)
                self._narrative_flags = np.unpackbits(
                    packed_flags,
                    bitorder="little",
                    count=len(self._source_ids),
                )
            if (
                self._source_ids.ndim != 1
                or self._narrative_flags.ndim != 1
                or len(self._source_ids) != len(self._narrative_flags)
                or np.any(self._source_ids[1:] <= self._source_ids[:-1])
            ):
                self._source_ids = None
                self._narrative_flags = None
                raise NarrativeAssetsUnavailable("Narrative source availability index is invalid.")
        return self._source_ids, self._narrative_flags

    def _load_metadata(self) -> dict[str, Any]:
        if self._metadata is None:
            if not self.metadata_path.is_file():
                raise NarrativeAssetsUnavailable("Narrative dataset metadata is not installed.")
            self._metadata = json.loads(self.metadata_path.read_text(encoding="utf-8"))
        return self._metadata

    def _source_availability(self, source_complaint_id: str | None) -> bool | None:
        if not source_complaint_id or not source_complaint_id.isdigit():
            return None
        source_ids, flags = self._load_source_index()
        numeric_id = int(source_complaint_id)
        position = int(np.searchsorted(source_ids, numeric_id))
        if position >= len(source_ids) or int(source_ids[position]) != numeric_id:
            return None
        return bool(flags[position])

    def _get_sample_record(self, complaint_id: int) -> sqlite3.Row | None:
        if not self.store_path.is_file():
            raise NarrativeAssetsUnavailable("Matched narrative sample is not installed.")
        with sqlite3.connect(f"file:{self.store_path.as_posix()}?mode=ro", uri=True) as connection:
            connection.row_factory = sqlite3.Row
            return connection.execute(
                """
                SELECT source_complaint_id, product, issue, date_received, narrative
                FROM narratives
                WHERE complaint_id = ?
                """,
                (complaint_id,),
            ).fetchone()

    def analyze(
        self,
        complaint_id: int,
        source_complaint_id: str | None,
    ) -> dict[str, Any]:
        metadata = self._load_metadata()
        source_has_narrative = self._source_availability(source_complaint_id)
        base: dict[str, Any] = {
            "complaint_id": complaint_id,
            "source_complaint_id": source_complaint_id,
            "dataset_snapshot_date": metadata["snapshot_date"],
            "sample_size": metadata["sampled_nonempty_narratives"],
            "narrative": None,
            "source_product": None,
            "source_issue": None,
            "predicted_product": None,
            "predicted_issue": None,
            "important_keywords": [],
            "model_name": "TF-IDF + Logistic Regression",
            "model_version": metadata["model_version"],
            "summary": None,
            "model_limitations": metadata["model_limitations"],
        }

        if source_has_narrative is False:
            return {
                **base,
                "narrative_availability": "not_publicly_available",
                "message": NO_PUBLIC_NARRATIVE_MESSAGE,
            }
        if source_has_narrative is None:
            return {
                **base,
                "narrative_availability": "not_in_source_snapshot",
                "message": "Narrative availability is unverified: this complaint ID is outside the pinned dataset snapshot.",
            }

        record = self._get_sample_record(complaint_id)
        if record is None:
            return {
                **base,
                "narrative_availability": "available_not_in_local_sample",
                "message": "A public narrative exists in the source snapshot, but this record is outside the local analysis sample.",
            }

        narrative = sanitize_narrative(record["narrative"])
        if not narrative:
            return {
                **base,
                "narrative_availability": "not_publicly_available",
                "message": NO_PUBLIC_NARRATIVE_MESSAGE,
            }

        bundle = self._load_model()
        cleaned = clean_narrative(record["narrative"])
        vector = bundle["vectorizer"].transform([cleaned])
        models = bundle["models"]
        predicted_product = models["product"].predict(vector)[0] if "product" in models else None
        predicted_issue = models["issue"].predict(vector)[0] if "issue" in models else None
        weights = vector.getrow(0)
        top_positions = np.argsort(weights.data)[-8:][::-1]
        vocabulary = bundle["vectorizer"].get_feature_names_out()
        keywords = [
            str(vocabulary[weights.indices[position]])
            for position in top_positions
            if not str(vocabulary[weights.indices[position]]).startswith("[redacted-")
        ]

        return {
            **base,
            "narrative_availability": "available",
            "message": "Narrative was matched to the published source dataset and this complaint record.",
            "narrative": narrative,
            "source_product": record["product"],
            "source_issue": record["issue"],
            "predicted_product": str(predicted_product) if predicted_product is not None else None,
            "predicted_issue": str(predicted_issue) if predicted_issue is not None else None,
            "important_keywords": keywords,
            "model_version": bundle["model_version"],
        }

    def analyze_text(self, text: str) -> dict[str, Any]:
        sanitized = sanitize_narrative(text)
        if not sanitized:
            return {
                "narrative_availability": "not_publicly_available",
                "message": NO_PUBLIC_NARRATIVE_MESSAGE,
                "source_product": None,
                "source_issue": None,
                "predicted_product": None,
                "predicted_issue": None,
                "important_keywords": [],
                "model_name": "TF-IDF + Logistic Regression",
                "model_version": None,
                "model_limitations": ["Narrative text was empty after privacy screening."],
            }

        bundle = self._load_model()
        vector = bundle["vectorizer"].transform([clean_narrative(sanitized)])
        models = bundle["models"]
        predicted_product = models["product"].predict(vector)[0] if "product" in models else None
        predicted_issue = models["issue"].predict(vector)[0] if "issue" in models else None
        row = vector.getrow(0)
        positions = np.argsort(row.data)[-8:][::-1]
        vocabulary = bundle["vectorizer"].get_feature_names_out()
        keywords = [
            str(vocabulary[row.indices[position]])
            for position in positions
            if not str(vocabulary[row.indices[position]]).startswith("[redacted-")
        ]
        metadata = self._load_metadata()
        return {
            "narrative_availability": "available",
            "message": "Submitted narrative was classified with the existing local narrative models.",
            "source_product": None,
            "source_issue": None,
            "predicted_product": str(predicted_product) if predicted_product is not None else None,
            "predicted_issue": str(predicted_issue) if predicted_issue is not None else None,
            "important_keywords": keywords,
            "model_name": "TF-IDF + Logistic Regression",
            "model_version": bundle.get("model_version", metadata.get("model_version")),
            "model_limitations": metadata.get("model_limitations", []),
        }


narrative_intelligence_service = NarrativeIntelligenceService()
