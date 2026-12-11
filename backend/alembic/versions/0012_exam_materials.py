"""exam materials: user-enrolled personal materials in an exam

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-05
"""
from alembic import op
import sqlalchemy as sa

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "exam_materials",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("exam_id", sa.String(length=32), sa.ForeignKey("exams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("material_id", sa.String(length=32), sa.ForeignKey("materials.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("exam_id", "material_id", name="uq_exam_material"),
    )
    op.create_index("ix_exam_materials_exam_id", "exam_materials", ["exam_id"])
    op.create_index("ix_exam_materials_material_id", "exam_materials", ["material_id"])


def downgrade() -> None:
    op.drop_index("ix_exam_materials_material_id", table_name="exam_materials")
    op.drop_index("ix_exam_materials_exam_id", table_name="exam_materials")
    op.drop_table("exam_materials")