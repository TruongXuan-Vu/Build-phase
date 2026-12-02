"""Dạy thay theo giờ (giao diện v2, docs/ui-v2.md "Quy tắc sau review UX" và "Bổ sung so với bản cũ").

Bổ sung lên luồng theo tiết sẵn có (src/services/cases.py, src/core/period_fsm.py), không thay nó:

- LỜI NHỜ: tiết hôm nay (gấp) thì tổ trưởng phân công thẳng qua POST /cases/{id}/assignment. Tiết ngày khác thì gửi
  lời nhờ (`CoverRequest`); người được nhờ nhận (tiết thành assigned) hoặc không nhận kèm lý do. Hạn trả lời là
  `COVER_REPLY_HOURS` sau lúc gửi, không muộn hơn giờ vào tiết. Không nhận hoặc quá hạn: tiết vẫn open, quay lại
  "Tiết cần người". Khi lời nhờ đang chờ, tiết vẫn open (không thêm trạng thái tiết).
- XIN MIỄN (người đã nhận, kèm lý do): tiết quay lại open, tổ trưởng thấy lý do ở "Tiết cần người". Ghi audit
  `case.request_exemption` (mode release) nên dùng chung giới hạn `max_exemption_requests` với luồng xin miễn cũ.
- THEO GIỜ (src/core/bell.py): sắp dạy / đang dạy / đã qua. `sweep` tự ghi: tiết assigned hết giờ -> done (không ai báo
  vắng), tiết dạy bù đã hẹn hết giờ -> done, lời nhờ quá hạn -> expired. Audit do hệ thống ghi (actor_id trống).
  Tổ trưởng "báo người thay vắng" (tiết hôm nay đang assigned) -> open. Tiết đã qua mà open: tổ trưởng "ghi nhận lớp tự
  học" -> makeup (cần dạy bù).
- DẠY BÙ: người nghỉ (hoặc người điều phối) xem giờ trống và hẹn / đổi giờ dạy bù; chỉ giờ SAU ngày nghỉ, chưa qua,
  giáo viên và lớp cùng trống.

Mọi hàm ghi chỉ flush; tầng gọi commit. Trạng thái ca luôn tổng hợp lại từ các tiết (`derive_case_state`) và khóa
`version` như các hành động theo tiết khác.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core import bell, clock
from src.core import period_fsm as pf
from src.core.approval_config import ApprovalConfig, get_approval_config
from src.core.auth import CurrentUser
from src.core.errors import Forbidden, InvalidTransition, NotFound, ValidationFailed, VersionConflict
from src.core.fsm import COMPLETED, Action, coordinator_authority
from src.db.models import AuditLog, Case, CasePeriod, CoverRequest, LessonHandover, SubstituteProposal, TimetableSlot
from src.services import cases as case_svc
from src.services import periods, substitutes
from src.services.audit import record_audit
from src.services.calendar import teaching_days

PENDING, ACCEPTED, DECLINED, EXPIRED = "pending", "accepted", "declined", "expired"

AUDIT_ASK, AUDIT_ACCEPT, AUDIT_DECLINE, AUDIT_EXPIRE = "cover.ask", "cover.accept", "cover.decline", "cover.expire"
AUDIT_NO_SHOW, AUDIT_AUTO_DONE, AUDIT_MAKEUP_SLOT = "cover.no_show", "case.auto_done", "case.makeup_slot"
AUDIT_WITHDRAW = f"case.{Action.REQUEST_EXEMPTION.value}"  # chung lượt xin miễn với luồng cũ
SELF_STUDY_NOTE = "Lớp tự học: tiết đã qua mà không có người dạy thay, cần dạy bù"

MAKEUP_HORIZON_DAYS = 21  # tìm giờ dạy bù trong 3 tuần kể từ ngày bắt đầu tìm
MAKEUP_OPTION_LIMIT = 20

# Độ gấp của "Tiết cần người" (nhỏ = gấp hơn)
URGENT_TODAY, PASSED, FUTURE, FUTURE_ASKED = 0, 1, 2, 3


def _cfg(config: ApprovalConfig | None) -> ApprovalConfig:
    return config or get_approval_config()


def _aware(value: datetime) -> datetime:
    """SQLite trả datetime không múi giờ (đã lưu theo UTC); Postgres trả có múi giờ."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def _local_today(now: datetime) -> date:
    return now.astimezone(clock.VN_TZ).date()


