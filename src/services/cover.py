from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core import bell, clock
from src.core import period_fsm as pf
from src.core.approval_config import ApprovalConfig, get_approval_config
from src.core.auth import CurrentUser
from src.core.errors import Forbidden, InvalidTransition, NotFound, ValidationFailed, VersionConflict
from src.core.fsm import COMPLETED, Action, coordinator_authority
from src.db.models import AuditLog, Case, CasePeriod, LessonHandover, SubstituteProposal, TimetableSlot
from src.services import cases as case_svc
from src.services import periods, substitutes
from src.services.audit import record_audit
from src.services.calendar import teaching_days

AUDIT_CONFIRM, AUDIT_DECLINE = "cover.confirm", "cover.decline"
AUDIT_NO_SHOW, AUDIT_AUTO_DONE, AUDIT_MAKEUP_SLOT = "cover.no_show", "case.auto_done", "case.makeup_slot"
AUDIT_ON_LEAVE = "cover.on_leave"
AUDIT_WITHDRAW = f"case.{Action.REQUEST_EXEMPTION.value}"
COORDINATOR_ONLY_REASON_ACTIONS = frozenset({AUDIT_DECLINE})
SELF_STUDY_NOTE = "Lớp tự học: tiết đã qua mà không có người dạy thay, cần dạy bù"

MAKEUP_HORIZON_DAYS = 21
MAKEUP_OPTION_LIMIT = 20

URGENT_TODAY, PASSED, FUTURE = 0, 1, 2


def _cfg(config: ApprovalConfig | None) -> ApprovalConfig:
    return config or get_approval_config()


