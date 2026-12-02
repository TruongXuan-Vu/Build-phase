"""Mã cuộc trò chuyện suy ra từ người dùng; bảng checkpoint do alembic tạo khớp với thư viện đang cài."""

import importlib.util
from pathlib import Path

from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.postgres.base import BasePostgresSaver

from src.agents.graph import build_graph
from src.services import chat_threads
from src.services.chat_threads import session_id_for

MIGRATION = Path(__file__).resolve().parents[2] / "migrations/versions/assistant_0002_checkpoints.py"


def test_session_id_is_fixed_per_user_and_never_shared():
    # Giá trị ghi cứng: đổi cách tính thì client đang giữ session_id cũ nhận 404 sau khi triển khai.
    assert session_id_for("t1", "u1") == "a3e1c509f62a5a7e99ca171b7f25547b"
    ids = {session_id_for(*who) for who in [("t1", "u1"), ("t2", "u1"), ("t1", "u2"), ("t1u", "1"), ("t", "1u1")]}
    assert len(ids) == 5


def test_checkpoint_tables_match_the_installed_library():
    spec = importlib.util.spec_from_file_location("assistant_0002", MIGRATION)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    assert len(BasePostgresSaver.MIGRATIONS) - 1 == migration.LIBRARY_VERSION, "thư viện có migration mới: thêm revision alembic"


async def test_without_postgres_confirmations_stay_in_memory():
    graph = build_graph()
    async with chat_threads.persist(graph, "sqlite:///khong-dung.db") as persistent:
        assert persistent is False and isinstance(graph.checkpointer, MemorySaver)
