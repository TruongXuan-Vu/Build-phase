from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core.errors import Unauthenticated
from src.core.security import LoginSession, dummy_password_hash, login_hard_stop, verify_password
from src.db.models import RevokedLogin, User

_BAD_CREDENTIALS = "Email hoặc mật khẩu không đúng"


def normalize_email(email: str) -> str:
    return email.strip().lower()


def authenticate(session: Session, email: str, password: str) -> User:
    user = session.scalars(select(User).where(User.email == normalize_email(email))).first()
    password_ok = verify_password(user.password_hash if user else dummy_password_hash(), password)
    if user is None or not password_ok:
        raise Unauthenticated(_BAD_CREDENTIALS)
    return user


def revoke_login(session: Session, login: LoginSession) -> None:
    session.execute(delete(RevokedLogin).where(RevokedLogin.expires_at <= datetime.now(UTC)))
    session.add(RevokedLogin(id=login.id, expires_at=login_hard_stop(login)))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
