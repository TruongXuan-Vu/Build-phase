"""Model DB: AuditLog (docs/ontology.md). Các bảng khác thêm ở các nhánh sau."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import JSON, BigInteger, DateTime, Integer, String, event
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


def _now() -> datetime:
    return datetime.now(UTC)


class AuditLog(Base):
    """Nhật ký bất biến: chỉ thêm, không sửa, không xóa (ontology §1).

    Bất biến được ép ở 2 tầng: trigger DB (không đi vòng được bằng SQL thô)
    và listener ORM (báo lỗi sớm, rõ ràng trong code).
    """

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    case_id: Mapped[str | None] = mapped_column(String(64), index=True)
    actor_id: Mapped[str | None] = mapped_column(String(64))  # None = hệ thống
    action: Mapped[str] = mapped_column(String(64))
    tool_result: Mapped[dict | None] = mapped_column(JSON)
    pack_version: Mapped[int | None] = mapped_column(Integer)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuditLogImmutableError(Exception):
    pass


@event.listens_for(AuditLog, "before_update")
def _block_update(*_):
    raise AuditLogImmutableError("AuditLog chỉ được thêm, không được sửa")


@event.listens_for(AuditLog, "before_delete")
def _block_delete(*_):
    raise AuditLogImmutableError("AuditLog chỉ được thêm, không được xóa")
