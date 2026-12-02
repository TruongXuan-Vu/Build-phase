from __future__ import annotations

import asyncio
import json
import logging
import uuid
import weakref
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import psycopg
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from psycopg_pool import AsyncConnectionPool
from sqlalchemy import make_url

from src.services.chat_stream import pending_confirmation

logger = logging.getLogger("ai20k.chat_threads")

MAX_CHECKPOINT_CONNECTIONS = 5
MAX_RUNNING_TURNS = 15

_locks: weakref.WeakValueDictionary[str, asyncio.Lock] = weakref.WeakValueDictionary()
_lock_pool: AsyncConnectionPool | None = None


def session_id_for(tenant_id: str, user_id: str) -> str:
    """Mỗi người một cuộc trò chuyện. Mã suy ra từ người dùng nên không cần lưu, và giống nhau ở mọi tiến trình."""
    return uuid.uuid5(uuid.NAMESPACE_OID, json.dumps(["chat", tenant_id, user_id])).hex


@asynccontextmanager
async def persist(agent: Any, database_url: str) -> AsyncIterator[bool]:
    """Postgres: câu hỏi còn chờ và khóa theo thread nằm ở cơ sở dữ liệu, dùng chung giữa các tiến trình. Cơ sở dữ liệu
    khác (SQLite): giữ nguyên trong bộ nhớ, mất khi khởi động lại và chỉ đúng với một worker. Trả về có lưu bền hay không.

    Khóa có bể kết nối riêng: mỗi lượt giữ một kết nối tới khi trả lời xong, dùng chung bể thì các lượt đang giữ khóa có
    thể chiếm hết kết nối mà checkpointer cần để đi tiếp."""
    global _lock_pool
    url = make_url(database_url)
    if url.get_backend_name() != "postgresql":
        yield False
        return
    dsn = url.set(drivername="postgresql").render_as_string(hide_password=False)
    async with _pool(dsn, MAX_CHECKPOINT_CONNECTIONS, autocommit=True) as checkpoints, _pool(dsn, MAX_RUNNING_TURNS) as locks:
        in_memory = agent.checkpointer
        agent.checkpointer = AsyncPostgresSaver(checkpoints, serde=JsonPlusSerializer(allowed_msgpack_modules=None))
        _lock_pool = locks
        try:
            yield True
        finally:
            agent.checkpointer = in_memory
            _lock_pool = None


def _pool(dsn: str, max_size: int, *, autocommit: bool = False) -> AsyncConnectionPool:
    return AsyncConnectionPool(
        dsn,
        min_size=0,
        max_size=max_size,
        open=False,
        kwargs={"autocommit": autocommit},
        check=AsyncConnectionPool.check_connection,
    )


@asynccontextmanager
async def turn(agent: Any, session_id: str) -> AsyncIterator[None]:
    """Một thread chạy một lượt tại một thời điểm. Xong lượt mà không còn câu hỏi chờ thì xóa checkpoint: lượt sau đặt lại
    state từ đầu, nên giữ lại chỉ là lưu thừa lời nhắn và kết quả tra cứu của người dùng."""
    async with _exclusive(session_id):
        yield
        try:
            if await pending_confirmation(agent, session_id) is None:
                await agent.checkpointer.adelete_thread(session_id)
        except Exception:
            logger.exception("FAILED xóa checkpoint session=%s", session_id)


@asynccontextmanager
async def _exclusive(session_id: str) -> AsyncIterator[None]:
    async with _locks.setdefault(session_id, asyncio.Lock()):
        if _lock_pool is None:
            yield
            return
        async with _lock_pool.connection() as conn:
            await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"chat:{session_id}",))
            try:
                yield
            finally:
                try:
                    await conn.rollback()
                except psycopg.Error:
                    logger.exception("FAILED nhả khóa session=%s (mất kết nối thì Postgres đã tự nhả)", session_id)
