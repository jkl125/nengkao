"""simulation preparation state

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-05
"""
from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "simulation_papers",
        sa.Column("target_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "simulation_papers",
        sa.Column("started_at", sa.DateTime(), nullable=True),
    )
    # 回填：既有试卷的目标题量等于当前题目数
    op.execute("UPDATE simulation_papers SET target_count = question_count")


def downgrade() -> None:
    op.drop_column("simulation_papers", "started_at")
    op.drop_column("simulation_papers", "target_count")