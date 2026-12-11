"""exam ownership/visibility + assistant messages

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-04

Compatibility notes:
- Existing demo exams named 考研数学 / 高等数学 (with 演示 descriptions) become public.
- Any other existing exam is kept, never deleted. It becomes personal with owner_session_id NULL
  ("legacy unowned"): only a session that already has a UserExam row for it can see/edit it.
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("exams", sa.Column("owner_session_id", sa.String(length=32), nullable=True))
    op.add_column(
        "exams",
        sa.Column("visibility", sa.String(length=16), nullable=False, server_default="personal"),
    )
    op.create_index("ix_exams_owner_session_id", "exams", ["owner_session_id"])
    op.create_index("ix_exams_visibility", "exams", ["visibility"])

    # Seed/demo exams are public. User-created exams remain personal (owner unknown -> legacy unowned).
    op.execute(
        "UPDATE exams SET visibility='public', owner_session_id=NULL "
        "WHERE name IN ('考研数学','高等数学') AND description LIKE '%演示%'"
    )

    op.create_table(
        "assistant_messages",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("session_id", sa.String(length=32), nullable=False),
        sa.Column("material_id", sa.String(length=32), nullable=False),
        sa.Column("node_id", sa.String(length=32), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("citations", sa.JSON(), nullable=True),
        sa.Column("supported", sa.Boolean(), nullable=True),
        sa.Column("model", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["session_id"], ["demo_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["material_id"], ["materials.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["node_id"], ["map_nodes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_assistant_messages_session_id", "assistant_messages", ["session_id"])
    op.create_index("ix_assistant_messages_material_id", "assistant_messages", ["material_id"])
    op.create_index("ix_assistant_messages_node_id", "assistant_messages", ["node_id"])
    op.create_index("ix_assistant_messages_created_at", "assistant_messages", ["created_at"])


def downgrade() -> None:
    op.drop_table("assistant_messages")
    op.drop_index("ix_exams_visibility", table_name="exams")
    op.drop_index("ix_exams_owner_session_id", table_name="exams")
    op.drop_column("exams", "visibility")
    op.drop_column("exams", "owner_session_id")