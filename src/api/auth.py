"""Hai endpoint dùng cookie này bắt buộc có header `X-Requested-With`: biểu mẫu từ trang khác không đặt được header, và fetch khác nguồn bị
CORS chặn ở bước preflight, nên trang lạ không gọi thay người dùng được (chống CSRF, cả khi SameSite=none).
"""

from __future__ import annotations

from contextlib import suppress
from datetime import UTC, datetime

from fastapi import APIRouter, Cookie, Depends, Header, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.config import get_settings
from src.core import clock
from src.core.approval_config import ApprovalConfig, get_approval_config
from src.core.auth import CurrentUser, get_current_user, get_token_claims, require_open_login
from src.core.errors import Forbidden, Unauthenticated
from src.core.security import (
    LoginSession,
    TokenClaims,
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    new_login,
    refresh_lifetime,
)
from src.db.base import get_session
from src.db.models import User
from src.services.auth import authenticate, change_password, revoke_login

router = APIRouter(tags=["auth"])

REFRESH_COOKIE = "p069_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth"


class LoginRequest(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=256)
    role: str | None = Field(default=None, min_length=1, max_length=32)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


class SwitchRoleRequest(BaseModel):
    role: str = Field(min_length=1, max_length=32)


class RoleOption(BaseModel):
    role: str
    label: str


class UserOut(BaseModel):
    id: str
    tenant_id: str
    email: str
    name: str
    role: str
    roles: list[RoleOption] = []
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


def _cookie_flags() -> dict:
    s = get_settings()
    secure = s.auth_cookie_secure
    if secure is None:
        secure = s.app_env == "production" or s.auth_cookie_samesite == "none"
    return {"path": REFRESH_COOKIE_PATH, "httponly": True, "secure": secure, "samesite": s.auth_cookie_samesite}


def _set_refresh_cookie(response: Response, user: User, role: str, login: LoginSession) -> None:
    s = get_settings()
    now = datetime.now(UTC)
    token = create_refresh_token(user_id=user.id, tenant_id=user.tenant_id, role=role, login=login, settings=s, now=now)
    # Không đặt max_age = cookie phiên (đóng trình duyệt là hết); token bên trong vẫn có hạn riêng
    max_age = int(refresh_lifetime(login, s, now).total_seconds()) if s.auth_cookie_persistent else None
    response.set_cookie(REFRESH_COOKIE, token, max_age=max_age, **_cookie_flags())


def require_app_request(x_requested_with: str | None = Header(default=None)) -> None:
    """Chống CSRF cho endpoint xác thực bằng cookie: phải có header tùy biến (xem chú thích đầu file)."""
    if not x_requested_with:
        raise Forbidden("Yêu cầu không hợp lệ")


def _issue(response: Response, user: User, role: str, login: LoginSession, cfg: ApprovalConfig) -> LoginResponse:
    _set_refresh_cookie(response, user, role, login)
    token = create_access_token(user_id=user.id, tenant_id=user.tenant_id, role=role, login=login)
    return LoginResponse(access_token=token, user=_out(user, role, cfg))


def client_address(request: Request) -> str:
    return request.client.host if request.client else ""


@router.post("/auth/login", response_model=LoginResponse)
def login(
    body: LoginRequest,
    response: Response,
    session: Session = Depends(get_session),
    cfg: ApprovalConfig = Depends(get_approval_config),
    address: str = Depends(client_address),
) -> LoginResponse:
    user = authenticate(session, body.email, body.password, address)
    role = _pick(user, body.role)
    user.last_login_at = clock.now()
    session.commit()
    return _issue(response, user, role, new_login(password_version=user.password_version), cfg)


@router.post("/auth/change-password", response_model=LoginResponse)
def change_own_password(
    body: ChangePasswordRequest,
    response: Response,
    current: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    cfg: ApprovalConfig = Depends(get_approval_config),
    address: str = Depends(client_address),
) -> LoginResponse:
    """Mọi phiên đã mở của người này kết thúc; trình duyệt gọi nhận ngay một phiên mới, cùng vai trò đang dùng."""
    user = change_password(session, current, body.current_password, body.new_password, address)
    return _issue(response, user, current.role, new_login(password_version=user.password_version), cfg)


@router.post("/auth/switch-role", response_model=LoginResponse)
def switch_role(
    body: SwitchRoleRequest,
    response: Response,
    current: CurrentUser = Depends(get_current_user),
    claims: TokenClaims = Depends(get_token_claims),
    session: Session = Depends(get_session),
    cfg: ApprovalConfig = Depends(get_approval_config),
) -> LoginResponse:
    """Đổi vai trò đang dùng mà không nhập lại mật khẩu (token hiện tại phải còn hiệu lực).

    Cookie làm mới cũng đổi sang vai trò mới (tải lại trang vẫn ở vai trò vừa chọn). Vẫn là phiên đăng nhập cũ: hạn
    tổng giữ nguyên, đăng xuất kết thúc cả token của vai trò mới."""
    user = session.get(User, current.id)
    return _issue(response, user, _pick(user, body.role), claims.login, cfg)


@router.post("/auth/refresh", response_model=LoginResponse, dependencies=[Depends(require_app_request)])
def refresh(
    response: Response,
    session: Session = Depends(get_session),
    cfg: ApprovalConfig = Depends(get_approval_config),
    refresh_cookie: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
) -> LoginResponse:
    """Cấp access token mới từ cookie làm mới (tải lại trang, hoặc access token hết hạn giữa chừng).

    Không có cookie, cookie hết hạn, phiên đã đăng xuất, mật khẩu đã đổi, tài khoản không còn, hoặc vai trò trong cookie không còn là
    vai trò của người này: 401 như chưa đăng nhập. Mỗi lần thành công thay cookie bằng token mới (gia hạn trong hạn tổng của phiên)."""
    if not refresh_cookie:
        raise Unauthenticated("Chưa đăng nhập")
    claims = decode_refresh_token(refresh_cookie)
    user = session.get(User, claims.user_id)
    if user is None or user.tenant_id != claims.tenant_id or claims.role not in user.all_roles:
        raise Unauthenticated("Phiên đăng nhập không còn hiệu lực, hãy đăng nhập lại")
    require_open_login(session, user, claims.login)
    return _issue(response, user, claims.role, claims.login, cfg)


@router.post("/auth/logout", status_code=204, dependencies=[Depends(require_app_request)])
def logout(
    session: Session = Depends(get_session),
    refresh_cookie: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
) -> Response:
    """Kết thúc phiên đăng nhập của cookie: mọi token làm mới và access token của phiên đó nhận 401 từ đây.

    Phiên khác của cùng người vẫn dùng được. Không cần access token; cookie đã hết hạn vẫn kết thúc được phiên của nó."""
    if refresh_cookie:
        with suppress(Unauthenticated):
            revoke_login(session, decode_refresh_token(refresh_cookie, allow_expired=True).login)
    response = Response(status_code=204)
    response.delete_cookie(REFRESH_COOKIE, **_cookie_flags())
    return response


@router.get("/me", response_model=UserOut)
def me(
    current: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    cfg: ApprovalConfig = Depends(get_approval_config),
) -> UserOut:
    return _out(session.get(User, current.id), current.role, cfg)
