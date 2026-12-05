from typing import Literal

from pydantic import BaseModel


class NarrativeIntelligenceResponse(BaseModel):
    complaint_id: int
    source_complaint_id: str | None
    dataset_snapshot_date: str
    sample_size: int
    narrative_availability: Literal[
        "available",
        "not_publicly_available",
        "available_not_in_local_sample",
        "not_in_source_snapshot",
    ]
    message: str
    narrative: str | None
    source_product: str | None
    source_issue: str | None
    predicted_product: str | None
    predicted_issue: str | None
    important_keywords: list[str]
    model_name: str
    model_version: str | None
    summary: str | None
    model_limitations: list[str]
