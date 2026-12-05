from sqlalchemy import (
    Column, Integer, String, Date, DateTime, Float,
    ForeignKey, Text, JSON, Boolean, Index, UniqueConstraint
)
from sqlalchemy.sql import func

from app.db.session import Base


class Complaint(Base):
    __tablename__ = "complaints"

    id = Column(Integer, primary_key=True, index=True)
    external_id = Column(String(150), unique=True, index=True, nullable=True)
    date_received = Column(Date, nullable=True)
    product = Column(String(255), nullable=True)
    issue = Column(String(500), nullable=True)
    company = Column(String(500), nullable=True)
    state = Column(String(20), nullable=True)
    raw_payload = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Analysis(Base):
    __tablename__ = "analyses"

    id = Column(Integer, primary_key=True, index=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id"), nullable=False)
    prediction_label = Column(String(100), nullable=True)
    risk_score = Column(Float, nullable=True)
    model_version = Column(String(100), nullable=True)
    explanation = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Feedback(Base):
    __tablename__ = "feedback"

    id = Column(Integer, primary_key=True, index=True)
    analysis_id = Column(Integer, ForeignKey("analyses.id"), nullable=False)
    reviewer_decision = Column(String(100), nullable=True)
    comments = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class RegulatoryDocument(Base):
    __tablename__ = "regulatory_documents"

    id = Column(Integer, primary_key=True, index=True)
    title_number = Column(String(20), nullable=False, default="12")
    part_number = Column(String(20), nullable=False)
    regulation_name = Column(String(255), nullable=True)
    snapshot_date = Column(String(20), nullable=False)
    source_url = Column(Text, nullable=True)
    source_sha256 = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_regulatory_document_part_snapshot", "part_number", "snapshot_date"),
    )


class RegulatoryChunk(Base):
    __tablename__ = "regulatory_chunks"

    chunk_id = Column(String(64), primary_key=True)
    document_id = Column(Integer, ForeignKey("regulatory_documents.id"), nullable=True)
    cfr_citation = Column(String(100), nullable=True, index=True)
    section_heading = Column(Text, nullable=True)
    content = Column(Text, nullable=False)
    source_url = Column(Text, nullable=True)
    snapshot_date = Column(String(20), nullable=True)
    effective_date = Column(String(30), nullable=True)
    metadata_json = Column(JSON, nullable=True)


class AuditRun(Base):
    __tablename__ = "audit_runs"

    id = Column(Integer, primary_key=True, index=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id"), nullable=True)
    status = Column(String(30), nullable=False, default="completed")
    corpus_snapshot = Column(String(30), nullable=True)
    provider = Column(String(100), nullable=True)
    report = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AuditEvidence(Base):
    __tablename__ = "audit_evidence"

    id = Column(Integer, primary_key=True, index=True)
    audit_run_id = Column(Integer, ForeignKey("audit_runs.id"), nullable=False, index=True)
    citation_id = Column(String(64), nullable=False)
    cfr_citation = Column(String(100), nullable=True)
    source_url = Column(Text, nullable=True)
    evidence_quote = Column(Text, nullable=False)
    validation_status = Column(String(30), nullable=False, default="validated")
    metadata_json = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class HumanReview(Base):
    __tablename__ = "human_reviews"

    id = Column(Integer, primary_key=True, index=True)
    audit_run_id = Column(Integer, ForeignKey("audit_runs.id"), nullable=False, index=True)
    reviewer = Column(String(255), nullable=False)
    decision = Column(String(30), nullable=False)
    comments = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(120), nullable=True)
    role = Column(String(30), nullable=False, default="analyst", server_default="analyst")
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class UserCredential(Base):
    __tablename__ = "user_credentials"

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    password_hash = Column(String(256), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    token_id = Column(String(128), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Organization(Base):
    __tablename__ = "organizations"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(160), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("name", name="uq_organizations_name"),
    )


class OrganizationMembership(Base):
    __tablename__ = "organization_memberships"

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True)
    added_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class LiveComplaint(Base):
    __tablename__ = "live_complaints"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True)
    title = Column(String(240), nullable=False)
    details = Column(Text, nullable=False)
    narrative = Column(Text, nullable=True)
    product = Column(String(255), nullable=True)
    issue = Column(String(500), nullable=True)
    company = Column(String(500), nullable=True)
    state = Column(String(20), nullable=True)
    submitted_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        Index("ix_live_complaints_owner_submitted", "owner_id", "submitted_at"),
        Index("ix_live_complaints_org_submitted", "organization_id", "submitted_at"),
    )


class LiveComplaintAssignment(Base):
    __tablename__ = "live_complaint_assignments"

    id = Column(Integer, primary_key=True, index=True)
    complaint_id = Column(Integer, ForeignKey("live_complaints.id", ondelete="CASCADE"), nullable=False)
    reviewer_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    assigned_by_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("complaint_id", "reviewer_id", name="uq_live_assignment_complaint_reviewer"),
        Index("ix_live_assignments_reviewer_complaint", "reviewer_id", "complaint_id"),
    )


class LiveAnalysis(Base):
    __tablename__ = "live_analyses"

    id = Column(Integer, primary_key=True, index=True)
    complaint_id = Column(Integer, ForeignKey("live_complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    status = Column(String(30), nullable=False)
    workflow_status = Column(String(30), nullable=False)
    provider = Column(String(100), nullable=True)
    model_name = Column(String(160), nullable=True)
    model_version = Column(String(100), nullable=True)
    prediction_label = Column(String(100), nullable=True)
    risk_score = Column(Float, nullable=True)
    threshold = Column(Float, nullable=True)
    report = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)

    __table_args__ = (
        Index("ix_live_analyses_complaint_created", "complaint_id", "created_at"),
    )


class LiveEvidence(Base):
    __tablename__ = "live_evidence"

    id = Column(Integer, primary_key=True, index=True)
    analysis_id = Column(Integer, ForeignKey("live_analyses.id", ondelete="CASCADE"), nullable=False, index=True)
    citation_id = Column(String(64), nullable=False)
    cfr_citation = Column(String(100), nullable=True)
    source_url = Column(Text, nullable=True)
    evidence_quote = Column(Text, nullable=False)
    validation_status = Column(String(30), nullable=False)
    metadata_json = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class LiveReview(Base):
    __tablename__ = "live_reviews"

    id = Column(Integer, primary_key=True, index=True)
    analysis_id = Column(Integer, ForeignKey("live_analyses.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    decision = Column(String(30), nullable=False)
    comments = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    actor = Column(String(255), nullable=True)
    action = Column(String(100), nullable=False)
    entity_type = Column(String(100), nullable=False)
    entity_id = Column(String(100), nullable=True)
    details = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
