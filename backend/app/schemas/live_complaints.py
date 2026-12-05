from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.triage import ConsolidatedAnalysisReport


class LiveComplaintCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=240)
    details: str = Field(min_length=5, max_length=12000)
    narrative: str | None = Field(default=None, max_length=12000)
    product: str | None = Field(default=None, max_length=255)
    issue: str | None = Field(default=None, max_length=500)
    company: str | None = Field(default=None, max_length=500)
    state: str | None = Field(default=None, max_length=20)
    organization_id: int | None = Field(default=None, ge=1)

    @field_validator("title", "details", "narrative", "product", "issue", "company", "state")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class LiveComplaintListItem(BaseModel):
    id: int
    title: str
    product: str | None
    issue: str | None
    company: str | None
    state: str | None
    submitted_at: datetime
    organization_name: str | None = None
    analysis_status: str | None = None


class LiveComplaintResponse(LiveComplaintListItem):
    details: str
    narrative: str | None = None
    is_owner: bool
    analysis_job_id: str | None = None


class LiveComplaintSearchResult(BaseModel):
    items: list[LiveComplaintListItem]
    total: int
    skip: int
    limit: int


class OperationalStats(BaseModel):
    total_submitted_complaints: int
    pending_reviews: int
    high_risk_complaints: int
    completed_analyses: int
    monthly_trends: list[dict[str, int | str]]
    recent_activity: list[LiveComplaintListItem]


class HistoricalAnalytics(BaseModel):
    data_label: str
    total_records: int
    total_is_exact: bool
    min_date: str | None = None
    max_date: str | None = None
    top_products: list[dict[str, int | str]]
    top_issues: list[dict[str, int | str]]
    yearly_counts: list[dict[str, int | str]]


class LiveAnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operating_mode: Literal["balanced_f1", "high_recall_triage"] = "balanced_f1"


class LiveAnalysisResponse(BaseModel):
    id: int
    complaint_id: int
    status: str
    workflow_status: str
    provider: str | None = None
    created_at: datetime
    report: ConsolidatedAnalysisReport


class LiveAnalysisJobStatus(BaseModel):
    job_id: str
    complaint_id: int
    status: Literal["queued", "running", "completed", "failed"]
    stage: str
    error: str | None = None
    result: LiveAnalysisResponse | None = None
