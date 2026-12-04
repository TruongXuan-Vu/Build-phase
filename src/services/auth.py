from __future__ import annotations

from datetime import UTC, datetime, timedelta
from math import ceil

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core import clock
from src.core.auth import CurrentUser, tenant_select
from src.core.errors import Forbidden, NotFound, TooManyAttempts, Unauthenticated, ValidationFailed
from src.core.labels import to_vn
from src.core.security import (
    LoginSession,
    dummy_password_hash,
    hash_password,
    login_hard_stop,
    new_password,
    verify_password,
)
from src.db.models import LoginFailure, RevokedLogin, User
from src.services.audit import record_audit

_BAD_CREDENTIALS = "Email hoặc mật khẩu không đúng"
MIN_PASSWORD_LENGTH = 10
FAILURE_WINDOW = timedelta(minutes=15)
FAILURES_PER_ADDRESS = 5
FAILURES_ANYWHERE = 20


def normalize_email(email: str) -> str:
    return email.strip().lower()


def _lock_login_name(session: Session, login_name: str) -> None:
    """Các lần thử cùng một tên đăng nhập chạy lần lượt tới khi commit, nên gửi cùng lúc không vượt được giới hạn."""
    if session.get_bind().dialect.name == "postgresql":
        session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"login:{login_name}", 0))))


def _require_attempts_left(session: Session, login_name: str, address: str) -> None:
    now = clock.now()
    anywhere = session.scalars(
        select(LoginFailure)
        .where(LoginFailure.login_name == login_name, LoginFailure.at > now - FAILURE_WINDOW)
        .order_by(LoginFailure.at.desc())
    ).all()
    here = [f for f in anywhere if f.address == address]
    limits = ((here, FAILURES_PER_ADDRESS), (anywhere, FAILURES_ANYWHERE))
    blocked_until = [to_vn(failures[n - 1].at) + FAILURE_WINDOW for failures, n in limits if len(failures) >= n]
    if blocked_until:
        minutes = ceil((max(blocked_until) - now) / timedelta(minutes=1))
        raise TooManyAttempts(f"Bạn nhập sai quá nhiều lần. Bạn thử lại sau {minutes} phút.")


def _record_failure(session: Session, login_name: str, address: str) -> None:
    expired = select(LoginFailure.id).where(LoginFailure.at <= clock.now() - FAILURE_WINDOW)
    session.execute(delete(LoginFailure).where(LoginFailure.id.in_(expired.with_for_update(skip_locked=True))))
    session.add(LoginFailure(login_name=login_name, address=address, at=clock.now()))
    session.commit()


def _user_with_password(session: Session, email: str, password: str, address: str) -> User | None:
    """Đúng thì trả người dùng và giữ khóa tên đăng nhập tới khi người gọi commit; sai thì ghi một lần sai và trả None."""
    login_name = normalize_email(email)
    _lock_login_name(session, login_name)
    _require_attempts_left(session, login_name, address)
    user = session.scalars(
        select(User).where(User.email == login_name).execution_options(populate_existing=True)
    ).first()
    password_ok = verify_password(user.password_hash if user else dummy_password_hash(), password)
    if user is None or not password_ok:
        _record_failure(session, login_name, address)
        return None
    session.execute(delete(LoginFailure).where(LoginFailure.login_name == login_name, LoginFailure.address == address))
    return user


def authenticate(session: Session, email: str, password: str, address: str) -> User:
    """Người gọi phải commit: chưa commit thì lần đăng nhập này chưa xóa các lần sai trước đó."""
    user = _user_with_password(session, email, password, address)
    if user is None:
        raise Unauthenticated(_BAD_CREDENTIALS)
    return user


def _replace_password(session: Session, user: User, password: str, *, actor_id: str, action: str) -> None:
    user.password_hash = hash_password(password)
    user.password_version += 1
    record_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=actor_id,
        action=action,
        tool_result={"user_id": user.id, "name": user.name},
    )


def change_password(session: Session, current: CurrentUser, old: str, new: str, address: str) -> User:
    if len(new) < MIN_PASSWORD_LENGTH:
        raise ValidationFailed(f"Mật khẩu mới cần ít nhất {MIN_PASSWORD_LENGTH} ký tự", fields=["new_password"])
    if new == old:
        raise ValidationFailed("Mật khẩu mới phải khác mật khẩu hiện tại", fields=["new_password"])
    user = _user_with_password(session, current.email, old, address)
    if user is None:
        raise ValidationFailed("Mật khẩu hiện tại không đúng", fields=["current_password"])
    _replace_password(session, user, new, actor_id=user.id, action="account.change_password")
    session.commit()
    return user


def list_accounts(session: Session, admin: CurrentUser) -> list[User]:
    return list(session.scalars(tenant_select(User, admin).order_by(User.name, User.id)))


def reset_password(session: Session, admin: CurrentUser, user_id: str) -> str:
    if user_id == admin.id:
        raise Forbidden("Mật khẩu của chính bạn thì đổi bằng mục Đổi mật khẩu ở menu tài khoản")
    user = session.scalars(tenant_select(User, admin).where(User.id == user_id)).first()
    if user is None:
        raise NotFound("Không tìm thấy tài khoản")
    login_name = normalize_email(user.email)
    _lock_login_name(session, login_name)
    session.refresh(user)
    password = new_password()
    _replace_password(session, user, password, actor_id=admin.id, action="account.reset_password")
    session.execute(delete(LoginFailure).where(LoginFailure.login_name == login_name))
    session.commit()
    return password


def revoke_login(session: Session, login: LoginSession) -> None:
    session.execute(delete(RevokedLogin).where(RevokedLogin.expires_at <= datetime.now(UTC)))
    session.add(RevokedLogin(id=login.id, expires_at=login_hard_stop(login)))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
