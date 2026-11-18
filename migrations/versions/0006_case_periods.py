"""bố trí dạy thay theo từng tiết: timetable_slots, case_periods, substitute_proposals.case_period_id

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "timetable_slots",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("teacher_id", sa.String(length=64), nullable=False),
        sa.Column("class_id", sa.String(length=32), nullable=False),
        sa.Column("subject", sa.String(length=64), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("period", sa.Integer(), nullable=False),
        sa.Column("room", sa.String(length=32), nullable=True),
        sa.CheckConstraint("period >= 1", name="ck_timetable_slots_period"),
        sa.CheckConstraint("weekday BETWEEN 1 AND 6", name="ck_timetable_slots_weekday"),
        sa.ForeignKeyConstraint(["teacher_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_timetable_slots_tenant_id"), "timetable_slots", ["tenant_id"], unique=False)
    op.create_index(
        "ix_timetable_slots_teacher_weekday_period",
        "timetable_slots",
        ["teacher_id", "weekday", "period"],
        unique=False,
    )
    op.create_table(
        "case_periods",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("case_id", sa.String(length=64), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("slot_id", sa.String(length=64), nullable=True),
        sa.Column("class_id", sa.String(length=32), nullable=True),
        sa.Column("subject", sa.String(length=64), nullable=True),
        sa.Column("period", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("makeup_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"]),
        sa.ForeignKeyConstraint(["slot_id"], ["timetable_slots.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("case_id", "date", "slot_id", name="uq_case_periods_case_date_slot"),
    )
    op.create_index(op.f("ix_case_periods_case_id"), "case_periods", ["case_id"], unique=False)
    op.create_index(op.f("ix_case_periods_tenant_id"), "case_periods", ["tenant_id"], unique=False)
    op.create_index("ix_case_periods_date_period", "case_periods", ["date", "period"], unique=False)

    op.add_column("substitute_proposals", sa.Column("case_period_id", sa.String(length=64), nullable=True))
    op.create_foreign_key(
        "substitute_proposals_case_period_id_fkey", "substitute_proposals", "case_periods", ["case_period_id"], ["id"]
    )
    op.create_index(
        op.f("ix_substitute_proposals_case_period_id"), "substitute_proposals", ["case_period_id"], unique=False
    )

    # Dữ liệu cũ (bố trí trọn ca): mỗi ca đã duyệt có MỘT tiết đại diện, trạng thái suy từ trạng thái ca; các bản ghi
    # bố trí cũ gắn vào tiết đó. Ca chưa duyệt không có tiết (tiết sinh khi duyệt).
    op.execute(
        "INSERT INTO case_periods (id, tenant_id, case_id, date, status, created_at) "
        "SELECT replace(gen_random_uuid()::text, '-', ''), tenant_id, id, date_from, "
        "CASE state WHEN 'awaiting_substitute' THEN 'open' WHEN 'substitute_assigned' THEN 'assigned' "
        "WHEN 'exemption_requested' THEN 'exemption_requested' WHEN 'makeup_pending' THEN 'makeup' ELSE 'done' END, "
        "now() FROM cases WHERE state IN ('awaiting_substitute', 'substitute_assigned', 'exemption_requested', "
        "'makeup_pending', 'completed')"
    )
    op.execute(
        "UPDATE substitute_proposals SET case_period_id = "
        "(SELECT cp.id FROM case_periods cp WHERE cp.case_id = substitute_proposals.case_id)"
    )

    # rank đếm theo tiết: bỏ ràng buộc theo ca, thêm ràng buộc theo tiết
    op.drop_constraint("uq_substitute_proposals_case_rank", "substitute_proposals", type_="unique")
    op.create_unique_constraint(
        "uq_substitute_proposals_period_rank", "substitute_proposals", ["case_period_id", "rank"]
    )


def downgrade() -> None:
    # Về bố trí trọn ca: rank lại phải duy nhất trong ca. Với ca đã chia nhiều tiết thì hai tiết có thể cùng rank,
    # nên đánh lại rank theo thứ tự tạo trong ca trước khi đặt ràng buộc.
    op.drop_constraint("uq_substitute_proposals_period_rank", "substitute_proposals", type_="unique")
    op.execute(
        "UPDATE substitute_proposals sp SET rank = r.n FROM ("
        "SELECT id, row_number() OVER (PARTITION BY case_id ORDER BY created_at, id) AS n FROM substitute_proposals"
        ") r WHERE sp.id = r.id"
    )
    op.create_unique_constraint("uq_substitute_proposals_case_rank", "substitute_proposals", ["case_id", "rank"])
    op.drop_index(op.f("ix_substitute_proposals_case_period_id"), table_name="substitute_proposals")
    op.drop_constraint("substitute_proposals_case_period_id_fkey", "substitute_proposals", type_="foreignkey")
    op.drop_column("substitute_proposals", "case_period_id")
    op.drop_index("ix_case_periods_date_period", table_name="case_periods")
    op.drop_index(op.f("ix_case_periods_tenant_id"), table_name="case_periods")
    op.drop_index(op.f("ix_case_periods_case_id"), table_name="case_periods")
    op.drop_table("case_periods")
    op.drop_index("ix_timetable_slots_teacher_weekday_period", table_name="timetable_slots")
    op.drop_index(op.f("ix_timetable_slots_tenant_id"), table_name="timetable_slots")
    op.drop_table("timetable_slots")