def _start(p: CasePeriod) -> datetime:
    """Giờ vào tiết; tiết đại diện (không có số tiết) tính từ 00:00 ngày đó."""
    if p.period is None:
        return datetime.combine(p.date, time(0, 0), clock.VN_TZ)
    return bell.window(p.date, p.period)[0]


def _period_and_case(
    session: Session, user: CurrentUser, period_id: str, cfg: ApprovalConfig
) -> tuple[CasePeriod, Case]:
    """Tiết và ca của nó; người không xem được ca nhận NotFound (không lộ sự tồn tại)."""
    p = session.scalars(
        select(CasePeriod).where(CasePeriod.id == period_id, CasePeriod.tenant_id == user.tenant_id)
    ).first()
    if p is None:
        raise NotFound("Không tìm thấy tiết")
    return p, case_svc.get_case(session, user, p.case_id, cfg)


def _require_post_approval(session: Session, case: Case, cfg: ApprovalConfig) -> None:
    pf.check_case_state(case_svc._facts(session, case, cfg))


def _require_coordinator(session: Session, user: CurrentUser, case: Case, cfg: ApprovalConfig) -> None:
    facts = case_svc._facts(session, case, cfg)
    pf.check_case_state(facts)
    coordinator_authority(facts, case_svc._actor(session, user, cfg), cfg)


def _rederive(
    session: Session,
    case: Case,
    cfg: ApprovalConfig,
    *,
    actor_id: str | None,
    action: str,
    entries: list[dict[str, Any]],
    extra: dict[str, Any] | None = None,
) -> None:
    """Tổng hợp lại trạng thái ca từ các tiết (khóa version) và ghi MỘT dòng audit cấp ca."""
    from_state = case.state
    statuses = [p.status for p in periods.list_periods(session, case)]
    case_svc._cas_update(session, case, case.version, state=pf.derive_case_state(statuses))
    detail = {"from": from_state, "to": case.state, "version": case.version, "periods": entries, **(extra or {})}
    record_audit(
        session,
        tenant_id=case.tenant_id,
        case_id=case.id,
        actor_id=actor_id,
        action=action,
        tool_result=detail,
        pack_version=cfg.pack_version,
    )


def _audit(session: Session, case_id: str, tenant_id: str, actor_id: str | None, action: str, detail: dict) -> None:
    record_audit(session, tenant_id=tenant_id, case_id=case_id, actor_id=actor_id, action=action, tool_result=detail)


def _entry(p: CasePeriod, from_status: str, **extra: Any) -> dict[str, Any]:
    return {"period_id": p.id, "from": from_status, "to": p.status, **extra}


# ---------- tự ghi theo giờ ----------


