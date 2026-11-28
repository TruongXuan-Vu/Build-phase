"""Xác thực: POST /auth/login, /auth/switch-role, /auth/refresh, /auth/logout và GET /me (docs/api-contract.md).

Người có nhiều vai trò (T-046): token mang MỘT vai trò đang dùng. Đăng nhập không gửi `role` thì dùng vai trò chính;
`roles` trong phản hồi liệt kê mọi vai trò để màn S0 cho chọn, rồi `POST /auth/switch-role` cấp token cho vai trò khác.

Giữ đăng nhập qua tải lại trang: access token vẫn chỉ nằm trong bộ nhớ của trang (trả trong body như cũ). Đăng nhập và
đổi vai trò đặt thêm cookie httpOnly `p069_refresh` (JavaScript không đọc được, chỉ gửi tới /api/v1/auth) chứa token làm
mới. Trang tải lại gọi POST /auth/refresh để lấy access token mới; POST /auth/logout xóa cookie. Hai endpoint dùng
cookie này bắt buộc có header `X-Requested-With`: biểu mẫu từ trang khác không đặt được header, và fetch khác nguồn bị
CORS chặn ở bước preflight, nên trang lạ không gọi thay người dùng được (chống CSRF, cả khi SameSite=none).
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Cookie, Depends, Header, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.config import get_settings
from src.core.approval_config import ApprovalConfig, get_approval_config
from src.core.auth import CurrentUser, get_current_user
from src.core.errors import Forbidden, Unauthenticated
from src.core.security import (
    RefreshClaims,
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    refresh_lifetime,
)
from src.db.base import get_session
from src.db.models import User
from src.services.auth import authenticate

router = APIRouter(tags=["auth"])

REFRESH_COOKIE = "p069_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth"  # cookie không đi kèm các lời gọi API khác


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


def _cookie_flags() -> dict:
    s = get_settings()
    secure = s.auth_cookie_secure
    if secure is None:  # tự chọn: production hoặc SameSite=none thì chỉ gửi qua HTTPS
        secure = s.app_env == "production" or s.auth_cookie_samesite == "none"
    return {"path": REFRESH_COOKIE_PATH, "httponly": True, "secure": secure, "samesite": s.auth_cookie_samesite}


def _set_refresh_cookie(response: Response, user: User, role: str, session_started: datetime | None = None) -> None:
    """Đặt (hoặc thay) cookie token làm mới. `session_started` giữ nguyên qua các lần làm mới để phiên có hạn tổng."""
    s = get_settings()
    now = datetime.now(UTC)
    started = session_started or now
    token = create_refresh_token(
        user_id=user.id, tenant_id=user.tenant_id, role=role, session_started=started, settings=s, now=now
    )
    # Không đặt max_age = cookie phiên (đóng trình duyệt là hết); token bên trong vẫn có hạn riêng
    max_age = int(refresh_lifetime(started, s, now).total_seconds()) if s.auth_cookie_persistent else None
    response.set_cookie(REFRESH_COOKIE, token, max_age=max_age, **_cookie_flags())


def _refresh_claims(cookie: str | None) -> RefreshClaims | None:
    """Token làm mới trong cookie nếu còn dùng được; không có hoặc hỏng thì None (không ném lỗi)."""
    if not cookie:
        return None
    try:
        return decode_refresh_token(cookie)
    except Unauthenticated:
        return None


def require_app_request(x_requested_with: str | None = Header(default=None)) -> None:
    """Chống CSRF cho endpoint xác thực bằng cookie: phải có header tùy biến (xem chú thích đầu file)."""
    if not x_requested_with:
        raise Forbidden("Yêu cầu không hợp lệ")


def _issue(user: User, role: str, cfg: ApprovalConfig) -> LoginResponse:
    token = create_access_token(user_id=user.id, tenant_id=user.tenant_id, role=role)
    return LoginResponse(access_token=token, user=_out(user, role, cfg))


@router.post("/auth/login", response_model=LoginResponse)
def login(
    body: LoginRequest,
    response: Response,
    session: Session = Depends(get_session),
    cfg: ApprovalConfig = Depends(get_approval_config),
) -> LoginResponse:
    user = authenticate(session, body.email, body.password)
    role = _pick(user, body.role)
    _set_refresh_cookie(response, user, role)
    return _issue(user, role, cfg)


@router.post("/auth/switch-role", response_model=LoginResponse)
def switch_role(
    body: SwitchRoleRequest,
    response: Response,
    current: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    cfg: ApprovalConfig = Depends(get_approval_config),
    refresh_cookie: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
) -> LoginResponse:
    """Đổi vai trò đang dùng mà không nhập lại mật khẩu (token hiện tại phải còn hiệu lực).

    Cookie làm mới cũng đổi sang vai trò mới (tải lại trang vẫn ở vai trò vừa chọn); hạn tổng của phiên giữ nguyên."""
    user = session.get(User, current.id)
    role = _pick(user, body.role)
    old = _refresh_claims(refresh_cookie)
    started = old.session_started if old is not None and old.user_id == user.id else None
    _set_refresh_cookie(response, user, role, started)
    return _issue(user, role, cfg)


@router.post("/auth/refresh", response_model=LoginResponse, dependencies=[Depends(require_app_request)])
def refresh(
    response: Response,
    session: Session = Depends(get_session),
    cfg: ApprovalConfig = Depends(get_approval_config),
    refresh_cookie: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
) -> LoginResponse:
    """Cấp access token mới từ cookie làm mới (tải lại trang, hoặc access token hết hạn giữa chừng).

    Không có cookie, cookie hết hạn, tài khoản không còn, hoặc vai trò trong cookie không còn là vai trò của người này:
    401 như chưa đăng nhập. Mỗi lần thành công thay cookie bằng token mới (gia hạn trong hạn tổng của phiên)."""
    if not refresh_cookie:
        raise Unauthenticated("Chưa đăng nhập")
    claims = decode_refresh_token(refresh_cookie)
    user = session.get(User, claims.user_id)
    if user is None or user.tenant_id != claims.tenant_id or claims.role not in user.all_roles:
        raise Unauthenticated("Phiên đăng nhập không còn hiệu lực, hãy đăng nhập lại")
    _set_refresh_cookie(response, user, claims.role, claims.session_started)
    return _issue(user, claims.role, cfg)


@router.post("/auth/logout", status_code=204, dependencies=[Depends(require_app_request)])
def logout() -> Response:
    """Xóa cookie làm mới. Không cần token: đăng xuất khi access token đã hết hạn vẫn phải xóa được cookie."""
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
