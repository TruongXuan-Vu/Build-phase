"""thay đổi dữ liệu trường sau khi nạp: đề xuất, áp dụng, hoàn tác (nhóm datachange)

Revision ID: datachange_0001
Revises: 0011
"""

import sqlalchemy as sa
from alembic import op

revision = "datachange_0001"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "data_changes",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="proposed"),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("source_text", sa.String(500), nullable=True),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("diff", sa.JSON(), nullable=False),
        sa.Column("checks", sa.JSON(), nullable=False),
        sa.Column("undo", sa.JSON(), nullable=True),
        sa.Column("notified", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by", sa.String(64), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("applied_by", sa.String(64), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_by", sa.String(64), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_data_changes_tenant_id", "data_changes", ["tenant_id"])
    op.create_index("ix_data_changes_tenant_status", "data_changes", ["tenant_id", "status"])


def downgrade() -> None:
    op.drop_index("ix_data_changes_tenant_status", table_name="data_changes")
    op.drop_index("ix_data_changes_tenant_id", table_name="data_changes")
    op.drop_table("data_changes")
