"""lời nhờ dạy thay tiết chưa gấp (nhóm cover)

Revision ID: cover_0012
Revises: 0011
"""

import sqlalchemy as sa
from alembic import op

revision = "cover_0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cover_requests",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("case_id", sa.String(64), sa.ForeignKey("cases.id"), nullable=False),
        sa.Column("case_period_id", sa.String(64), sa.ForeignKey("case_periods.id"), nullable=False),
        sa.Column("teacher_id", sa.String(64), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("requested_by", sa.String(64), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_cover_requests_tenant_id", "cover_requests", ["tenant_id"])
    op.create_index("ix_cover_requests_case_id", "cover_requests", ["case_id"])
    op.create_index("ix_cover_requests_case_period_id", "cover_requests", ["case_period_id"])
    op.create_index("ix_cover_requests_teacher_status", "cover_requests", ["tenant_id", "teacher_id", "status"])
    # Mỗi tiết tối đa một lời nhờ đang chờ
    op.create_index(
        "uq_cover_requests_one_pending_per_period",
        "cover_requests",
        ["case_period_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
        sqlite_where=sa.text("status = 'pending'"),
    )


def downgrade() -> None:
    op.drop_index("uq_cover_requests_one_pending_per_period", table_name="cover_requests")
    op.drop_index("ix_cover_requests_teacher_status", table_name="cover_requests")
    op.drop_index("ix_cover_requests_case_period_id", table_name="cover_requests")
    op.drop_index("ix_cover_requests_case_id", table_name="cover_requests")
    op.drop_index("ix_cover_requests_tenant_id", table_name="cover_requests")
    op.drop_table("cover_requests")
