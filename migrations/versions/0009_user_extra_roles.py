"""người dùng có nhiều vai trò (chọn vai trò ở màn S0)

Revision ID: 0009
Revises: 0008
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Vai trò phụ ngoài `role` (vai trò chính). Trống = chỉ có vai trò chính, nên dữ liệu cũ không cần sửa.
    op.add_column("users", sa.Column("extra_roles", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "extra_roles")
