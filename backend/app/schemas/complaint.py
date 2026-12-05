from datetime import date, datetime
from pydantic import BaseModel, ConfigDict


class ComplaintResponse(BaseModel):
    id: int
    external_id: str | None = None
    date_received: date | None = None
    product: str | None = None
    issue: str | None = None
    company: str | None = None
    state: str | None = None
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class ComplaintDetailResponse(ComplaintResponse):
    sub_product: str | None = None
    sub_issue: str | None = None
    submitted_via: str | None = None
    timely_response: str | None = None
    company_response: str | None = None


class ComplaintSearchResponse(BaseModel):
    items: list[ComplaintResponse]
    total: int
    total_is_exact: bool = True
    skip: int
    limit: int
    sort_by: str
    sort_dir: str


class DistributionItem(BaseModel):
    label: str
    count: int


class ComplaintOverviewStats(BaseModel):
    total_complaints: int
    total_is_exact: bool = True
    min_date: str | None = None
    max_date: str | None = None
    top_products: list[DistributionItem]
    top_issues: list[DistributionItem]
    yearly_counts: list[DistributionItem]
    stats_source: str


class ComplaintFilterOptions(BaseModel):
    products: list[str]
    states: list[str]
