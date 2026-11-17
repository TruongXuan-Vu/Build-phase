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
    op.execute(
        "INSERT INTO campuses (id, tenant_id, name) "
        "SELECT DISTINCT ON (campus_id) campus_id, tenant_id, campus_id FROM users WHERE campus_id IS NOT NULL "
        "ON CONFLICT (id) DO NOTHING"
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