def sweep(
    session: Session, tenant_id: str, *, now: datetime | None = None, config: ApprovalConfig | None = None
) -> dict:
    """Việc hệ thống tự làm khi tới giờ (gọi đầu mỗi request của nhóm /cover, hoặc từ lịch chạy nền):

    - lời nhờ quá hạn -> expired (tiết quay lại "Tiết cần người");
    - tiết assigned đã hết giờ mà không ai báo vắng -> done;
    - tiết makeup đã hẹn giờ dạy bù và giờ đó đã qua -> done.

    Mỗi ca chạy trong SAVEPOINT riêng: ca vừa bị người khác ghi (409) thì bỏ qua, lần sau làm tiếp."""
    cfg = _cfg(config)
    now = now or clock.now()
    today = _local_today(now)
    schedule = bell.bell()
    expired = 0
    for r in session.scalars(
        select(CoverRequest).where(CoverRequest.tenant_id == tenant_id, CoverRequest.status == PENDING)
    ):
        if _aware(r.deadline_at) <= now:
            r.status, r.responded_at = EXPIRED, now
            _audit(session, r.case_id, tenant_id, None, AUDIT_EXPIRE,
                   {"request_id": r.id, "period_id": r.case_period_id, "teacher_id": r.teacher_id})  # fmt: skip
            expired += 1

    rows = session.scalars(
        select(CasePeriod)
        .join(Case, Case.id == CasePeriod.case_id)
        .where(
            CasePeriod.tenant_id == tenant_id,
            Case.state.in_(pf.POST_APPROVAL_STATES),
            or_(
                and_(CasePeriod.status == pf.ASSIGNED, CasePeriod.date <= today, CasePeriod.period.is_not(None)),
                and_(
                    CasePeriod.status == pf.MAKEUP,
                    CasePeriod.makeup_date <= today,
                    CasePeriod.makeup_period.is_not(None),
                ),
            ),
        )
    )
    by_case: dict[str, list[CasePeriod]] = defaultdict(list)
    for p in rows:
        if p.status == pf.ASSIGNED:
            due = bell.phase(p.date, p.period, now, schedule) == bell.FINISHED
        else:
            due = bell.phase(p.makeup_date, p.makeup_period, now, schedule) == bell.FINISHED
        if due:
            by_case[p.case_id].append(p)
    done = 0
    for case_id, due_periods in by_case.items():
        case = session.get(Case, case_id)
        try:
            with session.begin_nested():
                entries = []
                for p in due_periods:
                    old = p.status
                    extra: dict[str, Any] = {"auto": True}
                    if old == pf.ASSIGNED:
                        prop = substitutes.active_proposal(session, p)
                        if prop is None or prop.status != substitutes.ASSIGNED:
                            continue
                        prop.status = substitutes.DONE
                        extra["teacher_id"] = prop.teacher_id
                    else:
                        extra["makeup_date"] = p.makeup_date.isoformat()
                        extra["makeup_period"] = p.makeup_period
                    periods.set_status(session, p, old, pf.DONE)
                    entries.append(_entry(p, old, **extra))
                if entries:
                    _rederive(session, case, cfg, actor_id=None, action=AUDIT_AUTO_DONE, entries=entries)
                    done += len(entries)
        except VersionConflict:
            continue
    session.flush()
    return {"expired": expired, "done": done}


# ---------- lời nhờ dạy thay (tiết chưa gấp) ----------


def ask(
    session: Session, user: CurrentUser, period_id: str, teacher_id: str, config: ApprovalConfig | None = None
) -> CoverRequest:
    """Tổ trưởng gửi lời nhờ dạy thay một tiết CHƯA GẤP (ngày sau hôm nay) đang cần người."""
    cfg = _cfg(config)
    p, case = _period_and_case(session, user, period_id, cfg)
    _require_coordinator(session, user, case, cfg)
    now = clock.now()
    if p.status != pf.OPEN:
        raise InvalidTransition(f"Chỉ gửi lời nhờ cho tiết đang cần người, tiết đang ở '{p.status}'")
    if p.date <= _local_today(now):
        raise InvalidTransition(
            f"{periods.period_label(p)} là tiết hôm nay (hoặc đã qua): phân công thẳng, không gửi lời nhờ"
        )
    if pending_request(session, p) is not None:
        raise InvalidTransition("Tiết này đang chờ người được nhờ trả lời")
    case_svc._validate_teacher(session, user, case, teacher_id, cfg, field="teacher_id")
    clash = periods.find_conflict(session, p, teacher_id)
    if clash:
        raise ValidationFailed(f"Giáo viên {teacher_id} không dạy thay được: {clash}", fields=["teacher_id"])
    from src.config import get_settings

    deadline = min(now + timedelta(hours=get_settings().cover_reply_hours), _start(p)).astimezone(UTC)
    req = CoverRequest(
        id=uuid.uuid4().hex,
        tenant_id=case.tenant_id,
        case_id=case.id,
        case_period_id=p.id,
        teacher_id=teacher_id,
        requested_by=user.id,
        status=PENDING,
        deadline_at=deadline,
        created_at=now,
    )
    try:
        with session.begin_nested():
            session.add(req)
            session.flush()
    except IntegrityError:
        raise VersionConflict("Tiết vừa được gửi lời nhờ bởi người khác; tải lại rồi thử lại") from None
    _audit(session, case.id, case.tenant_id, user.id, AUDIT_ASK,
           {"request_id": req.id, "period_id": p.id, "teacher_id": teacher_id,
            "deadline_at": deadline.isoformat()})  # fmt: skip
    return req


