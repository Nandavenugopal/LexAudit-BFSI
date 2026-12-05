"""add complaint search indexes

Revision ID: c8d4e1f2a301
Revises: b5c352d92950
Create Date: 2026-11-29 01:35:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = "c8d4e1f2a301"
down_revision: Union[str, Sequence[str], None] = "b5c352d92950"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE INDEX IF NOT EXISTS ix_complaints_date_received_id ON complaints (date_received DESC, id DESC)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_complaints_product ON complaints (product)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_complaints_state ON complaints (state)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_complaints_company ON complaints (company)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_complaints_issue ON complaints (issue)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_complaints_issue")
    op.execute("DROP INDEX IF EXISTS ix_complaints_company")
    op.execute("DROP INDEX IF EXISTS ix_complaints_state")
    op.execute("DROP INDEX IF EXISTS ix_complaints_product")
    op.execute("DROP INDEX IF EXISTS ix_complaints_date_received_id")
