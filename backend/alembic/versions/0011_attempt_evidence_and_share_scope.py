"""attempt evidence and shared page scope

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-05
"""
from alembic import op
import sqlalchemy as sa

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("node_attempts", sa.Column("hint_used", sa.Boolean(), nullable=True))
    op.add_column("node_attempts", sa.Column("explanation_seen", sa.Boolean(), nullable=True))
    op.add_column("node_attempts", sa.Column("is_redo", sa.Boolean(), nullable=True))
    op.add_column("assistant_messages", sa.Column("question_id", sa.String(length=32), nullable=True))
    op.create_index(
        "ix_assistant_messages_question_id",
        "assistant_messages",
        ["question_id"],
        unique=False,
    )
    op.add_column("materials", sa.Column("shared_pages", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("materials", "shared_pages")
    op.drop_index("ix_assistant_messages_question_id", table_name="assistant_messages")
    op.drop_column("assistant_messages", "question_id")
    op.drop_column("node_attempts", "is_redo")
    op.drop_column("node_attempts", "explanation_seen")
    op.drop_column("node_attempts", "hint_used")