"""Model DB: User, AuditLog (docs/ontology.md). Các bảng khác thêm ở các nhánh sau."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import JSON, BigInteger, DateTime, Integer, String, event
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


def _now() -> datetime:
    return datetime.now(UTC)


class User(Base):
    """Tài khoản đăng nhập (ontology §1).

    - `role` là chuỗi tự do (vai trò chưa chốt); quyền khai báo ở route qua `require_roles(...)`.
    - `tenant_id` cùng kiểu và có index như `audit_log.tenant_id`. Chưa có FK vì bảng
      `tenant` chưa tồn tại; thêm FK cùng migration tạo bảng đó.
    - `email` duy nhất toàn hệ thống vì login chỉ nhận {email, password} (client không gửi tenant_id).
      Lưu chữ thường.
    """

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(32))
    teacher_id: Mapped[str | None] = mapped_column(String(64))
    # Tổ chuyên môn (ontology: Teacher.department). Tổ trưởng chỉ thấy/duyệt đơn cùng tổ.
    department: Mapped[str | None] = mapped_column(String(64))
    # Cơ sở làm việc; đơn của người này mang campus_id này. Hiệu trưởng thường để trống (cấp trường).
    # Chưa có FK vì bảng `campuses` thêm ở nhánh campuses-delegations (migration thêm khóa ngoại ở đó).
    campus_id: Mapped[str | None] = mapped_column(String(64), index=True)
    password_hash: Mapped[str] = mapped_column(String(255))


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
