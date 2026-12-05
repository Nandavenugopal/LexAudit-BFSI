"""add isolated live complaint and account workflow tables

Revision ID: d12f8a6c4b90
Revises: c8d4e1f2a301
Create Date: 2026-12-05

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d12f8a6c4b90"
down_revision: Union[str, Sequence[str], None] = "c8d4e1f2a301"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("full_name", sa.String(length=120), nullable=True))
    op.alter_column(
        "users",
        "role",
        existing_type=sa.String(length=30),
        server_default="analyst",
    )

    op.create_table(
        "user_credentials",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("password_hash", sa.String(length=256), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_table(
        "auth_sessions",
        sa.Column("token_id", sa.String(length=128), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("token_id"),
    )
    op.create_index("ix_auth_sessions_user_id", "auth_sessions", ["user_id"])
    op.create_index("ix_auth_sessions_expires_at", "auth_sessions", ["expires_at"])

    op.create_table(
        "organizations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_organizations_name"),
    )
    op.create_index("ix_organizations_id", "organizations", ["id"])
    op.create_table(
        "organization_memberships",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("added_by_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["added_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("user_id", "organization_id"),
    )

    op.create_table(
        "live_complaints",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("details", sa.Text(), nullable=False),
        sa.Column("narrative", sa.Text(), nullable=True),
        sa.Column("product", sa.String(length=255), nullable=True),
        sa.Column("issue", sa.String(length=500), nullable=True),
        sa.Column("company", sa.String(length=500), nullable=True),
        sa.Column("state", sa.String(length=20), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_live_complaints_id", "live_complaints", ["id"])
    op.create_index("ix_live_complaints_owner_id", "live_complaints", ["owner_id"])
    op.create_index("ix_live_complaints_organization_id", "live_complaints", ["organization_id"])
    op.create_index("ix_live_complaints_submitted_at", "live_complaints", ["submitted_at"])
    op.create_index("ix_live_complaints_owner_submitted", "live_complaints", ["owner_id", "submitted_at"])
    op.create_index("ix_live_complaints_org_submitted", "live_complaints", ["organization_id", "submitted_at"])

    op.create_table(
        "live_complaint_assignments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("complaint_id", sa.Integer(), nullable=False),
        sa.Column("reviewer_id", sa.Integer(), nullable=False),
        sa.Column("assigned_by_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["complaint_id"], ["live_complaints.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["assigned_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("complaint_id", "reviewer_id", name="uq_live_assignment_complaint_reviewer"),
    )
    op.create_index("ix_live_complaint_assignments_id", "live_complaint_assignments", ["id"])
    op.create_index("ix_live_complaint_assignments_reviewer_complaint", "live_complaint_assignments", ["reviewer_id", "complaint_id"])

    op.create_table(
        "live_analyses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("complaint_id", sa.Integer(), nullable=False),
        sa.Column("created_by_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("workflow_status", sa.String(length=30), nullable=False),
        sa.Column("provider", sa.String(length=100), nullable=True),
        sa.Column("model_name", sa.String(length=160), nullable=True),
        sa.Column("model_version", sa.String(length=100), nullable=True),
        sa.Column("prediction_label", sa.String(length=100), nullable=True),
        sa.Column("risk_score", sa.Float(), nullable=True),
        sa.Column("threshold", sa.Float(), nullable=True),
        sa.Column("report", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["complaint_id"], ["live_complaints.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_live_analyses_id", "live_analyses", ["id"])
    op.create_index("ix_live_analyses_complaint_id", "live_analyses", ["complaint_id"])
    op.create_index("ix_live_analyses_created_at", "live_analyses", ["created_at"])
    op.create_index("ix_live_analyses_complaint_created", "live_analyses", ["complaint_id", "created_at"])

    op.create_table(
        "live_evidence",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("analysis_id", sa.Integer(), nullable=False),
        sa.Column("citation_id", sa.String(length=64), nullable=False),
        sa.Column("cfr_citation", sa.String(length=100), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("evidence_quote", sa.Text(), nullable=False),
        sa.Column("validation_status", sa.String(length=30), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["analysis_id"], ["live_analyses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_live_evidence_id", "live_evidence", ["id"])
    op.create_index("ix_live_evidence_analysis_id", "live_evidence", ["analysis_id"])

    op.create_table(
        "live_reviews",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("analysis_id", sa.Integer(), nullable=False),
        sa.Column("reviewer_id", sa.Integer(), nullable=False),
        sa.Column("decision", sa.String(length=30), nullable=False),
        sa.Column("comments", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["analysis_id"], ["live_analyses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_live_reviews_id", "live_reviews", ["id"])
    op.create_index("ix_live_reviews_analysis_id", "live_reviews", ["analysis_id"])


def downgrade() -> None:
    op.drop_index("ix_live_reviews_analysis_id", table_name="live_reviews")
    op.drop_index("ix_live_reviews_id", table_name="live_reviews")
    op.drop_table("live_reviews")
    op.drop_index("ix_live_evidence_analysis_id", table_name="live_evidence")
    op.drop_index("ix_live_evidence_id", table_name="live_evidence")
    op.drop_table("live_evidence")
    op.drop_index("ix_live_analyses_complaint_created", table_name="live_analyses")
    op.drop_index("ix_live_analyses_created_at", table_name="live_analyses")
    op.drop_index("ix_live_analyses_complaint_id", table_name="live_analyses")
    op.drop_index("ix_live_analyses_id", table_name="live_analyses")
    op.drop_table("live_analyses")
    op.drop_index("ix_live_complaint_assignments_reviewer_complaint", table_name="live_complaint_assignments")
    op.drop_index("ix_live_complaint_assignments_id", table_name="live_complaint_assignments")
    op.drop_table("live_complaint_assignments")
    op.drop_index("ix_live_complaints_org_submitted", table_name="live_complaints")
    op.drop_index("ix_live_complaints_owner_submitted", table_name="live_complaints")
    op.drop_index("ix_live_complaints_submitted_at", table_name="live_complaints")
    op.drop_index("ix_live_complaints_organization_id", table_name="live_complaints")
    op.drop_index("ix_live_complaints_owner_id", table_name="live_complaints")
    op.drop_index("ix_live_complaints_id", table_name="live_complaints")
    op.drop_table("live_complaints")
    op.drop_index("ix_organizations_id", table_name="organizations")
    op.drop_table("organization_memberships")
    op.drop_table("organizations")
    op.drop_index("ix_auth_sessions_expires_at", table_name="auth_sessions")
    op.drop_index("ix_auth_sessions_user_id", table_name="auth_sessions")
    op.drop_table("auth_sessions")
    op.drop_table("user_credentials")
    op.drop_column("users", "full_name")
    op.alter_column(
        "users",
        "role",
        existing_type=sa.String(length=30),
        server_default=None,
    )
