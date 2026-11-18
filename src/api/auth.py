"""Xác thực: POST /auth/login, POST /auth/switch-role và GET /me (docs/api-contract.md).

Người có nhiều vai trò (T-046): token mang MỘT vai trò đang dùng. Đăng nhập không gửi `role` thì dùng vai trò chính;
`roles` trong phản hồi liệt kê mọi vai trò để màn S0 cho chọn, rồi `POST /auth/switch-role` cấp token cho vai trò khác.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.core.approval_config import ApprovalConfig, get_approval_config
from src.core.auth import CurrentUser, get_current_user
from src.core.errors import Forbidden
from src.core.security import create_access_token
from src.db.base import get_session
from src.db.models import User
from src.services.auth import authenticate

router = APIRouter(tags=["auth"])


class LoginRequest(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=256)
    role: str | None = Field(default=None, min_length=1, max_length=32)  # bỏ trống = vai trò chính


class SwitchRoleRequest(BaseModel):
    role: str = Field(min_length=1, max_length=32)


class RoleOption(BaseModel):
    role: str
    label: str  # tên hiển thị từ pack (khối `roles`), không có thì là chính mã vai trò


class UserOut(BaseModel):
    id: str
    tenant_id: str
    email: str
    name: str
    role: str  # vai trò đang dùng trong phiên
    roles: list[RoleOption] = []  # mọi vai trò của người này, vai trò chính trước
    teacher_id: str | None = None
    department: str | None = None
    campus_id: str | None = None


class LoginResponse(BaseModel):
    access_token: str
    user: UserOut


def _out(user: User, role: str, cfg: ApprovalConfig) -> UserOut:
    return UserOut(
        id=user.id,
        tenant_id=user.tenant_id,
        email=user.email,
        name=user.name,
        role=role,
        roles=[RoleOption(role=r, label=cfg.role_label(r)) for r in user.all_roles],
        teacher_id=user.teacher_id,
        department=user.department,
        campus_id=user.campus_id,
    )


def _pick(user: User, role: str | None) -> str:
    if role is None:
        return user.role
    if role not in user.all_roles:
        raise Forbidden("Tài khoản này không có vai trò đã chọn")
    return role


def _issue(user: User, role: str, cfg: ApprovalConfig) -> LoginResponse:
    token = create_access_token(user_id=user.id, tenant_id=user.tenant_id, role=role)
    return LoginResponse(access_token=token, user=_out(user, role, cfg))


@router.post("/auth/login", response_model=LoginResponse)
def login(
    body: LoginRequest,
    session: Session = Depends(get_session),
    cfg: ApprovalConfig = Depends(get_approval_config),
) -> LoginResponse:
    user = authenticate(session, body.email, body.password)
    return _issue(user, _pick(user, body.role), cfg)


@router.post("/auth/switch-role", response_model=LoginResponse)
def switch_role(
    body: SwitchRoleRequest,
    current: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    cfg: ApprovalConfig = Depends(get_approval_config),
) -> LoginResponse:
    """Đổi vai trò đang dùng mà không nhập lại mật khẩu (token hiện tại phải còn hiệu lực)."""
    user = session.get(User, current.id)
    return _issue(user, _pick(user, body.role), cfg)


@router.get("/me", response_model=UserOut)
def me(
    current: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    cfg: ApprovalConfig = Depends(get_approval_config),
) -> UserOut:
    return _out(session.get(User, current.id), current.role, cfg)
