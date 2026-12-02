from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core import ranking
from src.core.approval_config import ApprovalConfig
from src.db.models import Case, CasePeriod, ExamSlot, SubstituteProposal, TimetableSlot, User
from src.models.cards import Alternative, ImpactNote, PersonRef, Proposal
from src.packs import Pack
from src.services import periods, substitutes
from src.services.cases import is_substitute, substitute_campus

CAMPUS_UNKNOWN = "Đơn và người xin nghỉ đều chưa có cơ sở: gợi ý gồm người ở mọi cơ sở, kiểm tra cơ sở trước khi bố trí."


@dataclass(frozen=True)
class Plan:
    suggestions: dict[str, Proposal]
    impact: tuple[ImpactNote, ...]


def _week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _need(p: CasePeriod) -> ranking.Need:
    return ranking.Need(p.id, p.date, p.period, p.class_id, p.subject)


def build_world(
    session: Session, case: Case, needs: list[CasePeriod], cfg: ApprovalConfig, *, exclude: dict[str, set[str]]
) -> ranking.World:
    tenant = case.tenant_id
    campus = substitute_campus(session, case, cfg)
    people = [
        u
        for u in session.scalars(
            select(User)
            .where(
                User.tenant_id == tenant,
                User.id != case.requester_id,
                *([User.campus_id == campus] if campus else []),
            )
            .order_by(User.id)
        )
        if is_substitute(u, cfg)
    ]
    ids = [u.id for u in people]
    days = sorted({p.date for p in needs})
    first, last = days[0], days[-1]
    range_from = min(_week_start(first), first.replace(day=1))
    next_month = (last.replace(day=28) + timedelta(days=4)).replace(day=1)
    range_to = max(_week_start(last) + timedelta(days=6), next_month - timedelta(days=1))

    slots_by_teacher: dict[str, list[TimetableSlot]] = defaultdict(list)
    if ids:
        for slot in session.scalars(select(TimetableSlot).where(TimetableSlot.tenant_id == tenant, TimetableSlot.teacher_id.in_(ids))):
            slots_by_teacher[slot.teacher_id].append(slot)

    teachers: list[ranking.Teacher] = []
    for u in people:
        mine = [s for s in slots_by_teacher[u.id] if periods.slot_valid_on(s, first) or periods.slot_valid_on(s, last)]
        teachers.append(
            ranking.Teacher(
                id=u.id,
                name=u.name,
                department=u.department,
                subjects=frozenset(s.subject for s in mine),
                classes=frozenset(s.class_id for s in mine),
            )
        )

    busy: set[tuple[str, date, int]] = set()
    day_load: Counter = Counter()
    week_load: Counter = Counter()
    d = range_from
    while d <= range_to:
        if d.weekday() < 6:
            for tid, slots in slots_by_teacher.items():
                lessons = {s.period for s in slots if s.weekday == d.isoweekday() and periods.slot_valid_on(s, d)}
                for period in lessons:
                    busy.add((tid, d, period))
                if lessons:
                    day_load[(tid, d)] += len(lessons)
                    week_load[(tid, ranking.iso_week(d))] += len(lessons)
        d += timedelta(days=1)

    month_subs: Counter = Counter()
    if ids:
        rows = session.execute(
            select(SubstituteProposal.teacher_id, CasePeriod.date, CasePeriod.period)
            .join(CasePeriod, CasePeriod.id == SubstituteProposal.case_period_id)
            .where(
                SubstituteProposal.tenant_id == tenant,
                SubstituteProposal.teacher_id.in_(ids),
                SubstituteProposal.status.in_((*substitutes.ACTIVE_STATUSES, substitutes.DONE)),
                CasePeriod.date >= range_from,
                CasePeriod.date <= range_to,
            )
        )
        for tid, day, period in rows:
            if period is not None:
                busy.add((tid, day, period))
            day_load[(tid, day)] += 1
            week_load[(tid, ranking.iso_week(day))] += 1
            month_subs[(tid, (day.year, day.month))] += 1

    year_subs: Counter = Counter()
    if ids:
        year_rows = session.execute(
            select(SubstituteProposal.teacher_id)
            .join(CasePeriod, CasePeriod.id == SubstituteProposal.case_period_id)
            .where(
                SubstituteProposal.tenant_id == tenant,
                SubstituteProposal.teacher_id.in_(ids),
                SubstituteProposal.status.in_((*substitutes.ACTIVE_STATUSES, substitutes.DONE)),
                CasePeriod.date >= ranking.school_year_start(first),
            )
        )
        year_subs.update(tid for (tid,) in year_rows)

    on_leave: set[tuple[str, date]] = set()
    if ids:
        leaves = session.scalars(
            select(Case).where(
                Case.tenant_id == tenant,
                Case.requester_id.in_(ids),
                Case.id != case.id,
                Case.state.not_in(periods.LEAVE_IGNORED_STATES),
                Case.date_from <= last,
                Case.date_to >= first,
            )
        )
        for leave in leaves:
            for day in days:
                if leave.date_from <= day <= leave.date_to:
                    on_leave.add((leave.requester_id, day))

    requester = session.get(User, case.requester_id)
    return ranking.World(
        teachers=teachers,
        absent_department=requester.department if requester else None,
        busy=frozenset(busy),
        on_leave=frozenset(on_leave),
        day_load=day_load,
        week_load=week_load,
        month_substitutes=month_subs,
        year_substitutes=year_subs,
        exclude={k: frozenset(v) for k, v in exclude.items()},
    )


