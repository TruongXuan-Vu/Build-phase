"""bảng substitute_proposals (bố trí người dạy thay, xin miễn, dạy bù)

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "substitute_proposals",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("case_id", sa.String(length=64), nullable=False),
        sa.Column("teacher_id", sa.String(length=64), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("violations", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("exemption_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
        ),
        sa.ForeignKeyConstraint(
            ["teacher_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("case_id", "rank", name="uq_substitute_proposals_case_rank"),
    )
    op.create_index(op.f("ix_substitute_proposals_case_id"), "substitute_proposals", ["case_id"], unique=False)
    op.create_index(op.f("ix_substitute_proposals_teacher_id"), "substitute_proposals", ["teacher_id"], unique=False)
    op.create_index(op.f("ix_substitute_proposals_tenant_id"), "substitute_proposals", ["tenant_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_substitute_proposals_tenant_id"), table_name="substitute_proposals")
    op.drop_index(op.f("ix_substitute_proposals_teacher_id"), table_name="substitute_proposals")
    op.drop_index(op.f("ix_substitute_proposals_case_id"), table_name="substitute_proposals")
    op.drop_table("substitute_proposals")
