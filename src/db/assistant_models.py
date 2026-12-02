"""Bảng của Trợ lý: tin nhắn của cuộc trò chuyện liên tục và trí nhớ theo người dùng (docs/ui-v2.md, "Bổ sung").

Tách khỏi src/db/models.py để gộp nhánh dễ; vẫn dùng chung `Base`, nên `Base.metadata.create_all` thấy hai bảng này
khi module được import (router src/api/assistant.py import nó; migrations/env.py cũng import).

- `AssistantMessage`: mỗi người dùng MỘT cuộc trò chuyện (không có "phiên mới"). `role`: user | assistant | summary
  (tin "Đã tóm tắt trao đổi trước <ngày>" thay cho các tin đã tóm tắt vào trí nhớ).
- `AssistantMemory`: các điều ngắn trợ lý nhớ về người dùng; người dùng xem, xóa từng điều hoặc quên hết.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import DateTime, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


def _now() -> datetime:
    return datetime.now(UTC)


class AssistantMessage(Base):
    __tablename__ = "assistant_messages"
    __table_args__ = (Index("ix_assistant_messages_owner", "tenant_id", "user_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64))
    user_id: Mapped[str] = mapped_column(String(64))
    role: Mapped[str] = mapped_column(String(16))  # user | assistant | summary
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AssistantMemory(Base):
    __tablename__ = "assistant_memories"
    __table_args__ = (Index("ix_assistant_memories_owner", "tenant_id", "user_id"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64))
    user_id: Mapped[str] = mapped_column(String(64))
    text: Mapped[str] = mapped_column(String(300))
    source: Mapped[str] = mapped_column(String(16), default="summary")  # summary (tóm tắt tự động)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
