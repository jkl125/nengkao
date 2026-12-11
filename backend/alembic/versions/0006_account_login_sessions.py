"""account login sessions

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-04

旧 0005 账号把 DemoSession.token 同时当作登录 Cookie；本迁移把浏览器登录凭据
拆到 account_logins，并轮转所有已绑定账号的数据会话 token，使旧账号 Cookie
失效（数据不丢失）。访客未绑定账号的 token 保持不变。
"""
import datetime
import secrets

from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "account_logins",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("account_id", sa.String(length=32), nullable=False),
        sa.Column("token", sa.String(length=64), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["account_id"], ["user_accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_account_logins_account_id", "account_logins", ["account_id"])
    op.create_index("ix_account_logins_token", "account_logins", ["token"], unique=True)

    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT session_id FROM user_accounts")).fetchall()
    for (session_id,) in rows:
        conn.execute(
            sa.text("UPDATE demo_sessions SET token = :token WHERE id = :id"),
            {"token": secrets.token_hex(24), "id": session_id},
        )


def downgrade() -> None:
    op.drop_index("ix_account_logins_token", table_name="account_logins")
    op.drop_index("ix_account_logins_account_id", table_name="account_logins")
    op.drop_table("account_logins")