"""Đăng nhập: kiểm tra email + mật khẩu, trả User. Lỗi không cho biết email hay mật khẩu sai."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.errors import Unauthenticated
from src.core.security import dummy_password_hash, verify_password
from src.db.models import User

_BAD_CREDENTIALS = "Email hoặc mật khẩu không đúng"


def normalize_email(email: str) -> str:
    return email.strip().lower()


def authenticate(session: Session, email: str, password: str) -> User:
    user = session.scalars(select(User).where(User.email == normalize_email(email))).first()
    # Luôn băm một lần dù email không tồn tại để độ trễ không lộ email nào có trong hệ thống
    password_ok = verify_password(user.password_hash if user else dummy_password_hash(), password)
    if user is None or not password_ok:
        raise Unauthenticated(_BAD_CREDENTIALS)
    return user
