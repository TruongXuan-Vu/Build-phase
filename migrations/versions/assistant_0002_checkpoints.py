"""Trợ lý: bảng checkpoint của LangGraph (câu hỏi xác nhận còn chờ)

Revision ID: assistant_0002
Revises: cover_0014

Chép từ `MIGRATIONS` của langgraph-checkpoint-postgres 3.2.1 (phiên bản bảng 9), không gọi `setup()` của thư viện khi khởi
động để nhiều worker không cùng chạy DDL. Nâng thư viện mà nó thêm migration thì thêm một revision mới;
`tests/test_assistant/test_chat_threads.py` báo khi lệch.
"""

from alembic import op

revision = "assistant_0002"
down_revision = "cover_0014"
branch_labels = None
depends_on = None

LIBRARY_VERSION = 9

TABLES = {
    "checkpoints": """
        CREATE TABLE checkpoints (
            thread_id TEXT NOT NULL,
            checkpoint_ns TEXT NOT NULL DEFAULT '',
            checkpoint_id TEXT NOT NULL,
            parent_checkpoint_id TEXT,
            type TEXT,
            checkpoint JSONB NOT NULL,
            metadata JSONB NOT NULL DEFAULT '{}',
            PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
        )""",
    "checkpoint_blobs": """
        CREATE TABLE checkpoint_blobs (
            thread_id TEXT NOT NULL,
            checkpoint_ns TEXT NOT NULL DEFAULT '',
            channel TEXT NOT NULL,
            version TEXT NOT NULL,
            type TEXT NOT NULL,
            blob BYTEA,
            PRIMARY KEY (thread_id, checkpoint_ns, channel, version)
        )""",
    "checkpoint_writes": """
        CREATE TABLE checkpoint_writes (
            thread_id TEXT NOT NULL,
            checkpoint_ns TEXT NOT NULL DEFAULT '',
            checkpoint_id TEXT NOT NULL,
            task_id TEXT NOT NULL,
            idx INTEGER NOT NULL,
            channel TEXT NOT NULL,
            type TEXT,
            blob BYTEA NOT NULL,
            task_path TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id, task_id, idx)
        )""",
}


def upgrade() -> None:
    for name, ddl in TABLES.items():
        op.execute(ddl)
        op.create_index(f"{name}_thread_id_idx", name, ["thread_id"])
    op.execute("CREATE TABLE checkpoint_migrations (v INTEGER PRIMARY KEY)")
    op.execute(f"INSERT INTO checkpoint_migrations (v) SELECT generate_series(0, {LIBRARY_VERSION})")


def downgrade() -> None:
    for name in ("checkpoint_migrations", *reversed(TABLES)):
        op.drop_table(name)
