from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.security import require_reviewer
from app.db.session import get_db
from app.models.entities import (
    AuditLog,
    LiveAnalysis,
    LiveComplaint,
    LiveComplaintAssignment,
    LiveReview,
    User,
)
from app.schemas.review import HumanReviewRequest

router = APIRouter(prefix="/reviews", tags=["Live Human Review"])


def _accessible_analyses(db: Session, identity: dict):
    query = db.query(LiveAnalysis).join(
        LiveComplaint,
        LiveComplaint.id == LiveAnalysis.complaint_id,
    )
    if identity["role"] == "reviewer":
        query = query.join(
            LiveComplaintAssignment,
            LiveComplaintAssignment.complaint_id == LiveComplaint.id,
        ).filter(LiveComplaintAssignment.reviewer_id == identity["user_id"])
    return query


def _latest_snapshot(report: dict) -> str | None:
    citations = report.get("relevant_regulations", []) if isinstance(report, dict) else []
    snapshots = {
        item.get("snapshot_date")
        for item in citations
        if isinstance(item, dict) and item.get("snapshot_date")
    }
    return next(iter(snapshots)) if len(snapshots) == 1 else None


@router.get("/stats")
def get_review_stats(
    identity=Depends(require_reviewer),
    db: Session = Depends(get_db),
) -> dict:
    query = _accessible_analyses(db, identity)
    total = query.count()
    completed = query.filter(LiveAnalysis.status == "completed").count()
    abstained = query.filter(LiveAnalysis.status == "abstained").count()
    reviewed = (
        db.query(func.count(func.distinct(LiveReview.analysis_id)))
        .filter(
            LiveReview.analysis_id.in_(
                query.with_entities(LiveAnalysis.id).subquery()
            )
        )
        .scalar()
        or 0
    )
    decision_rows = (
        db.query(LiveReview.decision, func.count(LiveReview.id))
        .filter(
            LiveReview.analysis_id.in_(
                query.with_entities(LiveAnalysis.id).subquery()
            )
        )
        .group_by(LiveReview.decision)
        .all()
    )
    return {
        "total_audits": int(total),
        "completed_audits": int(completed),
        "abstained_audits": int(abstained),
        "reviewed_audits": int(reviewed),
        "pending_reviews": max(0, int(total) - int(reviewed)),
        "decisions_breakdown": {row[0]: int(row[1]) for row in decision_rows},
    }


@router.get("/audits")
def list_live_analysis_runs(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    identity=Depends(require_reviewer),
    db: Session = Depends(get_db),
) -> list[dict]:
    analyses = (
        _accessible_analyses(db, identity)
        .order_by(LiveAnalysis.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return [
        {
            "id": item.id,
            "complaint_id": item.complaint_id,
            "status": item.status,
            "corpus_snapshot": _latest_snapshot(item.report),
            "provider": item.provider,
            "created_at": item.created_at,
            "report": item.report,
        }
        for item in analyses
    ]


@router.get("/decisions")
def list_live_reviews(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    audit_run_id: int | None = Query(default=None, ge=1),
    identity=Depends(require_reviewer),
    db: Session = Depends(get_db),
) -> list[dict]:
    accessible_ids = _accessible_analyses(db, identity).with_entities(LiveAnalysis.id).subquery()
    query = db.query(LiveReview).filter(LiveReview.analysis_id.in_(accessible_ids))
    if audit_run_id is not None:
        query = query.filter(LiveReview.analysis_id == audit_run_id)
    reviews = (
        query.join(User, User.id == LiveReview.reviewer_id)
        .add_columns(User.email)
        .order_by(LiveReview.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return [
        {
            "id": item.id,
            "audit_run_id": item.analysis_id,
            "analysis_id": item.analysis_id,
            "reviewer": reviewer_email,
            "decision": item.decision,
            "comments": item.comments,
            "created_at": item.created_at,
        }
        for item, reviewer_email in reviews
    ]


@router.post("/audits/{audit_run_id}/decision")
def submit_live_review(
    audit_run_id: int,
    request: HumanReviewRequest,
    identity=Depends(require_reviewer),
    db: Session = Depends(get_db),
) -> dict:
    analysis = (
        _accessible_analyses(db, identity)
        .filter(LiveAnalysis.id == audit_run_id)
        .first()
    )
    if analysis is None:
        raise HTTPException(status_code=404, detail="Live analysis not found.")

    review = LiveReview(
        analysis_id=analysis.id,
        reviewer_id=identity["user_id"],
        decision=request.decision,
        comments=request.comments,
    )
    db.add(review)
    db.add(AuditLog(
        actor=identity["actor"],
        action="live_human_review_submitted",
        entity_type="live_analysis",
        entity_id=str(analysis.id),
        details={"decision": request.decision},
    ))
    db.commit()
    db.refresh(review)
    return {
        "id": review.id,
        "audit_run_id": review.analysis_id,
        "analysis_id": review.analysis_id,
        "reviewer": identity["actor"],
        "decision": review.decision,
        "comments": review.comments,
        "created_at": review.created_at,
        "message": "Human review recorded.",
    }