def _aware(value: datetime) -> datetime:
    """SQLite trả datetime không múi giờ (đã lưu theo UTC); Postgres trả có múi giờ."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def _local_today(now: datetime) -> date:
    return now.astimezone(clock.VN_TZ).date()


def _start(p: CasePeriod) -> datetime:
    return bell.start_of(p.date, p.period)


def _period_and_case(
    session: Session, user: CurrentUser, period_id: str, cfg: ApprovalConfig
) -> tuple[CasePeriod, Case]:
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


def sees_decline_reason(session: Session, user: CurrentUser, case: Case, config: ApprovalConfig | None = None) -> bool:
    from src.core import role_rules

    cfg = _cfg(config)
    if user.id == case.requester_id:
        return False
    if user.role in role_rules.audit_roles(cfg):
        return True
    try:
        coordinator_authority(case_svc._facts(session, case, cfg), case_svc._actor(session, user, cfg), cfg)
    except Forbidden:
        return False
    return True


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


def _cas_proposal(session: Session, prop: SubstituteProposal, **values: Any) -> None:
    result = session.execute(
        update(SubstituteProposal)
        .where(
            SubstituteProposal.id == prop.id,
            SubstituteProposal.status == substitutes.ASSIGNED,
            SubstituteProposal.confirmed_at.is_(None),
        )
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        raise VersionConflict("Phân công vừa được thay đổi; tải lại rồi thử lại")
    session.refresh(prop)


def sweep(
    session: Session, tenant_id: str, *, now: datetime | None = None, config: ApprovalConfig | None = None
) -> dict:
    cfg = _cfg(config)
    now = now or clock.now()
    today = _local_today(now)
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
        day, number = (p.date, p.period) if p.status == pf.ASSIGNED else (p.makeup_date, p.makeup_period)
        schedule = bell.bell(day)
        if number in schedule and bell.phase(day, number, now, schedule) == bell.FINISHED:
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
    return {"done": done}


def sweep_all(session: Session, *, now: datetime | None = None, config: ApprovalConfig | None = None) -> dict:
    tenants = session.scalars(select(Case.tenant_id).where(Case.state.in_(pf.POST_APPROVAL_STATES)).distinct()).all()
    total = 0
    for tenant_id in tenants:
        total += sweep(session, tenant_id, now=now, config=config)["done"]
        session.commit()
    return {"tenants": len(tenants), "done": total}


def reply_open(prop: SubstituteProposal, now: datetime) -> bool:
    return (
        prop.status == substitutes.ASSIGNED
        and prop.confirmed_at is None
        and prop.respond_by is not None
        and now < _aware(prop.respond_by)
    )


def _my_assignment(
    session: Session, user: CurrentUser, period_id: str, cfg: ApprovalConfig
) -> tuple[CasePeriod, Case, SubstituteProposal]:
    p, case = _period_and_case(session, user, period_id, cfg)
    _require_post_approval(session, case, cfg)
    prop = substitutes.active_proposal(session, p) if p.status == pf.ASSIGNED else None
    if prop is None or prop.teacher_id != user.id:
        raise Forbidden("Chỉ người được phân công dạy thay tiết này mới trả lời được")
    return p, case, prop


def _require_reply_open(p: CasePeriod, prop: SubstituteProposal, now: datetime) -> None:
    if prop.confirmed_at is not None:
        raise InvalidTransition("Bạn đã xác nhận dạy thay tiết này; có việc đột xuất thì dùng xin miễn")
    if prop.respond_by is None:
        raise InvalidTransition(
            f"Phân công {periods.period_label(p)} đã có hiệu lực (tiết gấp hoặc tổ trưởng đã giữ phân công): không cần xác nhận "
            "hay từ chối; có việc đột xuất thì dùng xin miễn"
        )
    if now >= _aware(prop.respond_by):
        raise InvalidTransition(
            f"Đã quá hạn trả lời ({_aware(prop.respond_by).astimezone(clock.VN_TZ):%H:%M %d/%m}): coi như đã nhận; "
            "có việc đột xuất thì dùng xin miễn"
        )


def confirm(session: Session, user: CurrentUser, period_id: str, config: ApprovalConfig | None = None) -> Case:
    cfg = _cfg(config)
    now = clock.now()
    p, case, prop = _my_assignment(session, user, period_id, cfg)
    _require_reply_open(p, prop, now)
    if periods.on_pending_leave(p, periods.pending_leaves(session, user.tenant_id, user.id)):
        raise InvalidTransition(periods.LEAVE_PENDING_DENIED)
    _cas_proposal(session, prop, confirmed_at=now)
    _audit(session, case.id, case.tenant_id, user.id, AUDIT_CONFIRM,
           {"period_id": p.id, "proposal_id": prop.id, "teacher_id": user.id})  # fmt: skip
    session.flush()
    return case


def decline(
    session: Session, user: CurrentUser, period_id: str, reason: str, config: ApprovalConfig | None = None
) -> Case:
    cfg = _cfg(config)
    reason = (reason or "").strip()
    if not reason:
        raise ValidationFailed("Từ chối phải kèm lý do", fields=["reason"])
    now = clock.now()
    p, case, prop = _my_assignment(session, user, period_id, cfg)
    _require_reply_open(p, prop, now)
    _cas_proposal(session, prop, status=substitutes.DECLINED, decline_reason=reason)
    periods.set_status(session, p, pf.ASSIGNED, pf.OPEN)
    _rederive(session, case, cfg, actor_id=user.id, action=AUDIT_DECLINE,
              entries=[_entry(p, pf.ASSIGNED, teacher_id=user.id)],
              extra={"period_id": p.id, "proposal_id": prop.id, "teacher_id": user.id, "reason": reason})  # fmt: skip
    session.flush()
    return case


def withdraw(
    session: Session, user: CurrentUser, period_id: str, reason: str, config: ApprovalConfig | None = None
) -> Case:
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
    now = clock.now()
    if bell.phase(p.date, p.period, now) != bell.UPCOMING:
        raise InvalidTransition(f"{periods.period_label(p)} đã bắt đầu hoặc đã qua, không xin miễn được")
    if reply_open(prop, now):
        raise InvalidTransition("Còn trong hạn trả lời phân công: hãy dùng từ chối kèm lý do")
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


def release_for_leave(session: Session, leave: Case, *, actor_id: str, config: ApprovalConfig | None = None) -> list[str]:
    """Đơn nghỉ được duyệt: tiết dạy thay trong ngày nghỉ về lại tổ trưởng, giờ dạy bù đã hẹn phải hẹn lại."""
    teacher = leave.requester_id
    freed: dict[str, list[dict[str, Any]]] = defaultdict(list)
    duties = periods.duties_on(session, leave.tenant_id, teacher, leave.date_from, leave.date_to)
    texts = [periods.duty_text(p) for p in duties]
    for p in duties:
        was = p.status
        if was == pf.MAKEUP:
            old = {"old_makeup_date": p.makeup_date.isoformat(), "old_makeup_period": p.makeup_period}
            periods.set_status(session, p, was, was, makeup_date=None, makeup_period=None)
            freed[p.case_id].append(_entry(p, was, **old))
            continue
        substitutes.active_proposal(session, p).status = substitutes.RELEASED
        periods.set_status(session, p, was, pf.OPEN)
        freed[p.case_id].append(_entry(p, was, teacher_id=teacher))
    for case_id, entries in sorted(freed.items()):
        _rederive(session, session.get(Case, case_id), _cfg(config), actor_id=actor_id, action=AUDIT_ON_LEAVE,
                  entries=entries, extra={"teacher_id": teacher})  # fmt: skip
    session.flush()
    return texts


def _done_proposal(session: Session, p: CasePeriod) -> SubstituteProposal | None:
    return session.scalars(
        select(SubstituteProposal)
        .where(
            SubstituteProposal.case_period_id == p.id,
            SubstituteProposal.tenant_id == p.tenant_id,
            SubstituteProposal.status == substitutes.DONE,
        )
        .order_by(SubstituteProposal.rank.desc())
    ).first()


def no_show(session: Session, user: CurrentUser, period_id: str, config: ApprovalConfig | None = None) -> Case:
    cfg = _cfg(config)
    p, case = _period_and_case(session, user, period_id, cfg)
    facts = case_svc._facts(session, case, cfg)
    if not (p.status == pf.DONE and case.state == COMPLETED):
        pf.check_case_state(facts)
    coordinator_authority(facts, case_svc._actor(session, user, cfg), cfg)
    if p.status == pf.ASSIGNED:
        prop = substitutes.active_proposal(session, p)
    elif p.status == pf.DONE and p.period is not None:
        prop = _done_proposal(session, p)
        if prop is None:
            raise InvalidTransition("Tiết này không có người dạy thay để báo vắng")
    else:
        raise InvalidTransition(f"Chỉ báo vắng tiết đã có người nhận, tiết đang ở '{p.status}'")
    if p.date != clock.local_now().date():
        raise InvalidTransition("Chỉ báo người dạy thay vắng cho tiết hôm nay")
    absent = prop.teacher_id if prop else None
    if prop is not None:
        prop.status = substitutes.RELEASED
    old = p.status
    periods.set_status(session, p, old, pf.OPEN)
    _rederive(session, case, cfg, actor_id=user.id, action=AUDIT_NO_SHOW,
              entries=[_entry(p, old, teacher_id=absent)], extra={"teacher_id": absent})  # fmt: skip
    session.flush()
    return case


def self_study(session: Session, user: CurrentUser, period_id: str, config: ApprovalConfig | None = None) -> Case:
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


def _require_makeup_editor(session: Session, user: CurrentUser, case: Case, cfg: ApprovalConfig) -> None:
    if user.id == case.requester_id:
        _require_post_approval(session, case, cfg)
        return
    _require_coordinator(session, user, case, cfg)


def slot_conflict(session: Session, case: Case, p: CasePeriod, day: date, period_no: int, now: datetime) -> str | None:
    teacher = case.requester_id
    schedule = bell.bell(day)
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
    cfg = _cfg(config)
    p, case = _makeup_period(session, user, period_id, cfg)
    now = clock.now()
    first = max(p.date + timedelta(days=1), _local_today(now))
    out: list[tuple[date, int]] = []
    for day in teaching_days(first, first + timedelta(days=MAKEUP_HORIZON_DAYS)):
        for period_no in sorted(bell.bell(day)):
            if slot_conflict(session, case, p, day, period_no, now) is None:
                out.append((day, period_no))
                if len(out) >= MAKEUP_OPTION_LIMIT:
                    return out
    return out


def set_makeup_slot(
    session: Session, user: CurrentUser, period_id: str, day: date, period_no: int, config: ApprovalConfig | None = None
) -> CasePeriod:
    cfg = _cfg(config)
    p, case = _makeup_period(session, user, period_id, cfg)
    why = slot_conflict(session, case, p, day, period_no, clock.now())
    if why:
        raise ValidationFailed(f"Không hẹn dạy bù được tiết {period_no} ngày {day.isoformat()}: {why}",
                               fields=["date", "period"])  # fmt: skip
    old = {"makeup_date": p.makeup_date.isoformat() if p.makeup_date else None, "makeup_period": p.makeup_period}
    try:
        with session.begin_nested():
            periods.set_status(session, p, pf.MAKEUP, pf.MAKEUP, makeup_date=day, makeup_period=period_no)
    except IntegrityError:
        raise VersionConflict(
            f"Lớp {p.class_id} vừa được hẹn dạy bù tiết {period_no} ngày {day.isoformat()}; chọn giờ khác"
        ) from None
    _audit(session, case.id, case.tenant_id, user.id, AUDIT_MAKEUP_SLOT,
           {"period_id": p.id, "old": old, "makeup_date": day.isoformat(), "makeup_period": period_no})  # fmt: skip
    session.flush()
    return p


@dataclass
class TodoItem:
    kind: str
    case_id: str
    period: CasePeriod
    assignment: SubstituteProposal | None = None
    needs_reply: bool = False


def todo(session: Session, user: CurrentUser) -> list[TodoItem]:
    from src.services.handover import is_editable_period

    now = clock.now()
    today = _local_today(now)
    items: list[TodoItem] = []
    mine_assigned = session.execute(
        select(SubstituteProposal, CasePeriod)
        .join(CasePeriod, CasePeriod.id == SubstituteProposal.case_period_id)
        .join(Case, Case.id == CasePeriod.case_id)
        .where(
            SubstituteProposal.tenant_id == user.tenant_id,
            SubstituteProposal.teacher_id == user.id,
            SubstituteProposal.status == substitutes.ASSIGNED,
            CasePeriod.status == pf.ASSIGNED,
            CasePeriod.date >= today,
            Case.state.in_(pf.POST_APPROVAL_STATES),
        )
    ).all()
    assigned_items = []
    leaves = periods.pending_leaves(session, user.tenant_id, user.id) if mine_assigned else []
    for prop, p in mine_assigned:
        if bell.phase(p.date, p.period, now) != bell.UPCOMING:
            continue
        needs = reply_open(prop, now) and not periods.on_pending_leave(p, leaves)
        if needs or prop.respond_by is None or p.date == today:
            assigned_items.append(TodoItem("cover_assignment", p.case_id, p, prop, needs))
    assigned_items.sort(key=lambda i: (_start(i.period), i.period.id))
    items += assigned_items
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
    reopened: dict[str, Any] | None


def _reopen_info(session: Session, case: Case) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    rows = session.scalars(
        select(AuditLog)
        .where(
            AuditLog.tenant_id == case.tenant_id,
            AuditLog.case_id == case.id,
            AuditLog.action.in_((AUDIT_DECLINE, AUDIT_NO_SHOW, AUDIT_WITHDRAW, AUDIT_ON_LEAVE)),
        )
        .order_by(AuditLog.id)
    )
    for a in rows:
        d = a.tool_result or {}
        kind = {AUDIT_DECLINE: "declined", AUDIT_NO_SHOW: "no_show", AUDIT_ON_LEAVE: "on_leave"}.get(a.action)
        if a.action == AUDIT_WITHDRAW:
            if d.get("mode") != "release":
                continue
            kind = "withdrawn"
        ids = [e.get("period_id") for e in d.get("periods", [])] or [d.get("period_id")]
        by = d.get("teacher_id") if a.action == AUDIT_ON_LEAVE else a.actor_id or d.get("teacher_id")
        info = {"kind": kind, "reason": d.get("reason"), "by": by, "at": a.at}
        for pid in ids:
            if pid:
                out[pid] = info
    return out


def open_periods(session: Session, user: CurrentUser, config: ApprovalConfig | None = None) -> list[OpenPeriod]:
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
        for p in open_rows:
            ph = bell.phase(p.date, p.period, now)
            if ph == bell.FINISHED:
                urgency = PASSED
            elif p.date == today:
                urgency = URGENT_TODAY
            else:
                urgency = FUTURE
            out.append(OpenPeriod(case, p, ph, urgency, _start(p), reopened.get(p.id)))
    out.sort(key=lambda x: (x.urgency, x.start, x.period.id))
    return out


def today_periods(session: Session, user: CurrentUser, config: ApprovalConfig | None = None) -> list[dict[str, Any]]:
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


def sweep_job() -> dict:
    from sqlalchemy.orm import sessionmaker

    from src.db.base import get_engine

    with sessionmaker(bind=get_engine(), expire_on_commit=False)() as session:
        return sweep_all(session)


async def sweep_loop(minutes: float) -> None:
    import asyncio
    import logging

    log = logging.getLogger(__name__)
    loop = asyncio.get_running_loop()
    while True:
        try:
            await loop.run_in_executor(None, sweep_job)
        except Exception:
            log.exception("Tự ghi đã dạy (sweep) lỗi; lượt sau thử lại")
        await asyncio.sleep(minutes * 60)
