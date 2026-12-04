"""đổi và cấp lại mật khẩu, lần đăng nhập gần nhất, giới hạn dò mật khẩu

Revision ID: auth_0016
Revises: assistant_0002

`users.password_version` tăng mỗi lần mật khẩu đổi; token mang số cũ bị từ chối. Token phát trước bản này coi như số 0 nên
không ai phải đăng nhập lại khi nâng cấp. Hạ cấp: phiên đã kết thúc vì đổi mật khẩu dùng lại được với mã cũ tới khi hết hạn.
"""

import sqlalchemy as sa
from alembic import op

revision = "auth_0016"
down_revision = "assistant_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("password_version", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "login_failures",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("login_name", sa.Text(), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_login_failures_name_at", "login_failures", ["login_name", "at"])
    op.create_index("ix_login_failures_at", "login_failures", ["at"])


def downgrade() -> None:
    op.drop_table("login_failures")
    op.drop_column("users", "last_login_at")
    op.drop_column("users", "password_version")
