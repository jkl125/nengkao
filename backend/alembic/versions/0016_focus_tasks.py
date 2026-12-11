"""focus categories/tasks/sessions/segments

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-06
"""
from alembic import op
import sqlalchemy as sa

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "focus_categories",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("session_id", sa.String(length=32), sa.ForeignKey("demo_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("color", sa.String(length=16), nullable=False, server_default="blue"),
        sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_focus_categories_session_id", "focus_categories", ["session_id"])
    op.create_index("ix_focus_categories_archived", "focus_categories", ["archived"])

    op.create_table(
        "focus_tasks",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("session_id", sa.String(length=32), sa.ForeignKey("demo_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category_id", sa.String(length=32), sa.ForeignKey("focus_categories.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("target_minutes", sa.Integer(), nullable=False, server_default="25"),
        sa.Column("exam_id", sa.String(length=32), sa.ForeignKey("exams.id", ondelete="SET NULL"), nullable=True),
        sa.Column("material_id", sa.String(length=32), nullable=True),
        sa.Column("node_id", sa.String(length=32), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
        sa.Column("archived_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_focus_tasks_session_id", "focus_tasks", ["session_id"])
    op.create_index("ix_focus_tasks_category_id", "focus_tasks", ["category_id"])
    op.create_index("ix_focus_tasks_status", "focus_tasks", ["status"])

    op.create_table(
        "focus_sessions",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("session_id", sa.String(length=32), sa.ForeignKey("demo_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("task_id", sa.String(length=32), nullable=True),
        sa.Column("category_id", sa.String(length=32), nullable=True),
        sa.Column("task_title", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("category_name", sa.String(length=40), nullable=False, server_default=""),
        sa.Column("category_color", sa.String(length=16), nullable=False, server_default="blue"),
        sa.Column("mode", sa.String(length=16), nullable=False, server_default="countdown"),
        sa.Column("target_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("ends_at", sa.DateTime(), nullable=True),
        sa.Column("paused_started_at", sa.DateTime(), nullable=True),
        sa.Column("paused_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="running"),
        sa.Column("actual_seconds", sa.Integer(), nullable=True),
        sa.Column("active_key", sa.String(length=32), nullable=True, unique=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_focus_sessions_session_id", "focus_sessions", ["session_id"])
    op.create_index("ix_focus_sessions_task_id", "focus_sessions", ["task_id"])
    op.create_index("ix_focus_sessions_started_at", "focus_sessions", ["started_at"])
    op.create_index("ix_focus_sessions_status", "focus_sessions", ["status"])

    op.create_table(
        "focus_segments",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("focus_session_id", sa.String(length=32), sa.ForeignKey("focus_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False, server_default="start"),
        sa.Column("at", sa.DateTime(), nullable=False),
        sa.Column("meta", sa.JSON(), nullable=False),
    )
    op.create_index("ix_focus_segments_focus_session_id", "focus_segments", ["focus_session_id"])
    op.create_index("ix_focus_segments_at", "focus_segments", ["at"])


def downgrade() -> None:
    op.drop_index("ix_focus_segments_at", table_name="focus_segments")
    op.drop_index("ix_focus_segments_focus_session_id", table_name="focus_segments")
    op.drop_table("focus_segments")
    op.drop_index("ix_focus_sessions_status", table_name="focus_sessions")
    op.drop_index("ix_focus_sessions_started_at", table_name="focus_sessions")
    op.drop_index("ix_focus_sessions_task_id", table_name="focus_sessions")
    op.drop_index("ix_focus_sessions_session_id", table_name="focus_sessions")
    op.drop_table("focus_sessions")
    op.drop_index("ix_focus_tasks_status", table_name="focus_tasks")
    op.drop_index("ix_focus_tasks_category_id", table_name="focus_tasks")
    op.drop_index("ix_focus_tasks_session_id", table_name="focus_tasks")
    op.drop_table("focus_tasks")
    op.drop_index("ix_focus_categories_archived", table_name="focus_categories")
    op.drop_index("ix_focus_categories_session_id", table_name="focus_categories")
    op.drop_table("focus_categories")