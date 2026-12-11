"""study windows for per-learning-session summary

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-06
"""
from alembic import op
import sqlalchemy as sa

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "study_windows",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("session_id", sa.String(length=32), sa.ForeignKey("demo_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("ended_at", sa.DateTime(), nullable=True),
        sa.Column("meta", sa.JSON(), nullable=False),
    )
    op.create_index("ix_study_windows_session_id", "study_windows", ["session_id"])
    op.create_index("ix_study_windows_started_at", "study_windows", ["started_at"])


def downgrade() -> None:
    op.drop_index("ix_study_windows_started_at", table_name="study_windows")
    op.drop_index("ix_study_windows_session_id", table_name="study_windows")
    op.drop_table("study_windows")
