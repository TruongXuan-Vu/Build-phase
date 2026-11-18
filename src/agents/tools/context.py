"""Ngữ cảnh cho tool của agent: AI đang hỏi, pack nào, và một phiên DB CHỈ ĐỌC.

Danh tính người dùng KHÔNG BAO GIỜ lấy từ tham số do LLM sinh: route đặt `ToolContext` vào
`config["configurable"]["tool_ctx"]`, act_node đọc từ đó. Không có ngữ cảnh (gọi graph không qua API) thì tool trả lỗi
tường minh thay vì đoán người dùng.

Chặn ghi ở code (T-021): `read_only_session()` gắn listener `before_flush` ném `ReadOnlyToolError` nếu có bất kỳ
thay đổi nào chờ ghi, và luôn rollback khi đóng. Một tool lỡ gọi hàm ghi của service cũng không ghi được gì.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Session

from src.core.approval_config import ApprovalConfig
from src.core.auth import CurrentUser
from src.packs.models import Pack


class ReadOnlyToolError(RuntimeError):
    """Tool của agent định ghi vào DB: bị chặn (agent chỉ đọc; ghi đi qua nút trên thẻ)."""


@dataclass(frozen=True)
class ToolContext:
    user: CurrentUser
    cfg: ApprovalConfig
    pack: Pack
    session_factory: Callable[[], Session]

    @contextmanager
    def read_only_session(self) -> Iterator[Session]:
        session = self.session_factory()

        def _block(sess: Session, *_: Any) -> None:
            if sess.new or sess.dirty or sess.deleted:
                raise ReadOnlyToolError("Trợ lý chỉ được đọc dữ liệu; thao tác ghi phải đi qua nút trên thẻ")

        event.listen(session, "before_flush", _block)
        try:
            yield session
        finally:
            try:
                session.rollback()
            finally:
                event.remove(session, "before_flush", _block)
                session.close()


def tool_context(config: Any) -> ToolContext | None:
    if not isinstance(config, dict):
        return None
    ctx = (config.get("configurable") or {}).get("tool_ctx")
    return ctx if isinstance(ctx, ToolContext) else None
