"""Khóa lạc quan: mọi thao tác ghi trên Case mang `version`.

Lệch version -> 409 version_conflict, để hai người thao tác cùng lúc không ghi đè nhau.
Mỗi lần ghi thành công tăng version thêm 1 (xem docs/api-contract.md, Quy ước chung).
"""

from __future__ import annotations

from src.core.errors import ValidationFailed, VersionConflict


def check_version(current: int, provided: int) -> None:
    if provided != current:
        raise VersionConflict(f"Phiên bản đã đổi (hiện tại {current}, bạn gửi {provided}); tải lại rồi thử lại")


def next_version(current: int) -> int:
    return current + 1


def parse_if_match(header: str | None) -> int:
    """Đọc header `If-Match` (dùng cho DELETE); chấp nhận `3` hoặc `"3"`."""
    if header is None or not header.strip():
        raise ValidationFailed("Thiếu header If-Match", fields=["If-Match"])
    raw = header.strip().strip('"')
    if not raw.isdigit():
        raise ValidationFailed("If-Match phải là số phiên bản", fields=["If-Match"])
    return int(raw)
