from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class RegulatoryAnalysisRequest(BaseModel):
    complaint_id: int | None = None
    complaint_text: str | None = Field(default=None, max_length=12000)
    product: str | None = Field(default=None, max_length=255)
    issue: str | None = Field(default=None, max_length=1000)
    sub_product: str | None = Field(default=None, max_length=255)
    sub_issue: str | None = Field(default=None, max_length=1000)
    company: str | None = Field(default=None, max_length=500)
    state: str | None = Field(default=None, max_length=20)
    ml_prediction: dict | None = None

    @model_validator(mode="after")
    def require_complaint_context(self):
        fields = (
            self.complaint_text,
            self.product,
            self.issue,
            self.sub_product,
            self.sub_issue,
        )
        if not any(value and value.strip() for value in fields):
            raise ValueError(
                "Provide at least one complaint text, product, or issue field."
            )
        return self


class RegulatorySearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=12000)
    top_k: int = Field(default=5, ge=1, le=20)

    @field_validator("query")
    @classmethod
    def require_nonempty_query(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Query must not be empty.")
        return value


class RegulatoryEvidence(BaseModel):
    document: str
    section: str
    citation_id: str
    relevance: str
    evidence_quote: str
    source_url: str | None = None
    snapshot_date: str | None = None
    effective_date: str | None = None
    amendment_date: str | None = None
    issue_date: str | None = None


class RegulatorySearchEvidence(BaseModel):
    chunk_id: str
    document: str | None = None
    section: str | None = None
    content: str
    source_url: str
    snapshot_date: str | None = None
    effective_date: str | None = None


class RegulatorySearchResponse(BaseModel):
    mode: Literal["retrieval_only"] = "retrieval_only"
    query: str
    disclaimer: str
    llm_analysis_performed: Literal[False] = False
    human_review_required: Literal[True] = True
    results: list[RegulatorySearchEvidence] = Field(default_factory=list)


class AnalysisProviderStatus(BaseModel):
    provider: str
    model: str
    available: bool
    status: Literal["available", "unavailable", "unconfigured"]
    message: str


class RegulatoryAnalysisReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    analysis_status: Literal["completed", "abstained"]
    relevant_regulations: list[RegulatoryEvidence] = Field(default_factory=list)
    observations: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    human_review_required: bool = True
    human_review_questions: list[str] = Field(default_factory=list)
    abstention_reason: str | None = None


class RegulatoryAnalysisJobStatus(BaseModel):
    job_id: str
    status: Literal["queued", "running", "completed", "failed"]
    stage: str
    error: str | None = None
    audit_run_id: int | None = None
    report: RegulatoryAnalysisReport | None = None