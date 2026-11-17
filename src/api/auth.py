"""Xác thực: POST /auth/login và GET /me (docs/api-contract.md)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.core.auth import CurrentUser, get_current_user
from src.core.security import create_access_token
from src.db.base import get_session
from src.services.auth import authenticate

router = APIRouter(tags=["auth"])


class LoginRequest(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class UserOut(BaseModel):
    id: str
    tenant_id: str
    email: str
    name: str
    role: str
    teacher_id: str | None = None
    department: str | None = None
    campus_id: str | None = None


class LoginResponse(BaseModel):
    access_token: str
    user: UserOut


@router.post("/auth/login", response_model=LoginResponse)
def login(body: LoginRequest, session: Session = Depends(get_session)) -> LoginResponse:
    user = authenticate(session, body.email, body.password)
    token = create_access_token(user_id=user.id, tenant_id=user.tenant_id, role=user.role)
    return LoginResponse(
        access_token=token,
        user=UserOut(
            id=user.id,
            tenant_id=user.tenant_id,
            email=user.email,
            name=user.name,
            role=user.role,
            teacher_id=user.teacher_id,
            department=user.department,
            campus_id=user.campus_id,
        ),
    )


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser = Depends(get_current_user)) -> UserOut:
    return UserOut(**user.__dict__)
