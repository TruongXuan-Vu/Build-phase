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
    pass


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
