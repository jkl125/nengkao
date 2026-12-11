"""question quality status

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-05
"""
from alembic import op
import sqlalchemy as sa

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "generated_questions",
        sa.Column("quality_status", sa.String(length=16), nullable=False, server_default="ok"),
    )
    op.create_index("ix_generated_questions_quality_status", "generated_questions", ["quality_status"])


def downgrade() -> None:
    op.drop_index("ix_generated_questions_quality_status", table_name="generated_questions")
    op.drop_column("generated_questions", "quality_status")