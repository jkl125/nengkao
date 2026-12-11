"""simulation exams

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-04
"""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "simulation_papers",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("session_id", sa.String(length=32), nullable=False),
        sa.Column("exam_id", sa.String(length=32), nullable=True),
        sa.Column("course_id", sa.String(length=32), nullable=True),
        sa.Column("title", sa.String(length=128), nullable=False),
        sa.Column("scope_titles", sa.JSON(), nullable=True),
        sa.Column("question_count", sa.Integer(), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("score", sa.Integer(), nullable=True),
        sa.Column("correct_count", sa.Integer(), nullable=True),
        sa.Column("wrong_count", sa.Integer(), nullable=True),
        sa.Column("unanswered_count", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("deadline_at", sa.DateTime(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["session_id"], ["demo_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_simulation_papers_session_id", "simulation_papers", ["session_id"])
    op.create_index("ix_simulation_papers_exam_id", "simulation_papers", ["exam_id"])
    op.create_index("ix_simulation_papers_course_id", "simulation_papers", ["course_id"])
    op.create_index("ix_simulation_papers_status", "simulation_papers", ["status"])
    op.create_index("ix_simulation_papers_created_at", "simulation_papers", ["created_at"])

    op.create_table(
        "simulation_items",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("paper_id", sa.String(length=32), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("question_id", sa.String(length=32), nullable=False),
        sa.Column("material_id", sa.String(length=32), nullable=False),
        sa.Column("node_id", sa.String(length=32), nullable=False),
        sa.Column("node_title", sa.String(length=128), nullable=False),
        sa.Column("material_filename", sa.String(length=256), nullable=False),
        sa.Column("page_no", sa.Integer(), nullable=False),
        sa.Column("evidence_quote", sa.Text(), nullable=True),
        sa.Column("stem", sa.Text(), nullable=True),
        sa.Column("options", sa.JSON(), nullable=True),
        sa.Column("correct_index", sa.Integer(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("selected_index", sa.Integer(), nullable=True),
        sa.Column("answered_at", sa.DateTime(), nullable=True),
        sa.Column("correct", sa.Boolean(), nullable=True),
        sa.ForeignKeyConstraint(["paper_id"], ["simulation_papers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["question_id"], ["generated_questions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["material_id"], ["materials.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["node_id"], ["map_nodes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("paper_id", "position", name="uq_simulation_item_position"),
    )
    op.create_index("ix_simulation_items_paper_id", "simulation_items", ["paper_id"])
    op.create_index("ix_simulation_items_question_id", "simulation_items", ["question_id"])
    op.create_index("ix_simulation_items_material_id", "simulation_items", ["material_id"])
    op.create_index("ix_simulation_items_node_id", "simulation_items", ["node_id"])


def downgrade() -> None:
    op.drop_index("ix_simulation_items_node_id", table_name="simulation_items")
    op.drop_index("ix_simulation_items_material_id", table_name="simulation_items")
    op.drop_index("ix_simulation_items_question_id", table_name="simulation_items")
    op.drop_index("ix_simulation_items_paper_id", table_name="simulation_items")
    op.drop_table("simulation_items")
    for name in (
        "ix_simulation_papers_created_at",
        "ix_simulation_papers_status",
        "ix_simulation_papers_course_id",
        "ix_simulation_papers_exam_id",
        "ix_simulation_papers_session_id",
    ):
        op.drop_index(name, table_name="simulation_papers")
    op.drop_table("simulation_papers")