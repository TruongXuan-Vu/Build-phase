"""Danh bạ và nhật ký toàn trường (docs/api-contract.md):

- GET /users (T-045): chọn người theo tên (người nhận ủy quyền, người thay).
- GET /campuses (T-045): chọn cơ sở theo tên.
- GET /audit (T-044): nhật ký toàn trường có lọc, tìm, phân trang theo con trỏ. Chỉ Ban Giám hiệu và quản trị.
- GET /audit/export: cùng bộ lọc, xuất CSV UTF-8 có BOM.
- GET /stats/substitutes: số tiết dạy thay theo người trong năm học, kèm định mức (chỉ thống kê, xác nhận 18/11).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from src.core import role_rules as rules
from src.core.approval_config import ApprovalConfig, get_approval_config
from src.core.auth import CurrentUser, get_current_user, require_config_roles
from src.db.base import get_session
from src.packs import get_pack
from src.services import audit_feed, directory, workload_stats

router = APIRouter(tags=["directory"])

AUDIT_VIEWER = require_config_roles(rules.audit_roles, denied=rules.audit_denied)


class CampusOut(BaseModel):
    id: str
    name: str


class DirectoryUserOut(BaseModel):
    id: str
    name: str
    role: str
    roles: list[str]
    role_labels: list[str]
    department: str | None
    campus_id: str | None
    campus_name: str | None


class AuditEntryOut(BaseModel):
    id: int
    at: datetime
    action: str
    action_label: str
    actor_id: str | None
    actor_name: str | None
    case_id: str | None
    requester_name: str | None
    tool_result: dict[str, Any] | None


class AuditPageOut(BaseModel):
    items: list[AuditEntryOut]
    next_before_id: int | None


class WorkloadRowOut(BaseModel):
    teacher_id: str
    name: str
    department: str | None
    substitute_done: int
    substitute_pending: int
    timetable_periods_per_week: int
    standard_periods_per_week: int | None
    standard_periods_per_year: int | None


class WorkloadStatsOut(BaseModel):
    year_from: date
    year_to: date
    rows: list[WorkloadRowOut]


@router.get("/campuses", response_model=list[CampusOut])
def campuses(
    user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)
) -> list[CampusOut]:
    """Mọi người đăng nhập đều xem được tên cơ sở của trường mình."""
    return [CampusOut(id=c.id, name=c.name) for c in directory.list_campuses(session, user)]


@router.get("/users", response_model=list[DirectoryUserOut])
def users(
    role: str | None = Query(default=None, max_length=32),
    q: str | None = Query(default=None, max_length=100),
    campus_id: str | None = Query(default=None, max_length=64),
    department: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=directory.MAX_USERS),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    cfg: ApprovalConfig = Depends(get_approval_config),
) -> list[DirectoryUserOut]:
    """`role` khớp cả vai trò phụ; `q` tìm theo tên, không phân biệt dấu và hoa thường."""
    entries = directory.list_users(
        session, user, cfg, role=role, q=q, campus_id=campus_id, department=department, limit=limit
    )
    return [
        DirectoryUserOut(
            id=e.id,
            name=e.name,
            role=e.role,
            roles=list(e.roles),
            role_labels=[cfg.role_label(r) for r in e.roles],
            department=e.department,
            campus_id=e.campus_id,
            campus_name=e.campus_name,
        )
        for e in entries
    ]


@router.get("/audit", response_model=AuditPageOut)
def audit(
    case_id: str | None = Query(default=None, max_length=64),
    actor_id: str | None = Query(default=None, max_length=64),
    action: str | None = Query(default=None, max_length=64),
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    q: str | None = Query(default=None, max_length=100),
    before_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=audit_feed.MAX_LIMIT),
    user: CurrentUser = Depends(AUDIT_VIEWER),
    session: Session = Depends(get_session),
    cfg: ApprovalConfig = Depends(get_approval_config),
) -> AuditPageOut:
    """Chỉ Ban Giám hiệu và quản trị; chỉ đọc (không có route sửa hay xóa)."""
    page = audit_feed.list_feed(
        session,
        user,
        cfg,
        case_id=case_id,
        actor_id=actor_id,
        action=action,
        date_from=date_from,
        date_to=date_to,
        q=q,
        before_id=before_id,
        limit=limit,
    )
    return AuditPageOut(items=[AuditEntryOut(**e.__dict__) for e in page.items], next_before_id=page.next_before_id)


@router.get("/audit/export", response_class=Response)
def audit_export(
    case_id: str | None = Query(default=None, max_length=64),
    actor_id: str | None = Query(default=None, max_length=64),
    action: str | None = Query(default=None, max_length=64),
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    q: str | None = Query(default=None, max_length=100),
    user: CurrentUser = Depends(AUDIT_VIEWER),
    session: Session = Depends(get_session),
    cfg: ApprovalConfig = Depends(get_approval_config),
) -> Response:
    """Xuất CSV (UTF-8 có BOM) mọi dòng khớp bộ lọc của GET /audit, không phân trang."""
    body = audit_feed.export_csv(
        session, user, cfg, case_id=case_id, actor_id=actor_id, action=action, date_from=date_from, date_to=date_to, q=q
    )
    name = f"nhat-ky-{date_from or 'dau'}-{date_to or 'nay'}.csv"
    return Response(
        content=body.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get("/stats/substitutes", response_model=WorkloadStatsOut)
def substitute_stats(
    year: int | None = Query(
        default=None, ge=2000, le=2100, description="Năm bắt đầu năm học (1/8); trống = năm học hiện tại"
    ),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    cfg: ApprovalConfig = Depends(get_approval_config),
) -> WorkloadStatsOut:
    """Chỉ thống kê, không lọc hay xếp hạng người thay. Tổ trưởng chỉ thấy người cùng tổ."""
    stats = workload_stats.substitute_stats(session, user, cfg, get_pack(), year=year)
    return WorkloadStatsOut(
        year_from=stats.year_from,
        year_to=stats.year_to,
        rows=[WorkloadRowOut(**r.__dict__) for r in stats.rows],
    )
