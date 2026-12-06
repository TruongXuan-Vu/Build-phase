"""Lưu lý do nội bộ của thay đổi dữ liệu trường."""

import sqlalchemy as sa
from alembic import op

revision = "datachange_0017"
down_revision = "auth_0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("data_changes", sa.Column("reason", sa.String(500), nullable=True))


def downgrade() -> None:
    op.drop_column("data_changes", "reason")
