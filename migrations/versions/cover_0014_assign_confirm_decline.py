"""phân công dạy thay có xác nhận / từ chối (nhóm cover): bỏ lời nhờ (cover_requests), thêm hạn trả lời vào bản ghi
bố trí, và chặn hai giờ dạy bù cùng lớp cùng lúc

Revision ID: cover_0014
Revises: 0012

Tổ trưởng PHÂN CÔNG chứ không "nhờ": phân công có hiệu lực ngay (substitute_proposals assigned). Tiết ngày khác thì
người được phân công xác nhận, hoặc từ chối kèm lý do trước `respond_by`. Bảng cover_requests bỏ đi; lời nhờ còn chờ
(nếu có) không chuyển sang được nên bị xóa cùng bảng (tổ trưởng phân công lại).
"""

import sqlalchemy as sa
from alembic import op

revision = "cover_0014"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("substitute_proposals", sa.Column("respond_by", sa.DateTime(timezone=True), nullable=True))
    op.add_column("substitute_proposals", sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("substitute_proposals", sa.Column("decline_reason", sa.Text(), nullable=True))
    op.create_index(
        "uq_case_periods_class_makeup_slot",
        "case_periods",
        ["tenant_id", "class_id", "makeup_date", "makeup_period"],
        unique=True,
        postgresql_where=sa.text("status = 'makeup' AND makeup_period IS NOT NULL"),
        sqlite_where=sa.text("status = 'makeup' AND makeup_period IS NOT NULL"),
    )
    op.drop_index("uq_cover_requests_one_pending_per_period", table_name="cover_requests")
    op.drop_index("ix_cover_requests_teacher_status", table_name="cover_requests")
    op.drop_index("ix_cover_requests_case_period_id", table_name="cover_requests")
    op.drop_index("ix_cover_requests_case_id", table_name="cover_requests")
    op.drop_index("ix_cover_requests_tenant_id", table_name="cover_requests")
    op.drop_table("cover_requests")


def downgrade() -> None:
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
    op.create_index(
        "uq_cover_requests_one_pending_per_period",
        "cover_requests",
        ["case_period_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
        sqlite_where=sa.text("status = 'pending'"),
    )
    op.drop_index("uq_case_periods_class_makeup_slot", table_name="case_periods")
    op.drop_column("substitute_proposals", "decline_reason")
    op.drop_column("substitute_proposals", "confirmed_at")
    op.drop_column("substitute_proposals", "respond_by")
