from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class HumanReviewRequest(BaseModel):
    decision: Literal["approved", "rejected", "escalated", "needs_information"]
    comments: str | None = Field(default=None, max_length=5000)


class HumanReviewResponse(BaseModel):
    id: int
    audit_run_id: int
    reviewer: str
    decision: str
    comments: str | None
    created_at: datetime | None = None
