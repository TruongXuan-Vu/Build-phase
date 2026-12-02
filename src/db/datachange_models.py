"""Model DB của nhóm "datachange": thay đổi dữ liệu trường sau khi nạp (go-production).

Tách file riêng để gộp nhánh dễ; src/db/models.py chỉ import để đăng ký bảng vào metadata.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


def _now() -> datetime:
    return datetime.now(UTC)


class DataChange(Base):
    """Một thay đổi dữ liệu trường do quản trị soạn (thường qua Trợ lý): xem trước, áp dụng, hoàn tác.

    `kind`: reassign (đổi giáo viên dạy một lớp-môn) | move_period (đổi tiết) | add_teacher (thêm giáo viên).
    `status`: proposed -> applied | discarded; applied -> reverted (chỉ trước ngày hiệu lực `effective_from`).
    `params` là đầu vào đã chuẩn hóa; `diff` là các dòng Trước/Sau; `checks` là kết quả kiểm tra trùng giờ, định mức.
    `undo` ghi đủ để hoàn tác: dòng thời khóa biểu đã tạo, dòng đã đóng (valid_to cũ), dòng đã sửa tại chỗ (giá trị cũ),
    người dùng đã tạo. `notified` là id giáo viên liên quan được báo khi áp dụng.
    """

    __tablename__ = "data_changes"
    __table_args__ = (Index("ix_data_changes_tenant_status", "tenant_id", "status"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(16), default="proposed")
    effective_from: Mapped[date] = mapped_column(Date)
    source_text: Mapped[str | None] = mapped_column(String(500))
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    diff: Mapped[list] = mapped_column(JSON, default=list)
    checks: Mapped[dict] = mapped_column(JSON, default=dict)
    undo: Mapped[dict | None] = mapped_column(JSON)
    notified: Mapped[list] = mapped_column(JSON, default=list)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    applied_by: Mapped[str | None] = mapped_column(String(64), ForeignKey("users.id"))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_by: Mapped[str | None] = mapped_column(String(64), ForeignKey("users.id"))  # người hoàn tác hoặc bỏ
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
