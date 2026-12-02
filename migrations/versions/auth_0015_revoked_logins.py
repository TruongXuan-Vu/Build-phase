"""đăng xuất thu hồi phiên đăng nhập: bảng các phiên đã đăng xuất, giữ tới hạn tổng của phiên

Revision ID: auth_0015
Revises: cover_0014

Token phát trước bản này không có mã phiên nên không thu hồi được: máy chủ mới từ chối, mọi người đăng nhập lại một lần.
Hạ cấp xóa bảng: phiên đã đăng xuất mà token chưa hết hạn lại dùng được với mã cũ (mã cũ không kiểm thu hồi).
"""

import sqlalchemy as sa
from alembic import op

revision = "auth_0015"
down_revision = "cover_0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "revoked_logins",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("revoked_logins")
