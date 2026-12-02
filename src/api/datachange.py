"""Sửa dữ liệu trường sau khi nạp (nhóm datachange): /api/v1/data-changes.

- POST   /data-changes               quản trị soạn đề xuất (từ câu nói `text` hoặc tham số), trả Trước/Sau và kết quả kiểm tra.
- GET    /data-changes               quản trị và Ban Giám hiệu xem danh sách (lọc `status`).
- GET    /data-changes/notices       giáo viên xem các thay đổi đã áp dụng có liên quan tới mình.
- GET    /data-changes/{id}
- POST   /data-changes/{id}/apply    quản trị áp dụng (409 nếu trùng giờ, đã xử lý, hoặc ngày hiệu lực đã qua).
- POST   /data-changes/{id}/revert   quản trị hoàn tác, chỉ trước ngày hiệu lực.
- POST   /data-changes/{id}/discard  quản trị bỏ đề xuất.
Quyền đọc từ src/core/role_rules.py.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from src.core import role_rules as rules
from src.core.auth import CurrentUser, get_current_user, require_config_roles
from src.db.base import get_session
from src.db.datachange_models import DataChange
from src.packs import get_pack
from src.services import datachange as svc

router = APIRouter(prefix="/data-changes", tags=["data-changes"])

DATA_ADMIN = require_config_roles(rules.data_admin_roles)
DATA_VIEWER = require_config_roles(rules.data_viewer_roles)


class DataChangeIn(BaseModel):
    """Hoặc `text` (câu nói, vd "Từ 14/12, Toán lớp 6A chuyển cho <tên>"), hoặc `kind` kèm tham số của loại đó."""

    model_config = ConfigDict(extra="forbid")

    text: str | None = Field(default=None, max_length=500)
    kind: Literal["reassign", "move_period", "add_teacher"] | None = None
    effective_from: date | None = None
    class_id: str | None = Field(default=None, max_length=32)
    subject: str | None = Field(default=None, max_length=64)
    to_teacher_id: str | None = Field(default=None, max_length=64)
    to_teacher_name: str | None = Field(default=None, max_length=200)
    from_teacher_id: str | None = Field(default=None, max_length=64)
    weekday: int | None = Field(default=None, ge=1, le=6)
    period: int | None = Field(default=None, ge=1, le=15)
    new_weekday: int | None = Field(default=None, ge=1, le=6)
    new_period: int | None = Field(default=None, ge=1, le=15)
    name: str | None = Field(default=None, max_length=200)
    department: str | None = Field(default=None, max_length=64)
    email: str | None = Field(default=None, max_length=254)


class DataChangeOut(BaseModel):
    id: str
    kind: str
    status: str
    effective_from: date
    source_text: str | None
    params: dict[str, Any]
    diff: list[dict[str, str]]
    checks: dict[str, Any]
    notified: list[str]
    can_revert: bool
    version: int
    created_by: str
    created_at: datetime
    applied_by: str | None
    applied_at: datetime | None
    closed_by: str | None
    closed_at: datetime | None


def _out(c: DataChange) -> DataChangeOut:
    from src.core import clock

    return DataChangeOut(
        id=c.id,
        kind=c.kind,
        status=c.status,
        effective_from=c.effective_from,
        source_text=c.source_text,
        params=c.params or {},
        diff=c.diff or [],
        checks=c.checks or {},
        notified=c.notified or [],
        can_revert=c.status == "applied" and clock.today() < c.effective_from,
        version=c.version,
        created_by=c.created_by,
        created_at=c.created_at,
        applied_by=c.applied_by,
        applied_at=c.applied_at,
        closed_by=c.closed_by,
        closed_at=c.closed_at,
    )


@router.post("", response_model=DataChangeOut, status_code=201)
def propose(
    body: DataChangeIn, user: CurrentUser = Depends(DATA_ADMIN), session: Session = Depends(get_session)
) -> DataChangeOut:
    change = svc.propose(session, user, get_pack(), body.model_dump(exclude_none=True))
    session.commit()
    return _out(change)


@router.get("", response_model=list[DataChangeOut])
def list_changes(
    status: Literal["proposed", "applied", "reverted", "discarded"] | None = Query(default=None),
    user: CurrentUser = Depends(DATA_VIEWER),
    session: Session = Depends(get_session),
) -> list[DataChangeOut]:
    return [_out(c) for c in svc.list_changes(session, user, status)]


@router.get("/notices", response_model=list[DataChangeOut])
def notices(
    user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)
) -> list[DataChangeOut]:
    """Mọi người đăng nhập: chỉ thấy thay đổi đã áp dụng mà mình được báo."""
    return [_out(c) for c in svc.notices_for(session, user)]


@router.get("/{change_id}", response_model=DataChangeOut)
def get_change(
    change_id: str, user: CurrentUser = Depends(DATA_VIEWER), session: Session = Depends(get_session)
) -> DataChangeOut:
    return _out(svc.get(session, user, change_id))


@router.post("/{change_id}/apply", response_model=DataChangeOut)
def apply_change(
    change_id: str, user: CurrentUser = Depends(DATA_ADMIN), session: Session = Depends(get_session)
) -> DataChangeOut:
    change = svc.apply(session, user, get_pack(), change_id)
    session.commit()
    return _out(change)


@router.post("/{change_id}/revert", response_model=DataChangeOut)
def revert_change(
    change_id: str, user: CurrentUser = Depends(DATA_ADMIN), session: Session = Depends(get_session)
) -> DataChangeOut:
    change = svc.revert(session, user, change_id)
    session.commit()
    return _out(change)


@router.post("/{change_id}/discard", response_model=DataChangeOut)
def discard_change(
    change_id: str, user: CurrentUser = Depends(DATA_ADMIN), session: Session = Depends(get_session)
) -> DataChangeOut:
    change = svc.discard(session, user, change_id)
    session.commit()
    return _out(change)
