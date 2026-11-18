"""Ủy quyền duyệt đơn (Quy trình v2): hiệu trưởng ủy cho thành viên BGH theo cơ sở, trong một khoảng ngày.

Hiệu lực = chưa thu hồi và valid_from <= hôm nay <= valid_to (tính cả hai đầu, giờ Việt Nam).
Tạo và thu hồi đều ghi AuditLog trong cùng giao dịch (service chỉ flush, tầng gọi commit). Thu hồi dùng UPDATE có
điều kiện `revoked_at IS NULL` nên hai lần thu hồi đồng thời chỉ một lần thắng (lần kia 409, không ghi audit).
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from src.core import clock
from src.core.approval_config import ApprovalConfig, get_approval_config
from src.core.auth import CurrentUser, tenant_select
from src.core.errors import Forbidden, InvalidTransition, NotFound, ValidationFailed
from src.db.models import Campus, Delegation, User
from src.services.audit import record_audit


def _cfg(config: ApprovalConfig | None) -> ApprovalConfig:
    return config or get_approval_config()


def is_effective(d: Delegation, today: date | None = None) -> bool:
    today = today or clock.today()
    return d.revoked_at is None and d.valid_from <= today <= d.valid_to


def delegated_campuses(session: Session, user_id: str, tenant_id: str, today: date | None = None) -> dict[str, str]:
    """{campus_id: principal_id} của các ủy quyền đang hiệu lực mà `user_id` đang giữ.

    Chỉ ủy quyền hiệu lực hôm nay mới vào kết quả (đã hết hạn hoặc bị thu hồi thì không, nên không chặn ủy quyền mới).
    Nhiều ủy quyền hiệu lực chồng nhau cho cùng một cơ sở là hợp lệ: chỉ cần một cái là duyệt được; `principal_id`
    trả về (dùng cho `acting_for` trong audit) là của ủy quyền bắt đầu sớm nhất, trùng ngày bắt đầu thì theo `id`,
    để kết quả luôn xác định. Quy tắc này do code quy định; tài liệu chỉ nêu hiệu lực (docs/api-contract.md).
    """
    today = today or clock.today()
    rows = session.scalars(
        select(Delegation)
        .where(
            Delegation.tenant_id == tenant_id,
            Delegation.delegate_id == user_id,
            Delegation.revoked_at.is_(None),
            Delegation.valid_from <= today,
            Delegation.valid_to >= today,
        )
        .order_by(Delegation.valid_from, Delegation.id)
    )
    out: dict[str, str] = {}
    for d in rows:
        out.setdefault(d.campus_id, d.principal_id)  # đã sắp theo (valid_from, id): lấy cái đầu tiên
    return out


def has_any_delegation(session: Session, user_id: str, tenant_id: str, campus_id: str) -> bool:
    """Từng có ủy quyền (kể cả đã hết hạn hoặc bị thu hồi) cho cơ sở này? Dùng để báo 403 thay vì 404."""
    return (
        session.scalars(
            select(Delegation.id).where(
                Delegation.tenant_id == tenant_id,
                Delegation.delegate_id == user_id,
                Delegation.campus_id == campus_id,
            )
        ).first()
        is not None
    )


def create_delegation(
    session: Session,
    user: CurrentUser,
    *,
    delegate_id: str,
    campus_id: str,
    valid_from: date,
    valid_to: date,
    config: ApprovalConfig | None = None,
) -> Delegation:
    cfg = _cfg(config)
    if user.role != cfg.approver_role:
        raise Forbidden("Chỉ hiệu trưởng được ủy quyền duyệt đơn")
    if not cfg.allow_delegation:
        raise Forbidden("Cấu hình hiện tại không cho phép ủy quyền duyệt")
    if valid_to < valid_from:
        raise ValidationFailed("valid_to phải không trước valid_from", fields=["valid_to"])
    delegate = session.scalars(select(User).where(User.id == delegate_id, User.tenant_id == user.tenant_id)).first()
    if delegate is None or delegate.role != cfg.delegate_role:
        raise ValidationFailed(
            f"Chỉ ủy quyền được cho thành viên có vai trò '{cfg.delegate_role}' của trường", fields=["delegate_id"]
        )
    campus = session.scalars(select(Campus).where(Campus.id == campus_id, Campus.tenant_id == user.tenant_id)).first()
    if campus is None:
        raise ValidationFailed("Cơ sở không tồn tại", fields=["campus_id"])

    d = Delegation(
        id=uuid.uuid4().hex,
        tenant_id=user.tenant_id,
        principal_id=user.id,
        delegate_id=delegate_id,
        campus_id=campus_id,
        valid_from=valid_from,
        valid_to=valid_to,
    )
    session.add(d)
    session.flush()
    record_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        action="delegation.create",
        tool_result=_audit_detail(d),
        pack_version=cfg.pack_version,
    )
    return d


def list_delegations(
    session: Session, user: CurrentUser, *, active: bool | None = None, config: ApprovalConfig | None = None
) -> list[Delegation]:
    """Hiệu trưởng xem tất cả của tenant; thành viên được ủy quyền chỉ xem của mình; vai trò khác 403."""
    cfg = _cfg(config)
    q = tenant_select(Delegation, user)
    if user.role == cfg.approver_role:
        pass
    elif user.role == cfg.delegate_role:
        q = q.where(Delegation.delegate_id == user.id)
    else:
        raise Forbidden("Vai trò không được xem ủy quyền")
    rows = list(session.scalars(q.order_by(Delegation.valid_from.desc(), Delegation.id)))
    if active is None:
        return rows
    today = clock.today()
    return [d for d in rows if is_effective(d, today) == active]


def revoke_delegation(
    session: Session, user: CurrentUser, delegation_id: str, config: ApprovalConfig | None = None
) -> Delegation:
    cfg = _cfg(config)
    if user.role != cfg.approver_role:
        raise Forbidden("Chỉ hiệu trưởng được thu hồi ủy quyền")
    d = session.scalars(tenant_select(Delegation, user).where(Delegation.id == delegation_id)).first()
    if d is None:
        raise NotFound("Không tìm thấy ủy quyền")
    if d.revoked_at is not None:
        raise InvalidTransition("Ủy quyền này đã được thu hồi")
    # UPDATE có điều kiện: hai người thu hồi cùng lúc (cả hai vừa đọc revoked_at là NULL) thì chỉ một người khớp dòng.
    # Người thua (rowcount 0) nhận 409 và KHÔNG ghi audit, nên chỉ có đúng một dòng `delegation.revoke`.
    result = session.execute(
        update(Delegation)
        .where(Delegation.id == delegation_id, Delegation.tenant_id == user.tenant_id, Delegation.revoked_at.is_(None))
        .values(revoked_at=clock.now())
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        raise InvalidTransition("Ủy quyền này đã được thu hồi")
    session.refresh(d)
    record_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        action="delegation.revoke",
        tool_result=_audit_detail(d),
        pack_version=cfg.pack_version,
    )
    return d


def _audit_detail(d: Delegation) -> dict[str, Any]:
    return {
        "delegation_id": d.id,
        "principal_id": d.principal_id,
        "delegate_id": d.delegate_id,
        "campus_id": d.campus_id,
        "valid_from": d.valid_from.isoformat(),
        "valid_to": d.valid_to.isoformat(),
    }
