"""tiết dạy bù đã hẹn của một tiết (nhóm cover): case_periods.makeup_period

Revision ID: cover_0013
Revises: cover_0012
"""

import sqlalchemy as sa
from alembic import op

revision = "cover_0013"
down_revision = "cover_0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("case_periods", sa.Column("makeup_period", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("case_periods", "makeup_period")
