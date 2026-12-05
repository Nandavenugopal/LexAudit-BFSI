from fastapi import HTTPException
from sqlalchemy.orm import Query, Session

from app.models.entities import (
    LiveComplaint,
    LiveComplaintAssignment,
    Organization,
    OrganizationMembership,
)


def scoped_live_complaints(db: Session, identity: dict) -> Query:
    query = db.query(LiveComplaint)
    if identity["role"] == "admin":
        return query
    if identity["role"] == "reviewer":
        return (
            query.join(
                LiveComplaintAssignment,
                LiveComplaintAssignment.complaint_id == LiveComplaint.id,
            )
            .filter(LiveComplaintAssignment.reviewer_id == identity["user_id"])
        )
    return query.filter(LiveComplaint.owner_id == identity["user_id"])


def get_authorized_live_complaint(
    db: Session,
    identity: dict,
    complaint_id: int,
) -> LiveComplaint:
    complaint = (
        scoped_live_complaints(db, identity)
        .filter(LiveComplaint.id == complaint_id)
        .first()
    )
    if complaint is None:
        raise HTTPException(status_code=404, detail="Live complaint not found.")
    return complaint


def validate_submission_organization(
    db: Session,
    identity: dict,
    organization_id: int | None,
) -> None:
    if organization_id is None:
        return
    organization = (
        db.query(Organization)
        .filter(Organization.id == organization_id, Organization.is_active.is_(True))
        .first()
    )
    if organization is None:
        raise HTTPException(status_code=404, detail="Organization not found.")
    if identity["role"] == "admin":
        return
    membership = (
        db.query(OrganizationMembership.user_id)
        .filter(
            OrganizationMembership.user_id == identity["user_id"],
            OrganizationMembership.organization_id == organization_id,
        )
        .first()
    )
    if membership is None:
        raise HTTPException(status_code=403, detail="You are not a member of this organization.")
