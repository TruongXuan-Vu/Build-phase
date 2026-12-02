"""duyệt bởi Ban Giám hiệu không ủy quyền: người duyệt trên ca, xin hủy nghỉ sau duyệt, tiết giữ lại khi duyệt một phần

Bảng `delegations` (0003) giữ nguyên trong DB nhưng không còn dùng.

Revision ID: approval_0001
Revises: 0011
"""

import sqlalchemy as sa
from alembic import op

revision = "approval_0001"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("cases") as batch:
        fk = sa.ForeignKey("users.id", name="fk_cases_approver_id_users")
        batch.add_column(sa.Column("approver_id", sa.String(64), fk, nullable=True))
        batch.add_column(sa.Column("cancel_requested_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("cancel_reason", sa.Text(), nullable=True))
    with op.batch_alter_table("case_periods") as batch:
        batch.add_column(sa.Column("held", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table("case_periods") as batch:
        batch.drop_column("held")
    with op.batch_alter_table("cases") as batch:
        batch.drop_column("cancel_reason")
        batch.drop_column("cancel_requested_at")
        batch.drop_column("approver_id")
