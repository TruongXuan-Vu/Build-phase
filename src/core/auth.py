"""Dependency xác thực/phân quyền cho FastAPI.

Quyền khai báo ngay trên route, không có bảng quyền nơi khác. Vai trò của pack đọc qua `require_config_roles`
(tên vai trò lấy từ ApprovalConfig lúc request); `require_roles` cho chỗ chỉ cần tên cố định:

    @router.post("/cases/{id}/decision")
    def decide(user: CurrentUser = Depends(require_roles("dept_head", "principal"))): ...

`tenant_id` luôn lấy từ token (qua `CurrentUser`), client không bao giờ gửi.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from src.core.approval_config import ApprovalConfig, get_approval_config
from src.core.errors import Forbidden, Unauthenticated
from src.core.security import decode_access_token
from src.db.base import get_session
from src.db.models import User

# auto_error=False: thiếu header/sai scheme do ta ném Unauthenticated theo định dạng lỗi chung
_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    id: str
    tenant_id: str
    email: str
    name: str
    role: str
    teacher_id: str | None
    department: str | None = None
    campus_id: str | None = None


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: Session = Depends(get_session),
) -> CurrentUser:
    if credentials is None or not credentials.credentials:
        raise Unauthenticated("Thiếu token đăng nhập")
    claims = decode_access_token(credentials.credentials)

    user = session.get(User, claims.user_id)
    if user is None:
        raise Unauthenticated("Tài khoản không tồn tại")
    if user.tenant_id != claims.tenant_id:
        raise Forbidden("Sai tenant")
    if claims.role not in user.all_roles:
        # Vai trò trong token không còn là vai trò của người này (đã đổi sau khi cấp token): buộc đăng nhập lại
        raise Unauthenticated("Token không còn hiệu lực, hãy đăng nhập lại")
    return CurrentUser(
        id=user.id,
        tenant_id=user.tenant_id,
        email=user.email,
        name=user.name,
        role=claims.role,  # vai trò ĐANG DÙNG trong phiên (người nhiều vai trò chọn ở màn S0)
        teacher_id=user.teacher_id,
        department=user.department,
        campus_id=user.campus_id,
    )


def require_roles(*roles: str, denied: Mapping[str, str] | None = None) -> Callable[..., CurrentUser]:
    """Dependency cho phép các vai trò nêu tên; vai trò khác nhận 403.

    Tên vai trò là chuỗi tự do (chưa chốt), không đối chiếu với danh sách cố định.
    `denied` cho phép nêu lý do riêng cho một vai trò bị chặn (vd hiệu trưởng xin nghỉ ngoài hệ thống).
    """
    if not roles or not all(isinstance(r, str) and r for r in roles):
        raise ValueError("require_roles cần ít nhất một tên vai trò (chuỗi không rỗng)")
    allowed = frozenset(roles)
    reasons = dict(denied or {})

    def dependency(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if user.role not in allowed:
            raise Forbidden(reasons.get(user.role, "Vai trò không được phép thực hiện thao tác này"))
        return user

    dependency.allowed_roles = allowed  # type: ignore[attr-defined]  # để test/tài liệu liệt kê quyền của route
    return dependency


def require_config_roles(
    allowed: Callable[[ApprovalConfig], Iterable[str]],
    *,
    denied: Callable[[ApprovalConfig], Mapping[str, str]] | None = None,
) -> Callable[..., CurrentUser]:
    """Như `require_roles` nhưng vai trò đọc từ ApprovalConfig (pack) tại thời điểm request, không viết cứng ở import.

    `allowed(cfg)` trả các vai trò được phép; `denied(cfg)` trả {vai trò: lý do} cho vai trò bị chặn có lý do riêng.
    Đổi tên vai trò chỉ cần sửa pack YAML. Danh sách rỗng (vd pack doanh nghiệp không có luồng bố trí người thay) thì
    mọi vai trò đều nhận 403. Test thay cấu hình bằng `app.dependency_overrides[get_approval_config]`.
    """

    def dependency(
        user: CurrentUser = Depends(get_current_user), config: ApprovalConfig = Depends(get_approval_config)
    ) -> CurrentUser:
        if user.role not in frozenset(allowed(config)):
            reasons = denied(config) if denied else {}
            raise Forbidden(reasons.get(user.role, "Vai trò không được phép thực hiện thao tác này"))
        return user

    return dependency


def tenant_select(model: type, user: CurrentUser) -> Select:
    """`select(model)` đã lọc theo tenant của người dùng; mọi truy vấn dữ liệu nên bắt đầu từ đây."""
    return select(model).where(model.tenant_id == user.tenant_id)
