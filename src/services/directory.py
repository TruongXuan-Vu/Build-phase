"""Danh bạ trong trường (T-045): người dùng và cơ sở để giao diện chọn theo TÊN thay vì gõ id.

Dùng cho: chọn người nhận ủy quyền (hiệu trưởng), chọn người thay (người điều phối), chọn cơ sở. Luôn lọc theo tenant
của người gọi. Không trả email hay mật khẩu băm: chỉ những gì cần để hiển thị và chọn.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.approval_config import ApprovalConfig
from src.core.auth import CurrentUser, tenant_select
from src.core.errors import Forbidden
from src.db.models import Campus, User
from src.services.timetable_import import fold

MAX_USERS = 200
DIRECTORY_EXTRA_ROLES = frozenset({"admin"})  # như EXTRA_VIEW_ALL_ROLES ở src/services/cases.py


@dataclass(frozen=True)
class DirectoryEntry:
    id: str
    name: str
    role: str
    roles: tuple[str, ...]
    department: str | None
    campus_id: str | None
    campus_name: str | None


def can_browse(user: CurrentUser, cfg: ApprovalConfig) -> bool:
    """Ai được xem danh bạ: người duyệt, người được ủy quyền, người điều phối, quản trị."""
    allowed = {*cfg.deciding_roles, *cfg.coordinator_roles, *DIRECTORY_EXTRA_ROLES}
    return user.role in allowed


def list_campuses(session: Session, user: CurrentUser) -> list[Campus]:
    return list(session.scalars(tenant_select(Campus, user).order_by(Campus.name, Campus.id)))


def list_users(
    session: Session,
    user: CurrentUser,
    cfg: ApprovalConfig,
    *,
    role: str | None = None,
    q: str | None = None,
    campus_id: str | None = None,
    department: str | None = None,
    limit: int = 50,
) -> list[DirectoryEntry]:
    if not can_browse(user, cfg):
        raise Forbidden("Chỉ người duyệt, người điều phối hoặc quản trị mới xem được danh sách người dùng")
    stmt = tenant_select(User, user)
    if campus_id:
        stmt = stmt.where(User.campus_id == campus_id)
    if department:
        stmt = stmt.where(User.department == department)
    campuses = {c.id: c.name for c in session.scalars(tenant_select(Campus, user))}
    needle = fold(q) if q else ""
    out: list[DirectoryEntry] = []
    # Lọc vai trò và tên trong Python: vai trò phụ nằm trong cột JSON, và tìm tên cần bỏ dấu (một trường ~100 người)
    for u in session.scalars(stmt.order_by(User.name, User.id)):
        roles = tuple(u.all_roles)
        if role and role not in roles:
            continue
        if needle and needle not in fold(u.name):
            continue
        out.append(DirectoryEntry(u.id, u.name, u.role, roles, u.department, u.campus_id, campuses.get(u.campus_id)))
        if len(out) >= min(max(limit, 1), MAX_USERS):
            break
    return out


def names_by_id(session: Session, tenant_id: str, ids: set[str]) -> dict[str, str]:
    if not ids:
        return {}
    rows = session.execute(select(User.id, User.name).where(User.tenant_id == tenant_id, User.id.in_(ids)))
    return {i: n for i, n in rows}