def pending_request(session: Session, p: CasePeriod) -> CoverRequest | None:
    return session.scalars(
        select(CoverRequest).where(CoverRequest.case_period_id == p.id, CoverRequest.status == PENDING)
    ).first()


def _my_pending(session: Session, user: CurrentUser, request_id: str, now: datetime) -> CoverRequest:
    r = session.scalars(
        select(CoverRequest).where(CoverRequest.id == request_id, CoverRequest.tenant_id == user.tenant_id)
    ).first()
    if r is None or r.teacher_id != user.id:
        raise NotFound("Không tìm thấy lời nhờ")
    if r.status != PENDING:
        raise InvalidTransition(f"Lời nhờ đã ở trạng thái '{r.status}', không trả lời được nữa")
    if _aware(r.deadline_at) <= now:
        raise InvalidTransition("Lời nhờ đã quá hạn trả lời")
    return r


def decline(session: Session, user: CurrentUser, request_id: str, reason: str) -> CoverRequest:
    """Người được nhờ không nhận, bắt buộc có lý do. Tiết vẫn open, quay lại "Tiết cần người" của tổ trưởng."""
    reason = (reason or "").strip()
    if not reason:
        raise ValidationFailed("Không nhận phải kèm lý do", fields=["reason"])
    now = clock.now()
    r = _my_pending(session, user, request_id, now)
    r.status, r.reason, r.responded_at = DECLINED, reason, now
    _audit(session, r.case_id, r.tenant_id, user.id, AUDIT_DECLINE,
           {"request_id": r.id, "period_id": r.case_period_id, "reason": reason})  # fmt: skip
    session.flush()
    return r


def accept(session: Session, user: CurrentUser, request_id: str, config: ApprovalConfig | None = None) -> Case:
    """Người được nhờ nhận: tiết open -> assigned cho chính người đó (kiểm lại trùng lịch lúc nhận)."""
    cfg = _cfg(config)
    now = clock.now()
    r = _my_pending(session, user, request_id, now)
    p = session.get(CasePeriod, r.case_period_id)
    case = session.get(Case, r.case_id)
    _require_post_approval(session, case, cfg)
    if p.status != pf.OPEN:
        raise InvalidTransition("Tiết đã có người khác nhận hoặc không còn cần người")
    clash = periods.find_conflict(session, p, user.id)
    if clash:
        raise ValidationFailed(f"Bạn không nhận được tiết này: {clash}")
    proposal, _ = substitutes.create_proposal(session, case, p, teacher_id=user.id, reason="Nhận lời nhờ dạy thay")
    periods.set_status(session, p, pf.OPEN, pf.ASSIGNED)
    r.status, r.responded_at = ACCEPTED, now
    _rederive(session, case, cfg, actor_id=user.id, action=AUDIT_ACCEPT,
              entries=[_entry(p, pf.OPEN, teacher_id=user.id)],
              extra={"request_id": r.id, "proposal_id": proposal.id, "teacher_id": user.id})  # fmt: skip
    session.flush()
    return case


# ---------- xin miễn, báo vắng, lớp tự học ----------


