"""Nhật ký toàn trường (T-044): danh sách AuditLog có lọc, tìm và phạm vi xem.

Phạm vi (giao diện v2: một cơ sở, không ủy quyền duyệt; role_rules.audit_roles):
- Ban Giám hiệu (Hiệu trưởng, Phó hiệu trưởng) và quản trị: mọi dòng của trường, kể cả dòng không gắn ca.
- vai trò khác: 403 (xem nhật ký của một ca ở GET /cases/{id}/audit).
Chỉ đọc: không có đường sửa hay xóa; bảng audit_log còn được trigger DB chặn UPDATE/DELETE (src/db/audit_triggers.py).

Phân trang bằng con trỏ `before_id` (id giảm dần, mới nhất trước): ổn định khi có dòng mới chen vào. Lý do xin miễn
không bao giờ lộ cho người xin nghỉ: nhật ký toàn trường không dành cho vai trò xin nghỉ, nên không cần ẩn thêm ở đây.
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from src.core import role_rules
from src.core.approval_config import ApprovalConfig
from src.core.auth import CurrentUser, tenant_select
from src.core.clock import VN_TZ
from src.core.errors import Forbidden
from src.core.labels import audit_action_label, to_vn
from src.db.models import AuditLog, Case, User
from src.services.directory import names_by_id
from src.services.timetable_import import fold

MAX_LIMIT = 200


@dataclass(frozen=True)
class FeedEntry:
    id: int
    at: datetime
    action: str
    action_label: str
    actor_id: str | None
    actor_name: str | None  # None = hệ thống
    case_id: str | None
    requester_name: str | None  # người xin nghỉ của ca (nếu dòng gắn ca)
    tool_result: dict[str, Any] | None


@dataclass(frozen=True)
class FeedPage:
    items: list[FeedEntry]
    next_before_id: int | None  # gửi lại để lấy trang tiếp; None = hết


def scope(session: Session, user: CurrentUser, cfg: ApprovalConfig) -> str:
    """"tenant" cho Ban Giám hiệu và quản trị; vai trò khác thì Forbidden."""
    if user.role in role_rules.audit_roles(cfg):
        return "tenant"
    raise Forbidden(role_rules.AUDIT_DENIAL)


def _day_start(d: date) -> datetime:
    return datetime.combine(d, time.min, tzinfo=VN_TZ)


def list_feed(
    session: Session,
    user: CurrentUser,
    cfg: ApprovalConfig,
    *,
    case_id: str | None = None,
    actor_id: str | None = None,
    action: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    q: str | None = None,
    before_id: int | None = None,
    limit: int = 50,
) -> FeedPage:
    scope(session, user, cfg)
    stmt = tenant_select(AuditLog, user)
    if case_id:
        stmt = stmt.where(AuditLog.case_id == case_id)
    if actor_id:
        stmt = stmt.where(AuditLog.actor_id == actor_id)
    if action:
        # "case" lọc mọi thao tác trên ca, "case.assign" lọc đúng một thao tác
        stmt = stmt.where(or_(AuditLog.action == action, AuditLog.action.startswith(action.rstrip(".") + ".")))
    if date_from:
        stmt = stmt.where(AuditLog.at >= _day_start(date_from))
    if date_to:
        stmt = stmt.where(AuditLog.at < _day_start(date_to + timedelta(days=1)))
    if q and q.strip():
        needle = fold(q)
        # Tìm theo tên (bỏ dấu) của người làm hoặc người xin nghỉ, mã ca, hoặc tên thao tác
        people = [u.id for u in session.scalars(tenant_select(User, user)) if needle and needle in fold(u.name)]
        their_cases = select(Case.id).where(Case.tenant_id == user.tenant_id, Case.requester_id.in_(people))
        labels = [a for a in _known_actions(session, user) if needle and needle in fold(audit_action_label(a))]
        stmt = stmt.where(
            or_(
                AuditLog.actor_id.in_(people),
                AuditLog.case_id.in_(their_cases),
                AuditLog.case_id == q.strip(),
                AuditLog.action.in_(labels),
            )
        )
    if before_id is not None:
        stmt = stmt.where(AuditLog.id < before_id)
    size = min(max(limit, 1), MAX_LIMIT)
    rows = list(session.scalars(stmt.order_by(AuditLog.id.desc()).limit(size + 1)))
    more = len(rows) > size
    rows = rows[:size]

    case_ids = {r.case_id for r in rows if r.case_id}
    requesters: dict[str, str] = {}
    if case_ids:
        rows_q = select(Case.id, Case.requester_id).where(Case.tenant_id == user.tenant_id, Case.id.in_(case_ids))
        requesters = {cid: rid for cid, rid in session.execute(rows_q)}
    names = names_by_id(session, user.tenant_id, {r.actor_id for r in rows if r.actor_id} | set(requesters.values()))
    items = [
        FeedEntry(
            id=r.id,
            at=r.at,
            action=r.action,
            action_label=audit_action_label(r.action),
            actor_id=r.actor_id,
            actor_name=names.get(r.actor_id) if r.actor_id else None,
            case_id=r.case_id,
            requester_name=names.get(requesters.get(r.case_id, "")) if r.case_id else None,
            tool_result=r.tool_result,
        )
        for r in rows
    ]
    return FeedPage(items=items, next_before_id=rows[-1].id if more and rows else None)


def _known_actions(session: Session, user: CurrentUser) -> list[str]:
    return list(session.scalars(select(AuditLog.action).where(AuditLog.tenant_id == user.tenant_id).distinct()))


# ---------- xuất CSV ----------

MAX_EXPORT_ROWS = 10_000
CSV_HEADER = ("Ngày", "Giờ", "Người làm", "Hành động", "Mã thao tác", "Mã ca", "Người xin nghỉ", "Chi tiết")
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _csv_cell(value: Any) -> str:
    """Chặn chèn công thức khi mở bằng Excel: ô bắt đầu bằng = + - @ được thêm dấu nháy đơn ở đầu."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(_FORMULA_START) else text


def export_csv(session: Session, user: CurrentUser, cfg: ApprovalConfig, **filters: Any) -> str:
    """Mọi dòng khớp bộ lọc (như list_feed, mới nhất trước, tối đa MAX_EXPORT_ROWS) thành CSV UTF-8 có BOM để Excel đọc
    đúng tiếng Việt. Cùng phạm vi quyền với list_feed (vai trò khác nhận Forbidden)."""
    rows: list[FeedEntry] = []
    before_id = None
    while len(rows) < MAX_EXPORT_ROWS:
        page = list_feed(session, user, cfg, before_id=before_id, limit=MAX_LIMIT, **filters)
        rows.extend(page.items)
        if page.next_before_id is None:
            break
        before_id = page.next_before_id
    buf = io.StringIO()
    out = csv.writer(buf, lineterminator="\r\n")
    out.writerow(CSV_HEADER)
    for e in rows[:MAX_EXPORT_ROWS]:
        at = to_vn(e.at)
        detail = json.dumps(e.tool_result, ensure_ascii=False, sort_keys=True) if e.tool_result else ""
        values = (
            at.strftime("%d/%m/%Y"),
            at.strftime("%H:%M"),
            e.actor_name or "Hệ thống",
            e.action_label,
            e.action,
            e.case_id,
            e.requester_name,
            detail,
        )
        out.writerow([_csv_cell(v) for v in values])
    return "﻿" + buf.getvalue()
