"""learning notes, companion profile/events

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-06
"""
from alembic import op
import sqlalchemy as sa

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "learning_notes",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("session_id", sa.String(length=32), sa.ForeignKey("demo_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("material_id", sa.String(length=32), sa.ForeignKey("materials.id", ondelete="CASCADE"), nullable=False),
        sa.Column("node_id", sa.String(length=32), sa.ForeignKey("map_nodes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("page_no", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("quote", sa.Text(), nullable=False, server_default=""),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("kind", sa.String(length=16), nullable=False, server_default="note"),
        sa.Column("ref_type", sa.String(length=16), nullable=False, server_default="node"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_learning_notes_session_id", "learning_notes", ["session_id"])
    op.create_index("ix_learning_notes_material_id", "learning_notes", ["material_id"])
    op.create_index("ix_learning_notes_node_id", "learning_notes", ["node_id"])
    op.create_index("ix_learning_notes_kind", "learning_notes", ["kind"])
    op.create_index("ix_learning_notes_created_at", "learning_notes", ["created_at"])

    op.create_table(
        "companion_profiles",
        sa.Column("session_id", sa.String(length=32), sa.ForeignKey("demo_sessions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("nickname", sa.String(length=32), nullable=False, server_default="小考"),
        sa.Column("appearance", sa.JSON(), nullable=False),
        sa.Column("prefs", sa.JSON(), nullable=False),
        sa.Column("quiet", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("hidden", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )

    op.create_table(
        "companion_events",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("session_id", sa.String(length=32), sa.ForeignKey("demo_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("type", sa.String(length=32), nullable=False, server_default="milestone"),
        sa.Column("dedupe_key", sa.String(length=128), nullable=False),
        sa.Column("meta", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("session_id", "dedupe_key", name="uq_companion_event_dedupe"),
    )
    op.create_index("ix_companion_events_session_id", "companion_events", ["session_id"])
    op.create_index("ix_companion_events_created_at", "companion_events", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_companion_events_created_at", table_name="companion_events")
    op.drop_index("ix_companion_events_session_id", table_name="companion_events")
    op.drop_table("companion_events")
    op.drop_table("companion_profiles")
    op.drop_index("ix_learning_notes_created_at", table_name="learning_notes")
    op.drop_index("ix_learning_notes_kind", table_name="learning_notes")
    op.drop_index("ix_learning_notes_node_id", table_name="learning_notes")
    op.drop_index("ix_learning_notes_material_id", table_name="learning_notes")
    op.drop_index("ix_learning_notes_session_id", table_name="learning_notes")
    op.drop_table("learning_notes")