def withdraw(
    session: Session, user: CurrentUser, period_id: str, reason: str, config: ApprovalConfig | None = None
) -> Case:
    """Người đã nhận dạy thay xin miễn ("có việc đột xuất") kèm lý do: tiết quay lại open cho tổ trưởng."""
    cfg = _cfg(config)
    reason = (reason or "").strip()
    if not reason:
        raise ValidationFailed("Xin miễn phải kèm lý do", fields=["reason"])
    p, case = _period_and_case(session, user, period_id, cfg)
    _require_post_approval(session, case, cfg)
    if p.status != pf.ASSIGNED:
        raise InvalidTransition(f"Chỉ xin miễn tiết đã nhận, tiết đang ở '{p.status}'")
    prop = substitutes.active_proposal(session, p)
    if prop is None or prop.teacher_id != user.id:
        raise Forbidden("Chỉ người đã nhận dạy thay tiết này mới xin miễn được")
    if bell.phase(p.date, p.period, clock.now()) == bell.FINISHED:
        raise InvalidTransition(f"{periods.period_label(p)} đã qua, không xin miễn được")
    if cfg.max_exemption_requests is not None:
        used = case_svc.exemptions_used(session, case, user.id)
        if used >= cfg.max_exemption_requests:
            raise InvalidTransition(
                f"Bạn đã xin miễn {used}/{cfg.max_exemption_requests} lần trong ca này, không xin thêm được; "
                "liên hệ tổ trưởng"
            )
    prop.status, prop.exemption_reason = substitutes.RELEASED, reason
    periods.set_status(session, p, pf.ASSIGNED, pf.OPEN)
    _rederive(session, case, cfg, actor_id=user.id, action=AUDIT_WITHDRAW,
              entries=[_entry(p, pf.ASSIGNED, teacher_id=user.id)],
              extra={"reason": reason, "mode": "release", "teacher_id": user.id})  # fmt: skip
    session.flush()
    return case


def no_show(session: Session, user: CurrentUser, period_id: str, config: ApprovalConfig | None = None) -> Case:
    """Tổ trưởng báo người dạy thay không có mặt (tiết HÔM NAY đang assigned): tiết quay lại open để phân công gấp."""
    cfg = _cfg(config)
    p, case = _period_and_case(session, user, period_id, cfg)
    _require_coordinator(session, user, case, cfg)
    if p.status != pf.ASSIGNED:
        raise InvalidTransition(f"Chỉ báo vắng tiết đã có người nhận, tiết đang ở '{p.status}'")
    if p.date != clock.local_now().date():
        raise InvalidTransition("Chỉ báo người dạy thay vắng cho tiết hôm nay")
    prop = substitutes.active_proposal(session, p)
    absent = prop.teacher_id if prop else None
    if prop is not None:
        prop.status = substitutes.RELEASED
    periods.set_status(session, p, pf.ASSIGNED, pf.OPEN)
    _rederive(session, case, cfg, actor_id=user.id, action=AUDIT_NO_SHOW,
              entries=[_entry(p, pf.ASSIGNED, teacher_id=absent)], extra={"teacher_id": absent})  # fmt: skip
    session.flush()
    return case


def self_study(session: Session, user: CurrentUser, period_id: str, config: ApprovalConfig | None = None) -> Case:
    """Tiết đã qua mà không có người: tổ trưởng ghi nhận lớp tự học -> tiết cần dạy bù (makeup, chưa hẹn giờ)."""
    cfg = _cfg(config)
    p, case = _period_and_case(session, user, period_id, cfg)
    _require_coordinator(session, user, case, cfg)
    if p.status != pf.OPEN:
        raise InvalidTransition(f"Chỉ ghi nhận lớp tự học cho tiết chưa có người, tiết đang ở '{p.status}'")
    if bell.phase(p.date, p.period, clock.now()) != bell.FINISHED:
        raise InvalidTransition(
            f"{periods.period_label(p)} chưa qua: hãy phân công người dạy thay; chỉ ghi nhận lớp tự học khi tiết đã qua"
        )
    return case_svc._period_action(
        session, user, case.id, case.version, Action.SCHEDULE_MAKEUP, cfg, period_ids=[p.id], note=SELF_STUDY_NOTE
    )


# ---------- dạy bù ----------


def _require_makeup_editor(session: Session, user: CurrentUser, case: Case, cfg: ApprovalConfig) -> None:
    """Người nghỉ tự hẹn giờ dạy bù; người điều phối của ca cũng hẹn giúp được."""
    if user.id == case.requester_id:
        _require_post_approval(session, case, cfg)
        return
    _require_coordinator(session, user, case, cfg)


