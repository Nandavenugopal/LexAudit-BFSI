from datetime import date, datetime, time, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.security import require_analyst
from app.db.session import get_db
from app.models.entities import (
    LiveAnalysis,
    LiveComplaint,
    LiveReview,
    Organization,
    OrganizationMembership,
)
from app.schemas.live_complaints import (
    LiveAnalysisJobStatus,
    LiveAnalysisRequest,
    LiveAnalysisResponse,
    LiveComplaintCreate,
    LiveComplaintListItem,
    LiveComplaintResponse,
    LiveComplaintSearchResult,
    OperationalStats,
)
from app.services.live_access import (
    get_authorized_live_complaint,
    scoped_live_complaints,
    validate_submission_organization,
)
from app.services.live_analysis import (
    _analysis_response,
    get_live_analysis_job,
    start_live_analysis_job,
)

router = APIRouter(prefix="/complaints", tags=["Live Complaints"])

_SORT_COLUMNS = {
    "id": LiveComplaint.id,
    "submitted_at": LiveComplaint.submitted_at,
    "product": LiveComplaint.product,
    "issue": LiveComplaint.issue,
    "company": LiveComplaint.company,
    "state": LiveComplaint.state,
}


def _list_item(db: Session, complaint: LiveComplaint) -> LiveComplaintListItem:
    organization_name = None
    if complaint.organization_id is not None:
        organization_name = (
            db.query(Organization.name)
            .filter(Organization.id == complaint.organization_id)
            .scalar()
        )
    return LiveComplaintListItem(
        id=complaint.id,
        title=complaint.title,
        product=complaint.product,
        issue=complaint.issue,
        company=complaint.company,
        state=complaint.state,
        submitted_at=complaint.submitted_at,
        organization_name=organization_name,
    )


def _detail(
    db: Session,
    complaint: LiveComplaint,
    identity: dict,
    analysis_job_id: str | None = None,
) -> LiveComplaintResponse:
    item = _list_item(db, complaint)
    return LiveComplaintResponse(
        **item.model_dump(),
        details=complaint.details,
        narrative=complaint.narrative,
        is_owner=complaint.owner_id == identity["user_id"],
        analysis_job_id=analysis_job_id,
    )


