"""mỗi tiết tối đa một bản ghi bố trí đang hiệu lực (chỉ mục duy nhất một phần)

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

ACTIVE = sa.text("status IN ('assigned', 'exemption_requested')")


def upgrade() -> None:
    # Dữ liệu cũ đã thỏa: trước khi bố trí theo tiết mỗi ca chỉ có một bản ghi hiệu lực, và migration 0006 gắn nó vào
    # đúng một tiết đại diện. Nếu có dữ liệu vi phạm thì tạo chỉ mục sẽ lỗi, cần thả bản ghi thừa trước.
    op.create_index(
        "uq_substitute_proposals_one_active_per_period",
        "substitute_proposals",
        ["case_period_id"],
        unique=True,
        postgresql_where=ACTIVE,
    )


def downgrade() -> None:
    op.drop_index("uq_substitute_proposals_one_active_per_period", table_name="substitute_proposals")
