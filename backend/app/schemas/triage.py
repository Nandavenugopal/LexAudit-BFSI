from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.complaint import ComplaintDetailResponse
from app.schemas.prediction import RiskPredictionResponse
from app.schemas.regulatory_analysis import RegulatoryAnalysisReport


class ComplaintContextSummary(BaseModel):
    complaint_id: int
    date_received: date | None
    title: str | None = None
    details: str | None = None
    product: str | None
    sub_product: str | None
    issue: str | None
    sub_issue: str | None
    company: str | None
    state: str | None
    submitted_via: str | None


class NarrativeFindings(BaseModel):
    narrative_availability: Literal[
        "available",
        "not_publicly_available",
        "available_not_in_local_sample",
        "not_in_source_snapshot",
    ]
    message: str
    source_product: str | None = None
    source_issue: str | None = None
    predicted_product: str | None = None
    predicted_issue: str | None = None
    important_keywords: list[str] = Field(default_factory=list)
    model_name: str
    model_version: str | None = None
    model_limitations: list[str] = Field(default_factory=list)


class TriageModuleStatus(BaseModel):
    status: Literal[
        "completed",
        "available",
        "not_publicly_available",
        "available_not_in_local_sample",
        "not_in_source_snapshot",
        "abstained",
        "validated",
        "failed",
        "not_applicable",
        "unavailable",
    ]
    message: str


class TriageModuleStatuses(BaseModel):
    ml: TriageModuleStatus
    narrative: TriageModuleStatus
    regulatory: TriageModuleStatus
    citations: TriageModuleStatus


class ConsolidatedAnalysisReport(RegulatoryAnalysisReport):
    model_config = ConfigDict(extra="forbid")

    workflow_status: Literal["completed", "partial"]
    complaint_summary: ComplaintContextSummary
    prediction: RiskPredictionResponse | None = None
    narrative_findings: NarrativeFindings | None = None
    module_statuses: TriageModuleStatuses
    citation_validation_status: Literal[
        "validated", "failed", "not_applicable", "unavailable"
    ]
    human_review_recommendation: str


class TriageRequest(BaseModel):
    complaint_text: str | None = Field(default=None, max_length=12000)
    operating_mode: Literal["balanced_f1", "high_recall_triage"] = "balanced_f1"


class TriageResponse(BaseModel):
    complaint: ComplaintDetailResponse
    prediction: RiskPredictionResponse | None = None
    audit_run_id: int
    provider: str
    report: ConsolidatedAnalysisReport


class TriageJobStatus(BaseModel):
    job_id: str
    complaint_id: int
    status: Literal["queued", "running", "completed", "failed"]
    stage: str
    error: str | None = None
    result: TriageResponse | None = None
