"""durable simulation creation idempotency receipts

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-07
"""
from alembic import op
import sqlalchemy as sa

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "simulation_create_requests",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("session_id", sa.String(32), sa.ForeignKey("demo_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("request_id", sa.String(64), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("paper_id", sa.String(32), sa.ForeignKey("simulation_papers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("session_id", "request_id", name="uq_simulation_create_request"),
    )
    op.create_index("ix_simulation_create_requests_session_id", "simulation_create_requests", ["session_id"])


def downgrade() -> None:
    op.drop_index("ix_simulation_create_requests_session_id", table_name="simulation_create_requests")
    op.drop_table("simulation_create_requests")
