from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Connection, event
from sqlalchemy.orm import Session

from src.core.approval_config import ApprovalConfig
from src.core.auth import CurrentUser
from src.packs.models import Pack


class ReadOnlyToolError(RuntimeError):
    pass


@dataclass(frozen=True)
class ToolContext:
    user: CurrentUser
    cfg: ApprovalConfig
    pack: Pack
    session_factory: Callable[[], Session]

    @contextmanager
    def read_only_session(self) -> Iterator[Session]:
        """Cơ sở dữ liệu chặn ghi: Postgres mở mọi giao dịch ở chế độ READ ONLY, SQLite bật `query_only`. `_only_one_query`
        chặn phần còn lại: các câu lệnh có thể tắt chế độ đó (SET TRANSACTION, BEGIN, COMMIT, PRAGMA, nhiều câu trong một
        chuỗi). Mã cố tình lấy con trỏ của driver để chạy COMMIT rồi BEGIN READ WRITE thì chỉ tài khoản DB riêng chặn được."""
        session = self.session_factory()
        with session.get_bind().connect() as conn, _read_only(conn), session:
            session.bind = conn
            yield session


@contextmanager
def _read_only(conn: Connection) -> Iterator[None]:
    dialect = conn.dialect.name
    if dialect not in ("postgresql", "sqlite"):
        raise RuntimeError(f"Chưa biết cách mở phiên chỉ đọc trên {dialect}")
    event.listen(conn, "before_cursor_execute", _only_one_query)
    if dialect == "postgresql":
        conn.execution_options(postgresql_readonly=True)
        yield
        return
    driver = conn.connection.driver_connection
    driver.execute("PRAGMA query_only = ON")
    try:
        yield
    finally:
        driver.execute("PRAGMA query_only = OFF")


_QUERY = re.compile(r"[\s(]*(?:SELECT|WITH)\b[^;]*", re.IGNORECASE)


def _only_one_query(_conn: Any, _cursor: Any, statement: str, *_: Any) -> None:
    if _QUERY.fullmatch(statement) is None:
        raise ReadOnlyToolError("Trợ lý chỉ được đọc dữ liệu; thao tác ghi phải đi qua nút trên thẻ")


def tool_context(config: Any) -> ToolContext | None:
    if not isinstance(config, dict):
        return None
    ctx = (config.get("configurable") or {}).get("tool_ctx")
    return ctx if isinstance(ctx, ToolContext) else None