def exam_slots(session: Session, tenant_id: str, days: list[date]) -> frozenset[tuple[str, date, int]]:
    if not days:
        return frozenset()
    rows = session.execute(
        select(ExamSlot.class_id, ExamSlot.date, ExamSlot.period).where(
            ExamSlot.tenant_id == tenant_id, ExamSlot.date >= min(days), ExamSlot.date <= max(days)
        )
    )
    return frozenset((c, d, p) for c, d, p in rows)


def _alt(choice: ranking.Choice) -> Alternative:
    return Alternative(teacher=PersonRef(id=choice.teacher.id, name=choice.teacher.name), reason="; ".join(choice.reasons))


def to_proposal(s: ranking.Suggestion, note: str | None) -> Proposal:
    if s.best is not None:
        return Proposal(
            teacher=PersonRef(id=s.best.teacher.id, name=s.best.teacher.name),
            reason=s.reason,
            fallbacks=[_alt(c) for c in s.fallbacks],
            ranking_note=note,
            warnings=list(s.warnings),
        )
    guard = PersonRef(id=s.supervisor.teacher.id, name=s.supervisor.teacher.name) if s.supervisor else None
    return Proposal(
        teacher=None,
        makeup_date=s.makeup_date,
        reason=s.reason,
        ranking_note=None,
        supervisor=guard,
        warnings=list(s.warnings),
    )


def _limits(rule) -> ranking.Limits:
    hc = rule.hard_constraints
    return ranking.Limits(
        max_per_day=hc.max_periods_per_day,
        max_per_week=hc.max_periods_per_week,
        require_same_subject=hc.require_same_subject,
        no_timetable_conflict=hc.no_timetable_conflict,
        makeup_without_same_subject=rule.no_same_subject == "makeup",
    )


@dataclass(frozen=True)
class Replay:
    ranked: tuple[ranking.Choice, ...]
    excluded: dict[str, int]
    criteria: tuple[str, ...]
    ranked_by_pack: bool


def _one_less[K](counts: Mapping[K, int], key: K) -> dict[K, int]:
    return {**counts, key: max(counts.get(key, 0) - 1, 0)}


def replay_for_period(
    session: Session, case: Case, period: CasePeriod, chosen_id: str, counted: bool, cfg: ApprovalConfig, pack: Pack | None
) -> Replay | None:
    if pack is None or pack.substitute is None or period.period is None:
        return None
    rule = pack.substitute
    world = build_world(session, case, [period], cfg, exclude={})
    if counted:
        d = period.date
        world.year_substitutes = _one_less(world.year_substitutes, chosen_id)
        world.month_substitutes = _one_less(world.month_substitutes, (chosen_id, (d.year, d.month)))
        world.day_load = _one_less(world.day_load, (chosen_id, d))
        world.week_load = _one_less(world.week_load, (chosen_id, ranking.iso_week(d)))
        world.busy = world.busy - {(chosen_id, d, period.period)}
    if rule.warn_on_exam:
        world.exams = exam_slots(session, case.tenant_id, [period.date])
    limits = _limits(rule)
    [result] = ranking.suggest(
        [_need(period)],
        world,
        limits,
        top_n=max(len(world.teachers), 1),
        soft_preferences=rule.soft_preferences,
        rank_candidates=rule.rank_candidates,
    )
    ranked = (*([result.best] if result.best else []), *result.fallbacks)
    criteria = ranking.criteria_in_effect(rule.soft_preferences) if rule.rank_candidates else ()
    return Replay(ranked, dict(result.excluded), criteria, rule.rank_candidates)


def suggest_for_periods(
    session: Session, case: Case, targets: list[CasePeriod], cfg: ApprovalConfig, pack: Pack | None
) -> Plan:
    if pack is None or pack.substitute is None or not targets:
        return Plan({}, ())
    rule = pack.substitute
    ever: dict[str, set[str]] = defaultdict(set)
    for prop in substitutes.list_proposals(session, case):
        if prop.case_period_id:
            ever[prop.case_period_id].add(prop.teacher_id)
    world = build_world(session, case, targets, cfg, exclude=ever)
    if rule.warn_on_exam:
        world.exams = exam_slots(session, case.tenant_id, [p.date for p in targets])
    limits = _limits(rule)
    results = ranking.suggest(
        [_need(p) for p in targets],
        world,
        limits,
        top_n=rule.top_n,
        soft_preferences=rule.soft_preferences,
        rank_candidates=rule.rank_candidates,
    )
    note = ranking.RANKING_NOTE if rule.rank_candidates else ranking.UNRANKED_NOTE
    proposals = {s.need.period_id: to_proposal(s, note) for s in results}
    impact = tuple(ImpactNote(text=t, tone=tone) for t, tone in ranking.impact_lines(results))
    if cfg.substitute_same_campus and substitute_campus(session, case, cfg) is None:
        impact = (ImpactNote(text=CAMPUS_UNKNOWN, tone="warning"), *impact)
    return Plan(proposals, impact)
