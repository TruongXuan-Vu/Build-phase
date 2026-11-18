"""thời khóa biểu có khoảng hiệu lực; một tiết nhiều giáo viên; chỉ mục tra cứu theo lớp

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Mỗi học kỳ (hoặc lần chỉnh) có một bản thời khóa biểu riêng. Dòng cũ coi như hiệu lực từ rất xa, không hết hạn.
    op.add_column(
        "timetable_slots",
        sa.Column("valid_from", sa.Date(), nullable=False, server_default=sa.text("'1970-01-01'")),
    )
    op.add_column("timetable_slots", sa.Column("valid_to", sa.Date(), nullable=True))
    # Một tiết của một lớp có thể có NHIỀU giáo viên (KHTN, LS&ĐL: mỗi người một dòng cùng lớp, thứ, tiết); mỗi
    # (giáo viên, lớp, thứ, tiết) chỉ một dòng trong một bản thời khóa biểu. Nếu dữ liệu cũ có dòng trùng thì tạo
    # ràng buộc sẽ lỗi, cần xóa dòng thừa trước.
    op.create_unique_constraint(
        "uq_timetable_slots_teacher_class_week_period_from",
        "timetable_slots",
        ["tenant_id", "teacher_id", "class_id", "weekday", "period", "valid_from"],
    )
    op.create_check_constraint(
        "ck_timetable_slots_valid_range", "timetable_slots", "valid_to IS NULL OR valid_to >= valid_from"
    )
    op.create_index(
        "ix_timetable_slots_class_weekday_period", "timetable_slots", ["tenant_id", "class_id", "weekday", "period"]
    )
    op.create_index("ix_timetable_slots_weekday_period", "timetable_slots", ["tenant_id", "weekday", "period"])


def downgrade() -> None:
    op.drop_index("ix_timetable_slots_weekday_period", table_name="timetable_slots")
    op.drop_index("ix_timetable_slots_class_weekday_period", table_name="timetable_slots")
    op.drop_constraint("ck_timetable_slots_valid_range", "timetable_slots", type_="check")
    op.drop_constraint("uq_timetable_slots_teacher_class_week_period_from", "timetable_slots", type_="unique")
    op.drop_column("timetable_slots", "valid_to")
    op.drop_column("timetable_slots", "valid_from")
