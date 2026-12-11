"""materials / material_pages / map_nodes / map_edges + demo_sessions.current_material_id

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-03
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("demo_sessions", sa.Column("current_material_id", sa.String(length=32), nullable=True))

    op.create_table(
        "materials",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("session_id", sa.String(length=32), nullable=False),
        sa.Column("filename", sa.String(length=256), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("extraction_method", sa.String(length=32), nullable=False, server_default="sample"),
        sa.Column("is_real_ai", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="ok"),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["session_id"], ["demo_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_materials_session_id", "materials", ["session_id"])
    op.create_index("ix_materials_sha256", "materials", ["sha256"])
    op.create_index("ix_materials_created_at", "materials", ["created_at"])

    op.create_table(
        "material_pages",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("material_id", sa.String(length=32), nullable=False),
        sa.Column("page_no", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["material_id"], ["materials.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_material_pages_material_id", "material_pages", ["material_id"])

    op.create_table(
        "map_nodes",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("material_id", sa.String(length=32), nullable=False),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=128), nullable=False),
        sa.Column("ability_goal", sa.String(length=256), nullable=False),
        sa.Column("page_no", sa.Integer(), nullable=False),
        sa.Column("evidence_quote", sa.Text(), nullable=True),
        sa.Column("evidence_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("legacy_point_id", sa.String(length=32), nullable=True),
        sa.Column("is_new", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["material_id"], ["materials.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_map_nodes_material_id", "map_nodes", ["material_id"])

    op.create_table(
        "map_edges",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("material_id", sa.String(length=32), nullable=False),
        sa.Column("from_node_id", sa.String(length=32), nullable=False),
        sa.Column("to_node_id", sa.String(length=32), nullable=False),
        sa.Column("suggested", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("confirmed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(["material_id"], ["materials.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_map_edges_material_id", "map_edges", ["material_id"])


def downgrade() -> None:
    op.drop_table("map_edges")
    op.drop_table("map_nodes")
    op.drop_table("material_pages")
    op.drop_table("materials")
    op.drop_column("demo_sessions", "current_material_id")