def slot_conflict(session: Session, case: Case, p: CasePeriod, day: date, period_no: int, now: datetime) -> str | None:
    """Lý do không dạy bù được tiết `p` vào (day, period_no), hoặc None. Giáo viên là người nghỉ của ca."""
    teacher = case.requester_id
    schedule = bell.bell()
    if period_no not in schedule:
        return f"không có tiết {period_no} trong giờ chuông"
    if day <= p.date:
        return "dạy bù phải sau ngày nghỉ"
    if bell.window(day, period_no, schedule)[0] <= now:
        return "giờ này đã qua"
    if not teaching_days(day, day):
        return "không phải ngày học (Chủ nhật hoặc ngày lễ)"
    weekday = day.isoweekday()
    on_leave = session.scalars(
        select(Case.id).where(
            Case.tenant_id == case.tenant_id,
            Case.requester_id == teacher,
            Case.state.not_in(periods.LEAVE_IGNORED_STATES),
            Case.date_from <= day,
            Case.date_to >= day,
        )
    ).first()
    if on_leave is not None:
        return "giáo viên đang nghỉ ngày này"

    def valid(q):
        return q.where(
            TimetableSlot.tenant_id == case.tenant_id,
            TimetableSlot.weekday == weekday,
            TimetableSlot.period == period_no,
            TimetableSlot.valid_from <= day,
            or_(TimetableSlot.valid_to.is_(None), TimetableSlot.valid_to >= day),
        )

    if session.scalars(valid(select(TimetableSlot.id).where(TimetableSlot.teacher_id == teacher))).first():
        return "giáo viên có tiết dạy giờ này"
    if (
        p.class_id
        and session.scalars(valid(select(TimetableSlot.id).where(TimetableSlot.class_id == p.class_id))).first()
    ):
        return f"lớp {p.class_id} có tiết khác giờ này"
    covering = session.scalars(
        select(CasePeriod.id)
        .join(SubstituteProposal, SubstituteProposal.case_period_id == CasePeriod.id)
        .where(
            CasePeriod.tenant_id == case.tenant_id,
            CasePeriod.date == day,
            CasePeriod.period == period_no,
            SubstituteProposal.teacher_id == teacher,
            SubstituteProposal.status.in_(substitutes.ACTIVE_STATUSES),
        )
    ).first()
    if covering is not None:
        return "giáo viên đã nhận dạy thay giờ này"
    same_time = (
        select(CasePeriod.id)
        .join(Case, Case.id == CasePeriod.case_id)
        .where(
            CasePeriod.tenant_id == case.tenant_id,
            CasePeriod.id != p.id,
            CasePeriod.status == pf.MAKEUP,
            CasePeriod.makeup_date == day,
            CasePeriod.makeup_period == period_no,
        )
    )
    who = [Case.requester_id == teacher] + ([CasePeriod.class_id == p.class_id] if p.class_id else [])
    if session.scalars(same_time.where(or_(*who))).first() is not None:
        return "trùng một giờ dạy bù đã hẹn khác (của giáo viên hoặc của lớp)"
    return None


def _makeup_period(session: Session, user: CurrentUser, period_id: str, cfg: ApprovalConfig) -> tuple[CasePeriod, Case]:
    p, case = _period_and_case(session, user, period_id, cfg)
    _require_makeup_editor(session, user, case, cfg)
    if p.status != pf.MAKEUP:
        raise InvalidTransition(f"Chỉ hẹn giờ dạy bù cho tiết cần dạy bù, tiết đang ở '{p.status}'")
    return p, case


def makeup_options(
    session: Session, user: CurrentUser, period_id: str, config: ApprovalConfig | None = None
) -> list[tuple[date, int]]:
    """Các giờ dạy bù được (giáo viên và lớp cùng trống, sau ngày nghỉ, chưa qua), sớm nhất trước."""
    cfg = _cfg(config)
    p, case = _makeup_period(session, user, period_id, cfg)
    now = clock.now()
    first = max(p.date + timedelta(days=1), _local_today(now))
    out: list[tuple[date, int]] = []
    for day in teaching_days(first, first + timedelta(days=MAKEUP_HORIZON_DAYS)):
        for period_no in sorted(bell.bell()):
            if slot_conflict(session, case, p, day, period_no, now) is None:
                out.append((day, period_no))
                if len(out) >= MAKEUP_OPTION_LIMIT:
                    return out
    return out


