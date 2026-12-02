"""Gộp 4 nhánh migration của backend v2 (duyệt, phân công, trợ lý, sửa dữ liệu) thành một head.

Revision ID: 0012
Revises: approval_0001, cover_0013, assistant_0001, datachange_0001
"""

revision = "0012"
down_revision = ("approval_0001", "cover_0013", "assistant_0001", "datachange_0001")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
