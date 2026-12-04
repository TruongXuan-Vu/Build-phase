from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from src.core import role_rules as rules
from src.core.approval_config import ApprovalConfig, get_approval_config
from src.core.auth import CurrentUser, require_config_roles
from src.db.base import get_session
from src.services import auth as svc

router = APIRouter(tags=["accounts"])

ACCOUNT_ADMIN = require_config_roles(rules.data_admin_roles)


class AccountOut(BaseModel):
    id: str
    name: str
    role_labels: list[str]
    department: str | None
    email: str
    last_login_at: datetime | None


class NewPasswordOut(BaseModel):
    password: str


@router.get("/accounts", response_model=list[AccountOut])
def accounts(
    admin: CurrentUser = Depends(ACCOUNT_ADMIN),
    session: Session = Depends(get_session),
    cfg: ApprovalConfig = Depends(get_approval_config),
) -> list[AccountOut]:
    return [
        AccountOut(
            id=u.id,
            name=u.name,
            role_labels=[cfg.role_label(r) for r in u.all_roles],
            department=u.department,
            email=u.email,
            last_login_at=u.last_login_at,
        )
        for u in svc.list_accounts(session, admin)
    ]


@router.post("/users/{user_id}/reset-password", response_model=NewPasswordOut)
def reset_password(
    user_id: str, admin: CurrentUser = Depends(ACCOUNT_ADMIN), session: Session = Depends(get_session)
) -> NewPasswordOut:
    """Máy chủ tạo mật khẩu và chỉ trả một lần; mọi phiên của người đó kết thúc, các lần nhập sai được xóa."""
    return NewPasswordOut(password=svc.reset_password(session, admin, user_id))
