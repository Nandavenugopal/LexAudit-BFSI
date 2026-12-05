from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.security import require_reviewer
from app.db.session import get_db
from app.models.entities import AuditEvidence, AuditRun, HumanReview

router = APIRouter(prefix="/historical/audits", tags=["Historical Audit Archive"])


@router.get("/")
def list_historical_audits(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    identity=Depends(require_reviewer),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = (
        db.query(AuditRun)
        .order_by(AuditRun.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    audit_ids = [item.id for item in rows]
    evidence_by_audit: dict[int, list[dict]] = {audit_id: [] for audit_id in audit_ids}
    reviews_by_audit: dict[int, list[dict]] = {audit_id: [] for audit_id in audit_ids}
    if audit_ids:
        for evidence in (
            db.query(AuditEvidence)
            .filter(AuditEvidence.audit_run_id.in_(audit_ids))
            .order_by(AuditEvidence.id)
            .all()
        ):
            evidence_by_audit[evidence.audit_run_id].append({
                "citation_id": evidence.citation_id,
                "cfr_citation": evidence.cfr_citation,
                "source_url": evidence.source_url,
                "evidence_quote": evidence.evidence_quote,
                "validation_status": evidence.validation_status,
                "metadata": evidence.metadata_json,
            })
        for review in (
            db.query(HumanReview)
            .filter(HumanReview.audit_run_id.in_(audit_ids))
            .order_by(HumanReview.id)
            .all()
        ):
            reviews_by_audit[review.audit_run_id].append({
                "reviewer": review.reviewer,
                "decision": review.decision,
                "comments": review.comments,
                "created_at": review.created_at,
            })
    return [
        {
            "id": item.id,
            "historical_complaint_id": item.complaint_id,
            "status": item.status,
            "corpus_snapshot": item.corpus_snapshot,
            "provider": item.provider,
            "created_at": item.created_at,
            "report": item.report,
            "evidence": evidence_by_audit[item.id],
            "reviews": reviews_by_audit[item.id],
        }
        for item in rows
    ]
