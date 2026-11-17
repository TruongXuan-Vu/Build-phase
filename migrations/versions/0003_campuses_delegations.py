"""bảng campuses và delegations, khóa ngoại users.campus_id

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "campuses",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_campuses_tenant_id"), "campuses", ["tenant_id"], unique=False)
    op.create_table(
        "delegations",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("principal_id", sa.String(length=64), nullable=False),
        sa.Column("delegate_id", sa.String(length=64), nullable=False),
        sa.Column("campus_id", sa.String(length=64), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["campus_id"],
            ["campuses.id"],
        ),
        sa.ForeignKeyConstraint(
            ["delegate_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["principal_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_delegations_campus_id"), "delegations", ["campus_id"], unique=False)
    op.create_index(op.f("ix_delegations_delegate_id"), "delegations", ["delegate_id"], unique=False)
    op.create_index(op.f("ix_delegations_tenant_id"), "delegations", ["tenant_id"], unique=False)
    # users.campus_id đã có từ migration 0002 nhưng chưa có khóa ngoại. Dữ liệu dev đã seed trước đó có thể mang
    # campus_id chưa có dòng campuses; tạo dòng còn thiếu (tên tạm = id) để thêm khóa ngoại không lỗi.
    # `campuses.id` là khóa chính nên campus_id duy nhất TOÀN CỤC: một campus_id chỉ thuộc về một tenant. Nếu dữ liệu cũ
    # dùng cùng một campus_id ở nhiều tenant thì không có cách chọn tenant đúng mà không gán nhầm cơ sở, nên dừng và báo
    # (thay vì để DISTINCT ON chọn ngẫu nhiên một tenant). Khi đó đổi campus_id của một trong các tenant rồi chạy lại.
    shared = (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT campus_id FROM users WHERE campus_id IS NOT NULL "
                "GROUP BY campus_id HAVING COUNT(DISTINCT tenant_id) > 1 ORDER BY campus_id"
            )
        )
        .scalars()
        .all()
    )
    if shared:
        raise RuntimeError(
            "users.campus_id dùng chung giữa nhiều tenant (campus_id phải duy nhất toàn cục): "
            + ", ".join(shared)
            + ". Đổi campus_id của một trong các tenant rồi chạy lại migration."
        )
    op.execute(
        "INSERT INTO campuses (id, tenant_id, name) "
        "SELECT DISTINCT campus_id, tenant_id, campus_id FROM users WHERE campus_id IS NOT NULL"
    )
    op.create_foreign_key("users_campus_id_fkey", "users", "campuses", ["campus_id"], ["id"])


def downgrade() -> None:
    op.drop_constraint("users_campus_id_fkey", "users", type_="foreignkey")
    op.drop_index(op.f("ix_delegations_tenant_id"), table_name="delegations")
    op.drop_index(op.f("ix_delegations_delegate_id"), table_name="delegations")
    op.drop_index(op.f("ix_delegations_campus_id"), table_name="delegations")
    op.drop_table("delegations")
    op.drop_index(op.f("ix_campuses_tenant_id"), table_name="campuses")
    op.drop_table("campuses")
