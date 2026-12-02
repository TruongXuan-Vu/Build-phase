"""trợ lý: tin nhắn của cuộc trò chuyện liên tục và trí nhớ theo người dùng

Revision ID: assistant_0001
Revises: 0011
"""

import sqlalchemy as sa
from alembic import op

revision = "assistant_0001"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "assistant_messages",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_assistant_messages_owner", "assistant_messages", ["tenant_id", "user_id", "created_at"])
    op.create_table(
        "assistant_memories",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("text", sa.String(300), nullable=False),
        sa.Column("source", sa.String(16), nullable=False, server_default="summary"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_assistant_memories_owner", "assistant_memories", ["tenant_id", "user_id"])


def downgrade() -> None:
    op.drop_index("ix_assistant_memories_owner", table_name="assistant_memories")
    op.drop_table("assistant_memories")
    op.drop_index("ix_assistant_messages_owner", table_name="assistant_messages")
    op.drop_table("assistant_messages")
