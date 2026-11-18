"""Ủy quyền duyệt đơn (Quy trình v2): POST/GET/DELETE /api/v1/delegations.

Người duyệt (approver_role trong pack, vd hiệu trưởng) tạo, xem tất cả và thu hồi; vai trò được ủy quyền (delegate_role, vd BGH) chỉ xem ủy quyền của mình.
`tenant_id` luôn lấy từ token. Thu hồi bằng đặt `revoked_at`, không xóa dòng.
"""

from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.core import clock
from src.core import role_rules as rules
from src.core.approval_config import ApprovalConfig, get_approval_config
from src.core.auth import CurrentUser, require_config_roles
from src.db.base import get_session
from src.db.models import Delegation
from src.services import delegations as svc

router = APIRouter(prefix="/delegations", tags=["delegations"])

# Vai trò đọc từ pack (PACK_PATH) tại thời điểm request: tạo/thu hồi = approver_role; xem = approver_role + delegate_role
APPROVER = require_config_roles(rules.approver_roles)
APPROVER_OR_DELEGATE = require_config_roles(rules.deciding_roles)


class DelegationCreate(BaseModel):
    delegate_id: str = Field(min_length=1, max_length=64)
    campus_id: str = Field(min_length=1, max_length=64)
    valid_from: date
    valid_to: date


class DelegationOut(BaseModel):
    id: str
    tenant_id: str
    principal_id: str
    delegate_id: str
    campus_id: str
    valid_from: date
    valid_to: date
    revoked_at: datetime | None
    active: bool  # đang hiệu lực hôm nay (chưa thu hồi và nằm trong khoảng ngày)


def _out(d: Delegation) -> DelegationOut:
    return DelegationOut(
        id=d.id,
        tenant_id=d.tenant_id,
        principal_id=d.principal_id,
        delegate_id=d.delegate_id,
        campus_id=d.campus_id,
        valid_from=d.valid_from,
        valid_to=d.valid_to,
        revoked_at=d.revoked_at,
        active=svc.is_effective(d, clock.today()),
    )


@router.post("", response_model=DelegationOut, status_code=201)
def create_delegation(
    body: DelegationCreate,
    user: CurrentUser = Depends(APPROVER),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> DelegationOut:
    d = svc.create_delegation(session, user, config=config, **body.model_dump())
    session.commit()
    return _out(d)


@router.get("", response_model=list[DelegationOut])
def list_delegations(
    active: bool | None = None,
    user: CurrentUser = Depends(APPROVER_OR_DELEGATE),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> list[DelegationOut]:
    return [_out(d) for d in svc.list_delegations(session, user, active=active, config=config)]


@router.delete("/{delegation_id}", response_model=DelegationOut)
def revoke_delegation(
    delegation_id: str,
    user: CurrentUser = Depends(APPROVER),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> DelegationOut:
    d = svc.revoke_delegation(session, user, delegation_id, config)
    session.commit()
    return _out(d)
