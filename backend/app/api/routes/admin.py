from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import require_admin
from app.db.session import get_db
from app.models.entities import (
    AuditLog,
    LiveComplaint,
    LiveComplaintAssignment,
    Organization,
    OrganizationMembership,
    User,
)
from app.schemas.admin import (
    OrganizationCreate,
    OrganizationMembershipRequest,
    ReviewerAssignmentRequest,
    UserRoleUpdate,
)

router = APIRouter(prefix="/admin", tags=["Administration"])


@router.get("/users")
def list_users(
    identity=Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[dict]:
    users = db.query(User).order_by(func.lower(User.email)).limit(1000).all()
    return [
        {
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "is_active": user.is_active,
        }
        for user in users
    ]


@router.patch("/users/role")
def update_user_role(
    request: UserRoleUpdate,
    identity=Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    user = (
        db.query(User)
        .filter(func.lower(User.email) == request.email)
        .first()
    )
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.role == "admin":
        raise HTTPException(
            status_code=409,
            detail="Administrator roles can only be provisioned through the controlled administrator process.",
        )
    user.role = request.role
    db.add(AuditLog(
        actor=identity["actor"],
        action="user_role_updated",
        entity_type="user",
        entity_id=None,
        details={"email": user.email, "role": request.role},
    ))
    db.commit()
    return {"email": user.email, "role": user.role}


@router.post("/organizations", status_code=status.HTTP_201_CREATED)
def create_organization(
    request: OrganizationCreate,
    identity=Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    existing = (
        db.query(Organization)
        .filter(func.lower(Organization.name) == request.name.casefold())
        .first()
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="Organization already exists.")
    organization = Organization(name=request.name, is_active=True)
    db.add(organization)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Organization already exists.") from exc
    db.refresh(organization)
    db.add(AuditLog(
        actor=identity["actor"],
        action="organization_created",
        entity_type="organization",
        entity_id=str(organization.id),
        details={"name": organization.name},
    ))
    db.commit()
    return {"name": organization.name, "is_active": organization.is_active}


@router.get("/organizations")
def list_organizations(
    identity=Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[dict]:
    return [
        {"name": organization.name, "is_active": organization.is_active}
        for organization in db.query(Organization)
        .order_by(func.lower(Organization.name))
        .all()
    ]


@router.post("/organizations/members", status_code=status.HTTP_201_CREATED)
def add_organization_member(
    request: OrganizationMembershipRequest,
    identity=Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    user = (
        db.query(User)
        .filter(func.lower(User.email) == request.email)
        .first()
    )
    organization = (
        db.query(Organization)
        .filter(func.lower(Organization.name) == request.organization_name.casefold())
        .first()
    )
    if user is None or organization is None or not organization.is_active:
        raise HTTPException(status_code=404, detail="User or active organization not found.")
    membership = OrganizationMembership(
        user_id=user.id,
        organization_id=organization.id,
        added_by_id=identity["user_id"],
    )
    db.add(membership)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="User is already a member of this organization.") from exc
    db.add(AuditLog(
        actor=identity["actor"],
        action="organization_member_added",
        entity_type="organization_membership",
        entity_id=None,
        details={"email": user.email, "organization": organization.name},
    ))
    db.commit()
    return {"email": user.email, "organization": organization.name}


@router.post(
    "/complaints/{complaint_id}/assignments",
    status_code=status.HTTP_201_CREATED,
)
def assign_reviewer(
    complaint_id: int,
    request: ReviewerAssignmentRequest,
    identity=Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    complaint = db.query(LiveComplaint).filter(LiveComplaint.id == complaint_id).first()
    reviewer = (
        db.query(User)
        .filter(func.lower(User.email) == request.reviewer_email)
        .first()
    )
    if complaint is None:
        raise HTTPException(status_code=404, detail="Live complaint not found.")
    if reviewer is None or not reviewer.is_active or reviewer.role != "reviewer":
        raise HTTPException(status_code=404, detail="Active reviewer not found.")
    assignment = LiveComplaintAssignment(
        complaint_id=complaint.id,
        reviewer_id=reviewer.id,
        assigned_by_id=identity["user_id"],
    )
    db.add(assignment)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Reviewer is already assigned.") from exc
    db.add(AuditLog(
        actor=identity["actor"],
        action="live_complaint_reviewer_assigned",
        entity_type="live_complaint",
        entity_id=str(complaint.id),
        details={"reviewer_email": reviewer.email},
    ))
    db.commit()
    return {"complaint_id": complaint.id, "reviewer_email": reviewer.email}


@router.delete("/complaints/{complaint_id}/assignments")
def unassign_reviewer(
    complaint_id: int,
    request: ReviewerAssignmentRequest,
    identity=Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    reviewer = (
        db.query(User)
        .filter(func.lower(User.email) == request.reviewer_email)
        .first()
    )
    if reviewer is None:
        raise HTTPException(status_code=404, detail="Reviewer not found.")
    assignment = (
        db.query(LiveComplaintAssignment)
        .filter(
            LiveComplaintAssignment.complaint_id == complaint_id,
            LiveComplaintAssignment.reviewer_id == reviewer.id,
        )
        .first()
    )
    if assignment is None:
        raise HTTPException(status_code=404, detail="Reviewer assignment not found.")
    db.delete(assignment)
    db.add(AuditLog(
        actor=identity["actor"],
        action="live_complaint_reviewer_unassigned",
        entity_type="live_complaint",
        entity_id=str(complaint_id),
        details={"reviewer_email": reviewer.email},
    ))
    db.commit()
    return {"complaint_id": complaint_id, "reviewer_email": reviewer.email}
