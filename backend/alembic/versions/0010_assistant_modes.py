"""assistant hint and explain modes

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-05
"""
from alembic import op
import sqlalchemy as sa

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "assistant_messages",
        sa.Column("mode", sa.String(length=16), nullable=False, server_default="ask"),
    )
    op.add_column("assistant_messages", sa.Column("detail", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("assistant_messages", "detail")
    op.drop_column("assistant_messages", "mode")