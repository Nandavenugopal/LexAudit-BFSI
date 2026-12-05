from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RiskPredictionRequest(BaseModel):
    complaint_id: int | None = None
    date_received: date
    product: str | None = Field(default=None, max_length=255)
    sub_product: str | None = Field(default=None, max_length=255)
    issue: str | None = Field(default=None, max_length=500)
    sub_issue: str | None = Field(default=None, max_length=500)
    company: str | None = Field(default=None, max_length=500)
    state: str | None = Field(default=None, max_length=20)
    submitted_via: str | None = Field(default=None, max_length=100)
    operating_mode: Literal["balanced_f1", "high_recall_triage"] = "balanced_f1"

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def require_complaint_metadata(self):
        values = (
            self.product,
            self.sub_product,
            self.issue,
            self.sub_issue,
            self.company,
            self.state,
            self.submitted_via,
        )
        if not any(value and value.strip() for value in values):
            raise ValueError("At least one complaint metadata field is required.")
        return self


class ShapFactor(BaseModel):
    feature: str
    value: str
    shap_value: float
    direction: Literal["increases_risk", "decreases_risk"]


class RiskPredictionResponse(BaseModel):
    analysis_id: int | None = None
    model_name: str
    model_version: str
    target: str
    score_label: str
    untimely_response_score: float = Field(ge=0, le=1)
    predicted_outcome: str
    threshold: float = Field(ge=0, le=1)
    operating_mode: str = "balanced_f1"
    calibration_applied: bool
    explanation_method: str | None = None
    explanation_status: Literal["available", "unavailable"]
    explanation_message: str
    top_factors: list[ShapFactor] = Field(default_factory=list)
    model_limitations: list[str] = Field(default_factory=list)
    interpretation: str
