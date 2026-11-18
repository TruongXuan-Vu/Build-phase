"""lịch kiểm tra của lớp (cảnh báo khi tiết cần dạy thay trùng giờ kiểm tra, pack warn_on_exam)

Revision ID: 0010
Revises: 0009
"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "exam_slots",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("class_id", sa.String(32), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("period", sa.Integer(), nullable=False),
        sa.Column("subject", sa.String(64), nullable=True),
        sa.Column("kind", sa.String(32), nullable=False, server_default="scheduled_exam"),
        sa.CheckConstraint("period >= 1", name="ck_exam_slots_period"),
        sa.UniqueConstraint("tenant_id", "class_id", "date", "period", name="uq_exam_slots_class_date_period"),
    )
    op.create_index("ix_exam_slots_tenant_date", "exam_slots", ["tenant_id", "date"])


def downgrade() -> None:
    op.drop_index("ix_exam_slots_tenant_date", table_name="exam_slots")
    op.drop_table("exam_slots")