def set_makeup_slot(
    session: Session, user: CurrentUser, period_id: str, day: date, period_no: int, config: ApprovalConfig | None = None
) -> CasePeriod:
    """Hẹn hoặc đổi giờ dạy bù. Hết giờ đó thì `sweep` tự ghi đã dạy bù."""
    cfg = _cfg(config)
    p, case = _makeup_period(session, user, period_id, cfg)
    why = slot_conflict(session, case, p, day, period_no, clock.now())
    if why:
        raise ValidationFailed(f"Không hẹn dạy bù được tiết {period_no} ngày {day.isoformat()}: {why}",
                               fields=["date", "period"])  # fmt: skip
    old = {"makeup_date": p.makeup_date.isoformat() if p.makeup_date else None, "makeup_period": p.makeup_period}
    periods.set_status(session, p, pf.MAKEUP, pf.MAKEUP, makeup_date=day, makeup_period=period_no)
    _audit(session, case.id, case.tenant_id, user.id, AUDIT_MAKEUP_SLOT,
           {"period_id": p.id, "old": old, "makeup_date": day.isoformat(), "makeup_period": period_no})  # fmt: skip
    session.flush()
    return p


# ---------- danh sách ----------


@dataclass
class TodoItem:
    kind: str  # cover_request | makeup_unscheduled | handover_missing
    case_id: str
    period: CasePeriod
    request: CoverRequest | None = None


def todo(session: Session, user: CurrentUser) -> list[TodoItem]:
    """ "Việc cần trả lời" của giáo viên: lời nhờ đang chờ mình trả lời (còn hạn, tiết còn cần người), tiết cần dạy bù
    chưa hẹn giờ, tiết chưa có ghi chú bàn giao (ca của mình đã duyệt, tiết chưa diễn ra, không phải tiết dạy bù)."""
    from src.services.handover import is_editable_period

    now = clock.now()
    today = _local_today(now)
    items: list[TodoItem] = []
    reqs = session.scalars(
        select(CoverRequest)
        .where(
            CoverRequest.tenant_id == user.tenant_id, CoverRequest.teacher_id == user.id, CoverRequest.status == PENDING
        )  # fmt: skip
        .order_by(CoverRequest.deadline_at)
    )
    for r in reqs:
        p = session.get(CasePeriod, r.case_period_id)
        if _aware(r.deadline_at) > now and p is not None and p.status == pf.OPEN:
            items.append(TodoItem("cover_request", r.case_id, p, r))
    mine = session.scalars(
        select(Case)
        .where(
            Case.tenant_id == user.tenant_id, Case.requester_id == user.id, Case.state.in_(pf.POST_APPROVAL_STATES)
        )  # fmt: skip
        .order_by(Case.date_from, Case.id)
    )
    for case in mine:
        rows = periods.list_periods(session, case)
        noted = set(session.scalars(select(LessonHandover.case_period_id).where(LessonHandover.case_id == case.id)))
        for p in rows:
            if p.status == pf.MAKEUP and p.makeup_period is None:
                items.append(TodoItem("makeup_unscheduled", case.id, p))
        for p in rows:
            if p.status != pf.MAKEUP and is_editable_period(p, today) and p.id not in noted:
                items.append(TodoItem("handover_missing", case.id, p))
    return items


@dataclass
class OpenPeriod:
    case: Case
    period: CasePeriod
    phase: str
    urgency: int
    start: datetime
    request: CoverRequest | None
    reopened: dict[str, Any] | None


def _reopen_info(session: Session, case: Case) -> dict[str, dict[str, Any]]:
    """{period_id: lý do tiết quay lại cần người gần nhất}: không nhận, quá hạn, xin miễn, người thay vắng."""
    out: dict[str, dict[str, Any]] = {}
    rows = session.scalars(
        select(AuditLog)
        .where(
            AuditLog.tenant_id == case.tenant_id,
            AuditLog.case_id == case.id,
            AuditLog.action.in_((AUDIT_DECLINE, AUDIT_EXPIRE, AUDIT_NO_SHOW, AUDIT_WITHDRAW)),
        )
        .order_by(AuditLog.id)
    )
    for a in rows:
        d = a.tool_result or {}
        kind = {AUDIT_DECLINE: "declined", AUDIT_EXPIRE: "expired", AUDIT_NO_SHOW: "no_show"}.get(a.action)
        if a.action == AUDIT_WITHDRAW:
            if d.get("mode") != "release":
                continue  # xin miễn kiểu cũ (chờ xử lý) không làm tiết quay lại open
            kind = "withdrawn"
        ids = [d["period_id"]] if "period_id" in d else [e.get("period_id") for e in d.get("periods", [])]
        info = {"kind": kind, "reason": d.get("reason"), "by": a.actor_id or d.get("teacher_id"), "at": a.at}
        for pid in ids:
            if pid:
                out[pid] = info
    return out


