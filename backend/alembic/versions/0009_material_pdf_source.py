"""material pdf source storage

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-05
"""
from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("materials", sa.Column("source_key", sa.String(length=256), nullable=True))
    op.add_column("materials", sa.Column("source_size", sa.Integer(), nullable=True))
    op.add_column("materials", sa.Column("source_saved_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("materials", "source_saved_at")
    op.drop_column("materials", "source_size")
    op.drop_column("materials", "source_key")