@router.get("/stats", response_model=OperationalStats)
def get_operational_stats(
    identity=Depends(require_analyst),
    db: Session = Depends(get_db),
) -> OperationalStats:
    complaint_query = scoped_live_complaints(db, identity)
    total = complaint_query.count()
    complaint_ids = complaint_query.with_entities(LiveComplaint.id).statement

    analyses = db.query(LiveAnalysis).filter(
        LiveAnalysis.complaint_id.in_(complaint_ids)
    )
    completed = analyses.filter(LiveAnalysis.workflow_status == "completed").count()
    pending = (
        db.query(func.count(LiveAnalysis.id))
        .filter(
            LiveAnalysis.complaint_id.in_(complaint_ids),
            ~db.query(LiveReview.id)
            .filter(LiveReview.analysis_id == LiveAnalysis.id)
            .exists(),
        )
        .scalar()
        or 0
    )
    latest_analysis_ids = (
        db.query(func.max(LiveAnalysis.id).label("analysis_id"))
        .filter(LiveAnalysis.complaint_id.in_(complaint_ids))
        .group_by(LiveAnalysis.complaint_id)
        .statement
    )
    high_risk = (
        db.query(func.count(LiveAnalysis.id))
        .filter(
            LiveAnalysis.id.in_(latest_analysis_ids),
            LiveAnalysis.risk_score.is_not(None),
            LiveAnalysis.threshold.is_not(None),
            LiveAnalysis.risk_score >= LiveAnalysis.threshold,
        )
        .scalar()
        or 0
    )

    now = datetime.now(timezone.utc)
    first_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    for _ in range(11):
        if first_month.month == 1:
            first_month = first_month.replace(year=first_month.year - 1, month=12)
        else:
            first_month = first_month.replace(month=first_month.month - 1)
    month_counts = {
        f"{year:04d}-{month:02d}": 0
        for year, month in (
            (
                first_month.year + ((first_month.month - 1 + offset) // 12),
                ((first_month.month - 1 + offset) % 12) + 1,
            )
            for offset in range(12)
        )
    }
    submitted_dates = (
        complaint_query
        .filter(LiveComplaint.submitted_at >= first_month)
        .with_entities(LiveComplaint.submitted_at)
        .all()
    )
    for (submitted_at,) in submitted_dates:
        key = submitted_at.strftime("%Y-%m")
        if key in month_counts:
            month_counts[key] += 1

    recent_rows = (
        complaint_query
        .order_by(LiveComplaint.submitted_at.desc(), LiveComplaint.id.desc())
        .limit(6)
        .all()
    )
    return OperationalStats(
        total_submitted_complaints=total,
        pending_reviews=int(pending),
        high_risk_complaints=int(high_risk),
        completed_analyses=int(completed),
        monthly_trends=[
            {"label": label, "count": count}
            for label, count in month_counts.items()
        ],
        recent_activity=[_list_item(db, row) for row in recent_rows],
    )


@router.get("/filters")
def get_live_filter_options(
    identity=Depends(require_analyst),
    db: Session = Depends(get_db),
) -> dict[str, list[str]]:
    query = scoped_live_complaints(db, identity)
    products = (
        query.with_entities(LiveComplaint.product)
        .filter(LiveComplaint.product.is_not(None))
        .distinct()
        .order_by(LiveComplaint.product)
        .limit(100)
        .all()
    )
    states = (
        query.with_entities(LiveComplaint.state)
        .filter(LiveComplaint.state.is_not(None))
        .distinct()
        .order_by(LiveComplaint.state)
        .limit(100)
        .all()
    )
    return {
        "products": [row[0] for row in products],
        "states": [row[0] for row in states],
    }


@router.get("/search", response_model=LiveComplaintSearchResult)
def search_live_complaints(
    q: str | None = Query(default=None, max_length=200),
    product: str | None = Query(default=None, max_length=255),
    issue: str | None = Query(default=None, max_length=500),
    company: str | None = Query(default=None, max_length=500),
    state: str | None = Query(default=None, max_length=20),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    sort_by: Literal["id", "submitted_at", "product", "issue", "company", "state"] = Query(default="submitted_at"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    identity=Depends(require_analyst),
    db: Session = Depends(get_db),
) -> LiveComplaintSearchResult:
    query = scoped_live_complaints(db, identity)
    if product and product.strip():
        query = query.filter(LiveComplaint.product.ilike(f"%{product.strip()}%"))
    if issue and issue.strip():
        query = query.filter(LiveComplaint.issue.ilike(f"%{issue.strip()}%"))
    if company and company.strip():
        query = query.filter(LiveComplaint.company.ilike(f"%{company.strip()}%"))
    if state and state.strip():
        query = query.filter(LiveComplaint.state == state.strip().upper())
    if date_from is not None:
        start = datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        query = query.filter(LiveComplaint.submitted_at >= start)
    if date_to is not None:
        exclusive_end = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=timezone.utc)
        query = query.filter(LiveComplaint.submitted_at < exclusive_end)
    if q and q.strip():
        term = f"%{q.strip()}%"
        if q.strip().isdigit():
            query = query.filter(
                or_(
                    LiveComplaint.id == int(q.strip()),
                    LiveComplaint.title.ilike(term),
                    LiveComplaint.product.ilike(term),
                    LiveComplaint.issue.ilike(term),
                    LiveComplaint.company.ilike(term),
                )
            )
        else:
            query = query.filter(
                or_(
                    LiveComplaint.title.ilike(term),
                    LiveComplaint.details.ilike(term),
                    LiveComplaint.product.ilike(term),
                    LiveComplaint.issue.ilike(term),
                    LiveComplaint.company.ilike(term),
                )
            )

    total = query.count()
    order_column = _SORT_COLUMNS[sort_by]
    ordered = order_column.desc() if sort_dir == "desc" else order_column.asc()
    items = query.order_by(ordered, LiveComplaint.id.desc()).offset(skip).limit(limit).all()
    return LiveComplaintSearchResult(
        items=[_list_item(db, item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/", response_model=list[LiveComplaintListItem])
def list_live_complaints(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    identity=Depends(require_analyst),
    db: Session = Depends(get_db),
) -> list[LiveComplaintListItem]:
    rows = (
        scoped_live_complaints(db, identity)
        .order_by(LiveComplaint.submitted_at.desc(), LiveComplaint.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return [_list_item(db, row) for row in rows]


@router.post("/", response_model=LiveComplaintResponse, status_code=status.HTTP_201_CREATED)
def submit_live_complaint(
    request: LiveComplaintCreate,
    identity=Depends(require_analyst),
    db: Session = Depends(get_db),
) -> LiveComplaintResponse:
    if identity["role"] not in {"analyst", "admin"}:
        raise HTTPException(status_code=403, detail="Analyst access is required to submit complaints.")
    validate_submission_organization(db, identity, request.organization_id)
    complaint = LiveComplaint(
        owner_id=identity["user_id"],
        organization_id=request.organization_id,
        title=request.title,
        details=request.details,
        narrative=request.narrative,
        product=request.product,
        issue=request.issue,
        company=request.company,
        state=request.state.upper() if request.state else None,
    )
    db.add(complaint)
    db.commit()
    db.refresh(complaint)
    job = start_live_analysis_job(
        complaint_id=complaint.id,
        actor_id=identity["user_id"],
        actor_email=identity["actor"],
        operating_mode="balanced_f1",
    )
    return _detail(db, complaint, identity, analysis_job_id=job.job_id)


@router.get("/analysis/jobs/{job_id}", response_model=LiveAnalysisJobStatus)
def read_live_analysis_job(
    job_id: str,
    identity=Depends(require_analyst),
) -> LiveAnalysisJobStatus:
    job = get_live_analysis_job(job_id, identity["user_id"])
    if job is None:
        raise HTTPException(status_code=404, detail="Analysis job not found.")
    return job


@router.post(
    "/{complaint_id}/analysis/jobs",
    response_model=LiveAnalysisJobStatus,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_complaint_analysis(
    complaint_id: int,
    request: LiveAnalysisRequest,
    identity=Depends(require_analyst),
    db: Session = Depends(get_db),
) -> LiveAnalysisJobStatus:
    get_authorized_live_complaint(db, identity, complaint_id)
    return start_live_analysis_job(
        complaint_id=complaint_id,
        actor_id=identity["user_id"],
        actor_email=identity["actor"],
        operating_mode=request.operating_mode,
    )


@router.get("/{complaint_id}/analyses", response_model=list[LiveAnalysisResponse])
def list_complaint_analyses(
    complaint_id: int,
    identity=Depends(require_analyst),
    db: Session = Depends(get_db),
) -> list[LiveAnalysisResponse]:
    get_authorized_live_complaint(db, identity, complaint_id)
    analyses = (
        db.query(LiveAnalysis)
        .filter(LiveAnalysis.complaint_id == complaint_id)
        .order_by(LiveAnalysis.created_at.desc(), LiveAnalysis.id.desc())
        .limit(100)
        .all()
    )
    return [_analysis_response(item) for item in analyses]


@router.get("/{complaint_id}", response_model=LiveComplaintResponse)
def get_live_complaint(
    complaint_id: int,
    identity=Depends(require_analyst),
    db: Session = Depends(get_db),
) -> LiveComplaintResponse:
    complaint = get_authorized_live_complaint(db, identity, complaint_id)
    return _detail(db, complaint, identity)
