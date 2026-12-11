"""learning questions, node attempts, courses/exams, sharing

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-03
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("demo_sessions", sa.Column("current_exam_id", sa.String(length=32), nullable=True))

    op.add_column("materials", sa.Column("course_id", sa.String(length=32), nullable=True))
    op.add_column(
        "materials",
        sa.Column("share_status", sa.String(length=16), nullable=False, server_default="personal"),
    )
    op.add_column("materials", sa.Column("submitted_by_session_id", sa.String(length=32), nullable=True))
    op.add_column("materials", sa.Column("submitted_at", sa.DateTime(), nullable=True))
    op.add_column("materials", sa.Column("confirmed_at", sa.DateTime(), nullable=True))
    op.create_index("ix_materials_course_id", "materials", ["course_id"])
    op.create_index("ix_materials_share_status", "materials", ["share_status"])

    op.create_table(
        "courses",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_courses_name", "courses", ["name"], unique=True)

    op.create_table(
        "exams",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("scope_titles", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_exams_name", "exams", ["name"])

    op.create_table(
        "exam_courses",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("exam_id", sa.String(length=32), nullable=False),
        sa.Column("course_id", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(["exam_id"], ["exams.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("exam_id", "course_id", name="uq_exam_course"),
    )
    op.create_index("ix_exam_courses_exam_id", "exam_courses", ["exam_id"])
    op.create_index("ix_exam_courses_course_id", "exam_courses", ["course_id"])

    op.create_table(
        "user_exams",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("session_id", sa.String(length=32), nullable=False),
        sa.Column("exam_id", sa.String(length=32), nullable=False),
        sa.Column("exam_date", sa.String(length=10), nullable=True),
        sa.Column("daily_minutes", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["session_id"], ["demo_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["exam_id"], ["exams.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id", "exam_id", name="uq_user_exam"),
    )
    op.create_index("ix_user_exams_session_id", "user_exams", ["session_id"])
    op.create_index("ix_user_exams_exam_id", "user_exams", ["exam_id"])

    op.create_table(
        "generated_questions",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("session_id", sa.String(length=32), nullable=False),
        sa.Column("material_id", sa.String(length=32), nullable=False),
        sa.Column("node_id", sa.String(length=32), nullable=False),
        sa.Column("stem", sa.Text(), nullable=True),
        sa.Column("options", sa.JSON(), nullable=True),
        sa.Column("correct_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("page_no", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("evidence_quote", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=16), nullable=False, server_default="maas"),
        sa.Column("model", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["session_id"], ["demo_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["material_id"], ["materials.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["node_id"], ["map_nodes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_generated_questions_session_id", "generated_questions", ["session_id"])
    op.create_index("ix_generated_questions_material_id", "generated_questions", ["material_id"])
    op.create_index("ix_generated_questions_node_id", "generated_questions", ["node_id"])
    op.create_index("ix_generated_questions_created_at", "generated_questions", ["created_at"])

    op.create_table(
        "node_attempts",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("session_id", sa.String(length=32), nullable=False),
        sa.Column("material_id", sa.String(length=32), nullable=False),
        sa.Column("node_id", sa.String(length=32), nullable=False),
        sa.Column("question_id", sa.String(length=32), nullable=False),
        sa.Column("selected_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("correct", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("submission_id", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["session_id"], ["demo_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["material_id"], ["materials.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["node_id"], ["map_nodes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["question_id"], ["generated_questions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id", "submission_id", name="uq_node_attempt_submission"),
    )
    op.create_index("ix_node_attempts_session_id", "node_attempts", ["session_id"])
    op.create_index("ix_node_attempts_material_id", "node_attempts", ["material_id"])
    op.create_index("ix_node_attempts_node_id", "node_attempts", ["node_id"])
    op.create_index("ix_node_attempts_question_id", "node_attempts", ["question_id"])
    op.create_index("ix_node_attempts_created_at", "node_attempts", ["created_at"])


def downgrade() -> None:
    op.drop_table("node_attempts")
    op.drop_table("generated_questions")
    op.drop_table("user_exams")
    op.drop_table("exam_courses")
    op.drop_table("exams")
    op.drop_table("courses")

    op.drop_index("ix_materials_share_status", table_name="materials")
    op.drop_index("ix_materials_course_id", table_name="materials")
    op.drop_column("materials", "confirmed_at")
    op.drop_column("materials", "submitted_at")
    op.drop_column("materials", "submitted_by_session_id")
    op.drop_column("materials", "share_status")
    op.drop_column("materials", "course_id")
    op.drop_column("demo_sessions", "current_exam_id")