def open_periods(session: Session, user: CurrentUser, config: ApprovalConfig | None = None) -> list[OpenPeriod]:
    """ "Tiết cần người" của người điều phối, sắp theo độ gấp: tiết hôm nay chưa qua (phân công thẳng) -> tiết đã qua
    chưa có người (ghi nhận lớp tự học) -> tiết ngày khác chưa nhờ ai -> tiết ngày khác đang chờ trả lời lời nhờ; cùng
    độ gấp thì giờ vào tiết sớm trước."""
    cfg = _cfg(config)
    now = clock.now()
    today = _local_today(now)
    actor = case_svc._actor(session, user, cfg)
    cases = session.scalars(case_svc._scoped_cases(session, user, cfg).where(Case.state.in_(pf.POST_APPROVAL_STATES)))
    out: list[OpenPeriod] = []
    for case in cases:
        try:
            coordinator_authority(case_svc._facts(session, case, cfg), actor, cfg)
        except Forbidden:
            continue
        open_rows = [p for p in periods.list_periods(session, case) if p.status == pf.OPEN]
        if not open_rows:
            continue
        reopened = _reopen_info(session, case)
        pending = {
            r.case_period_id: r
            for r in session.scalars(
                select(CoverRequest).where(CoverRequest.case_id == case.id, CoverRequest.status == PENDING)
            )
            if _aware(r.deadline_at) > now
        }
        for p in open_rows:
            ph = bell.phase(p.date, p.period, now)
            req = pending.get(p.id)
            if ph == bell.FINISHED:
                urgency = PASSED
            elif p.date == today:
                urgency = URGENT_TODAY
            else:
                urgency = FUTURE_ASKED if req else FUTURE
            out.append(OpenPeriod(case, p, ph, urgency, _start(p), req, reopened.get(p.id)))
    out.sort(key=lambda x: (x.urgency, x.start, x.period.id))
    return out


def today_periods(session: Session, user: CurrentUser, config: ApprovalConfig | None = None) -> list[dict[str, Any]]:
    """Tiết dạy thay HÔM NAY trong phạm vi người dùng xem được, kèm trạng thái theo giờ:
    upcoming (sắp dạy) / in_progress (đang dạy) / taught (đã dạy) / needs_cover (chưa có người) /
    self_study (lớp tự học, chờ dạy bù) / exemption_requested."""
    cfg = _cfg(config)
    now = clock.now()
    today = _local_today(now)
    cases = session.scalars(
        case_svc._scoped_cases(session, user, cfg).where(
            Case.state.in_(pf.POST_APPROVAL_STATES | {COMPLETED}), Case.date_from <= today, Case.date_to >= today
        )
    )
    out = []
    for case in cases:
        current = periods.current_proposals(session, case)
        for p in periods.list_periods(session, case):
            if p.date != today:
                continue
            ph = bell.phase(p.date, p.period, now)
            prop = current.get(p.id)
            if p.status == pf.DONE:
                display = "taught"
            elif p.status == pf.ASSIGNED:
                display = "in_progress" if ph == bell.IN_PROGRESS else "upcoming" if ph == bell.UPCOMING else "taught"
            elif p.status == pf.MAKEUP:
                display = "self_study"
            elif p.status == pf.OPEN:
                display = "needs_cover"
            else:
                display = p.status
            start, end = (_start(p), None) if p.period is None else bell.window(p.date, p.period)
            out.append({"case": case, "period": p, "phase": ph, "display": display, "start": start, "end": end,
                        "teacher_id": prop.teacher_id if prop else None})  # fmt: skip
    out.sort(key=lambda x: (x["start"], x["period"].id))
    return out
