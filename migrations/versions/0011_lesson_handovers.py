"""ghi chú bàn giao bài dạy theo từng tiết (từ giáo án của người xin nghỉ)

Revision ID: 0011
Revises: 0010
"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "lesson_handovers",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("case_id", sa.String(64), sa.ForeignKey("cases.id"), nullable=False),
        sa.Column("case_period_id", sa.String(64), sa.ForeignKey("case_periods.id"), nullable=False, unique=True),
        sa.Column("lesson_title", sa.String(300), nullable=True),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("homework", sa.Text(), nullable=True),
        sa.Column("remarks", sa.Text(), nullable=True),
        sa.Column("source", sa.String(16), nullable=False, server_default="manual"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by", sa.String(64), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("updated_by", sa.String(64), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_lesson_handovers_tenant_id", "lesson_handovers", ["tenant_id"])
    op.create_index("ix_lesson_handovers_case_id", "lesson_handovers", ["case_id"])


def downgrade() -> None:
    op.drop_index("ix_lesson_handovers_case_id", table_name="lesson_handovers")
    op.drop_index("ix_lesson_handovers_tenant_id", table_name="lesson_handovers")
    op.drop_table("lesson_handovers")
