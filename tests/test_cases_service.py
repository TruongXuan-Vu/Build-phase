"""Service ca nghỉ (Quy trình v2): giao dịch, version, audit, quyền theo ủy quyền."""

from datetime import date, timedelta

import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core import clock
from src.core.auth import CurrentUser
from src.core.errors import Forbidden, InvalidTransition, NotFound, ValidationFailed, VersionConflict
from src.core.workdays import working_days
from src.db.base import Base
from src.db.models import ApprovalStep, AuditLog, Campus, Case, Delegation, TimetableSlot, User
from src.services import cases as svc
from src.services import periods, substitutes
from src.services.cases import _cas_update


def user(id_, role, tenant="t1", department="Toán", campus="campus-a"):
    return CurrentUser(
        id=id_,
        tenant_id=tenant,
        email=f"{id_}@x.vn",
        name=id_,
        role=role,
        teacher_id=None,
        department=department,
        campus_id=campus,
    )


TEACHER = user("u-teacher", "teacher")
TEACHER2 = user("u-teacher2", "teacher")
TEACHER_VAN = user("u-teacher-van", "teacher", department="Văn")
HEAD = user("u-head", "dept_head")
HEAD_VAN = user("u-head-van", "dept_head", department="Văn")
PRINCIPAL = user("u-principal", "principal", department=None, campus=None)
BGH_A = user("u-bgh-a", "bgh", department=None)
BGH_B = user("u-bgh-b", "bgh", department=None, campus="campus-b")
PRINCIPAL_T2 = user("u-principal-t2", "principal", tenant="t2", department=None, campus=None)
ALL_USERS = [TEACHER, TEACHER2, TEACHER_VAN, HEAD, HEAD_VAN, PRINCIPAL, BGH_A, BGH_B, PRINCIPAL_T2]

# 2026-11-23 là thứ Hai
MON, TUE, WED, FRI = date(2026, 11, 23), date(2026, 11, 24), date(2026, 11, 25), date(2026, 11, 27)
SAT, SUN = date(2026, 11, 28), date(2026, 11, 29)


@pytest.fixture(autouse=True)
def set_today(monkeypatch):
    """Cố định "hôm nay" (giờ Việt Nam) SAU mọi ngày dùng trong test, để người thay báo xong được các tiết mẫu. Trả hàm
    `set_today(ngày)` để đổi trong test (kiểm tra báo hoàn thành sớm hơn ngày dạy)."""
    state = {"today": date(2026, 12, 31)}
    monkeypatch.setattr(clock, "today", lambda: state["today"])

    def _set(day):
        state["today"] = day if isinstance(day, date) else date.fromisoformat(day)

    return _set


@pytest.fixture
def session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        s.add_all([Campus(id="campus-a", tenant_id="t1", name="A"), Campus(id="campus-b", tenant_id="t1", name="B")])
        s.flush()
        s.add_all(
            User(
                id=u.id,
                tenant_id=u.tenant_id,
                email=u.email,
                name=u.name,
                role=u.role,
                department=u.department,
                campus_id=u.campus_id,
                password_hash="x",
            )
            for u in ALL_USERS
        )
        s.commit()
        yield s


def grant(session, delegate="u-bgh-a", campus="campus-a", start=-1, end=30, revoked=False):
    today = clock.today()
    session.add(
        Delegation(
            id=f"d-{delegate}-{campus}-{start}-{end}-{int(revoked)}",
            tenant_id="t1",
            principal_id="u-principal",
            delegate_id=delegate,
            campus_id=campus,
            valid_from=today + timedelta(days=start),
            valid_to=today + timedelta(days=end),
            revoked_at=clock.now() if revoked else None,
        )
    )
    session.commit()


def draft(session, *, date_to=TUE, urgent=False, owner=TEACHER):
    c = svc.create_draft(
        session, owner, leave_type="annual", date_from=MON, date_to=date_to, reason="Việc gia đình", urgent=urgent
    )
    session.commit()
    return c


def counts(session, case):
    audit = session.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.case_id == case.id))
    steps = session.scalar(select(func.count()).select_from(ApprovalStep).where(ApprovalStep.case_id == case.id))
    return audit, steps


def awaiting_substitute(session, owner=TEACHER, approver=PRINCIPAL):
    c = draft(session, owner=owner)
    svc.submit(session, owner, c.id, 1)
    svc.decide(session, approver, c.id, action="approve", version=2)
    session.commit()
    return c


def test_working_days_skips_weekends_and_holidays():
    assert working_days(MON, TUE) == 2
    assert working_days(MON, SUN) == 5
    assert working_days(SAT, SUN) == 0
    assert working_days(MON, FRI, holidays={WED}) == 4
    with pytest.raises(ValueError):
        working_days(TUE, MON)


# ---------- tạo / sửa ----------


def test_create_draft_copies_campus_and_audits(session):
    c = draft(session)
    assert (c.state, c.version, c.requester_id, c.tenant_id, c.campus_id) == ("draft", 1, "u-teacher", "t1", "campus-a")
    [a] = svc.audit_trail(session, TEACHER, c.id)
    assert (a.action, a.actor_id, a.tool_result["campus_id"], a.pack_version) == (
        "case.create",
        "u-teacher",
        "campus-a",
        1,
    )


@pytest.mark.parametrize("who", [TEACHER, HEAD, BGH_A])
def test_teacher_dept_head_bgh_can_create(session, who):
    assert draft(session, owner=who).requester_id == who.id


def test_principal_cannot_create_a_case(session):
    with pytest.raises(Forbidden, match="ngoài hệ thống"):
        svc.create_draft(session, PRINCIPAL, leave_type="annual", date_from=MON, date_to=TUE, reason="x")
    assert session.scalar(select(func.count()).select_from(Case)) == 0


def test_create_rejects_bad_ranges(session):
    with pytest.raises(ValidationFailed) as e:
        svc.create_draft(session, TEACHER, leave_type="annual", date_from=TUE, date_to=MON, reason="x")
    assert e.value.fields == ["date_to"]
    with pytest.raises(ValidationFailed, match="ngày làm việc"):
        svc.create_draft(session, TEACHER, leave_type="annual", date_from=SAT, date_to=SUN, reason="x")


def test_patch_rules(session):
    c = draft(session)
    svc.patch(session, TEACHER, c.id, 1, {"reason": "Đổi", "date_to": WED})
    assert (c.version, c.reason, c.date_to) == (2, "Đổi", WED)
    assert svc.audit_trail(session, TEACHER, c.id)[-1].action == "case.update"
    with pytest.raises(NotFound):  # giáo viên khác không thấy đơn này
        svc.patch(session, TEACHER2, c.id, 2, {"reason": "x"})
    with pytest.raises(Forbidden):  # tổ trưởng cùng tổ thấy đơn nhưng không phải chủ đơn
        svc.patch(session, HEAD, c.id, 2, {"reason": "x"})
    with pytest.raises(VersionConflict):
        svc.patch(session, TEACHER, c.id, 9, {"reason": "x"})
    with pytest.raises(ValidationFailed):
        svc.patch(session, TEACHER, c.id, 2, {})
    svc.submit(session, TEACHER, c.id, 2)
    with pytest.raises(InvalidTransition, match="draft hoặc changes_requested"):
        svc.patch(session, TEACHER, c.id, 3, {"reason": "x"})


# ---------- luồng, version, audit ----------


def test_full_flow_one_audit_row_per_version_and_approval_step(session):
    c = draft(session)
    svc.submit(session, TEACHER, c.id, 1)
    svc.decide(session, PRINCIPAL, c.id, action="approve", version=2, note="OK")
    svc.assign_substitute(session, HEAD, c.id, teacher_id="u-teacher2", version=3)
    svc.report_done(session, TEACHER2, c.id, version=4)
    session.commit()
    assert (c.state, c.version) == ("completed", 5)
    rows = svc.audit_trail(session, PRINCIPAL, c.id)
    assert [r.action for r in rows] == ["case.create", "case.submit", "case.approve", "case.assign", "case.report_done"]
    assert [r.tool_result["version"] for r in rows] == [1, 2, 3, 4, 5] and len(rows) == c.version
    assert all(r.actor_id for r in rows)
    [step] = svc.list_steps(session, c)
    assert (step.level, step.approver_id, step.decision, step.note) == (1, "u-principal", "approve", "OK")


def test_delegated_approval_records_acting_for_in_audit(session):
    grant(session)
    c = draft(session)
    svc.submit(session, TEACHER, c.id, 1)
    svc.decide(session, BGH_A, c.id, action="approve", version=2)
    approve = svc.audit_trail(session, PRINCIPAL, c.id)[-1]
    assert (approve.actor_id, approve.tool_result["acting_for"]) == ("u-bgh-a", "u-principal")


def test_stale_version_conflicts_and_leaves_no_trace(session):
    c = draft(session)
    before = counts(session, c)
    with pytest.raises(VersionConflict):
        svc.submit(session, TEACHER, c.id, 99)
    svc.submit(session, TEACHER, c.id, 1)
    after = counts(session, c)
    for call in (
        lambda: svc.decide(session, PRINCIPAL, c.id, action="approve", version=1),
        lambda: svc.cancel(session, TEACHER, c.id, 1),
    ):
        with pytest.raises(VersionConflict):
            call()
    assert counts(session, c) == after and before == (1, 0) and after == (2, 0)
    assert (c.state, c.version) == ("awaiting_approval", 2)


def test_refused_transitions_write_nothing(session):
    c = draft(session)
    svc.submit(session, TEACHER, c.id, 1)
    before = counts(session, c)
    with pytest.raises(Forbidden):  # tổ trưởng không duyệt
        svc.decide(session, HEAD, c.id, action="approve", version=2)
    with pytest.raises(NotFound):  # bgh chưa có ủy quyền cho cơ sở: không thấy ca
        svc.decide(session, BGH_A, c.id, action="approve", version=2)
    with pytest.raises(InvalidTransition):
        svc.submit(session, TEACHER, c.id, 2)
    assert counts(session, c) == before and (c.state, c.version) == ("awaiting_approval", 2)


def test_compare_and_swap_catches_a_concurrent_writer(session):
    c = draft(session)
    session.execute(text("UPDATE cases SET version = version + 1 WHERE id = :id"), {"id": c.id})
    with pytest.raises(VersionConflict):
        _cas_update(session, c, 1, state="awaiting_approval")


def test_two_concurrent_approvals_with_the_same_version_second_gets_409_and_writes_nothing(session, monkeypatch):
    """Hai người cùng duyệt với version 2: cả hai qua bước kiểm version, nhưng chỉ người ghi trước thắng.

    Dựng đúng thời điểm tranh chấp: ngay trước khi người thứ hai (BGH được ủy quyền) gọi engine, người thứ nhất
    (hiệu trưởng, phiên khác) đã duyệt xong và commit. Người thứ hai thua ở `_cas_update` (UPDATE ... WHERE version = 2
    không khớp dòng nào) nên ném VersionConflict TRƯỚC khi ghi ApprovalStep và audit; không có dòng nào của người thua.
    """
    grant(session)
    c = draft(session)
    svc.submit(session, TEACHER, c.id, 1)
    session.commit()
    engine = session.get_bind()
    real_apply, raced = svc.apply_action, []

    def apply_after_rival_commits(*args, **kwargs):
        if not raced:  # chỉ lần đầu: người thứ nhất duyệt và commit ở phiên riêng giữa lúc người thứ hai đang xử lý
            raced.append(True)
            with Session(engine) as rival:
                svc.decide(rival, PRINCIPAL, c.id, action="approve", version=2, note="người thắng")
                rival.commit()
        return real_apply(*args, **kwargs)

    monkeypatch.setattr(svc, "apply_action", apply_after_rival_commits)
    with pytest.raises(VersionConflict):
        svc.decide(session, BGH_A, c.id, action="approve", version=2, note="người thua")
    session.rollback()  # tầng gọi (route) không commit khi có lỗi
    assert raced  # đã thật sự dựng được tranh chấp

    session.refresh(c)
    assert (c.state, c.version) == ("awaiting_substitute", 3)  # chỉ một lần chuyển
    steps = svc.list_steps(session, c)
    assert [(s.approver_id, s.note) for s in steps] == [("u-principal", "người thắng")]
    approvals = [r for r in svc.audit_trail(session, PRINCIPAL, c.id) if r.action == "case.approve"]
    assert [(r.actor_id, r.tool_result["version"]) for r in approvals] == [
        ("u-principal", 3)
    ]  # không có audit của người thua
    with pytest.raises(VersionConflict):  # người thua thử lại với version cũ vẫn bị từ chối
        svc.decide(session, BGH_A, c.id, action="approve", version=2)


def test_audit_and_state_roll_back_together(session):
    c = draft(session)
    svc.submit(session, TEACHER, c.id, 1)  # đã flush, chưa commit
    assert counts(session, c)[0] == 2
    session.rollback()
    session.refresh(c)
    assert (c.state, c.version) == ("draft", 1) and counts(session, c)[0] == 1


def test_decide_input_validation(session):
    c = draft(session)
    svc.submit(session, TEACHER, c.id, 1)
    with pytest.raises(ValidationFailed) as e:
        svc.decide(session, PRINCIPAL, c.id, action="request_changes", version=2, note="  ")
    assert e.value.fields == ["note"]
    for bad in ("submit", "cancel", "assign", "nonsense"):
        with pytest.raises(ValidationFailed) as e:
            svc.decide(session, PRINCIPAL, c.id, action=bad, version=2)
        assert e.value.fields == ["action"]


# ---------- ủy quyền: hiệu lực và thông báo lỗi ----------


@pytest.mark.parametrize(
    "kwargs", [dict(start=-30, end=-1), dict(start=-5, end=30, revoked=True), dict(start=2, end=30)]
)
def test_expired_revoked_or_future_delegation_gets_forbidden_not_notfound(session, kwargs):
    grant(session, **kwargs)
    c = draft(session)
    svc.submit(session, TEACHER, c.id, 1)
    with pytest.raises(Forbidden, match="hết hạn hoặc bị thu hồi"):
        svc.decide(session, BGH_A, c.id, action="approve", version=2)
    assert c.state == "awaiting_approval"


def test_bgh_without_any_delegation_or_for_another_campus_gets_notfound(session):
    c = draft(session)
    svc.submit(session, TEACHER, c.id, 1)
    with pytest.raises(NotFound):
        svc.decide(session, BGH_A, c.id, action="approve", version=2)
    grant(session, "u-bgh-b", "campus-b")
    with pytest.raises(NotFound):
        svc.decide(session, BGH_B, c.id, action="approve", version=2)


def test_delegated_bgh_cannot_approve_a_bgh_request(session):
    grant(session, "u-bgh-b", "campus-b")
    own = user("u-bgh-b2", "bgh", department=None, campus="campus-b")
    session.add(
        User(
            id=own.id,
            tenant_id="t1",
            email=own.email,
            name=own.name,
            role="bgh",
            campus_id="campus-b",
            password_hash="x",
        )
    )
    session.commit()
    c = draft(session, owner=own)
    svc.submit(session, own, c.id, 1)
    with pytest.raises(Forbidden, match="chỉ do 'principal' duyệt"):
        svc.decide(session, BGH_B, c.id, action="approve", version=2)
    svc.decide(session, PRINCIPAL, c.id, action="approve", version=2)
    assert c.state == "awaiting_substitute"


# ---------- tenant và phạm vi xem ----------


def test_other_tenant_gets_not_found_everywhere(session):
    c = draft(session)
    with pytest.raises(NotFound):
        svc.get_case(session, PRINCIPAL_T2, c.id)
    with pytest.raises(NotFound):
        svc.submit(session, PRINCIPAL_T2, c.id, 1)
    with pytest.raises(NotFound):
        svc.audit_trail(session, PRINCIPAL_T2, c.id)
    assert svc.list_cases(session, PRINCIPAL_T2) == []


def test_visibility_by_role(session):
    toan, van = draft(session), draft(session, owner=TEACHER_VAN)
    assert {c.id for c in svc.list_cases(session, TEACHER)} == {toan.id}
    assert {c.id for c in svc.list_cases(session, HEAD)} == {toan.id}
    assert {c.id for c in svc.list_cases(session, HEAD_VAN)} == {van.id}
    assert {c.id for c in svc.list_cases(session, PRINCIPAL)} == {toan.id, van.id}
    assert svc.list_cases(session, BGH_A) == []
    grant(session)
    assert {c.id for c in svc.list_cases(session, BGH_A)} == {toan.id, van.id}  # cả hai đơn đều thuộc campus-a


def test_list_filters_by_state_and_dates(session):
    a, b = draft(session), draft(session)
    svc.submit(session, TEACHER, b.id, 1)
    assert [c.id for c in svc.list_cases(session, PRINCIPAL, state="awaiting_approval")] == [b.id]
    assert {c.id for c in svc.list_cases(session, PRINCIPAL, state="draft")} == {a.id}
    assert len(svc.list_cases(session, PRINCIPAL, date_from=TUE, date_to=WED)) == 2
    assert svc.list_cases(session, PRINCIPAL, date_from=date(2026, 12, 1)) == []
    assert svc.list_cases(session, PRINCIPAL, date_to=date(2026, 11, 1)) == []


# ---------- bố trí, xin miễn, dạy bù ở tầng service ----------


def test_assign_exemption_resolution_and_audit_details(session):
    c = awaiting_substitute(session)
    svc.assign_substitute(session, HEAD, c.id, teacher_id="u-teacher2", version=3)
    svc.request_exemption(session, TEACHER2, c.id, reason="Họp phụ huynh", version=4)
    svc.resolve_exemption(session, HEAD, c.id, option="replace", teacher_id="u-teacher-van", version=5, note="Đổi người")
    session.commit()
    assert (c.state, c.version) == ("substitute_assigned", 6)
    proposals = svc.list_substitutes(session, PRINCIPAL, c.id)
    assert [(p.teacher_id, p.status, p.exemption_reason) for p in proposals] == [
        ("u-teacher2", "released", "Họp phụ huynh"),
        ("u-teacher-van", "assigned", None),
    ]
    rows = svc.audit_trail(session, PRINCIPAL, c.id)
    assert [r.action for r in rows][-3:] == ["case.assign", "case.request_exemption", "case.resolve_exemption"]
    resolve = rows[-1].tool_result
    assert (resolve["option"], resolve["teacher_id"], resolve["note"]) == ("replace", "u-teacher-van", "Đổi người")
    assert rows[-2].tool_result["reason"] == "Họp phụ huynh"


def test_replace_must_pick_a_different_valid_teacher(session):
    c = awaiting_substitute(session)
    svc.assign_substitute(session, HEAD, c.id, teacher_id="u-teacher2", version=3)
    svc.request_exemption(session, TEACHER2, c.id, reason="x", version=4)
    before = counts(session, c)
    for bad in ("u-teacher2", "u-principal", "u-teacher", "u-nobody"):
        with pytest.raises(ValidationFailed) as e:
            svc.resolve_exemption(session, HEAD, c.id, option="replace", teacher_id=bad, version=5)
        assert e.value.fields == ["teacher_id"]
    with pytest.raises(ValidationFailed):
        svc.resolve_exemption(session, HEAD, c.id, option="replace", version=5)
    assert counts(session, c) == before and c.state == "exemption_requested"


def test_makeup_audit_has_the_makeup_date(session):
    c = awaiting_substitute(session)
    svc.schedule_makeup(session, HEAD, c.id, version=3, note="Dạy bù", makeup_date=date(2026, 12, 5))
    last = svc.audit_trail(session, HEAD, c.id)[-1]
    assert (c.state, last.action, last.tool_result["makeup_date"]) == (
        "makeup_pending",
        "case.schedule_makeup",
        "2026-12-05",
    )
    svc.report_done(session, HEAD, c.id, version=4)
    assert c.state == "completed"


# ---------- rank của bản ghi bố trí: ràng buộc duy nhất (case_period_id, rank) ----------


def _assigned(session):
    c = awaiting_substitute(session)
    svc.assign_substitute(session, HEAD, c.id, teacher_id="u-teacher2", version=3)
    session.commit()
    return c


def test_replace_releases_the_old_proposal_and_leaves_exactly_one_active(session):
    c = awaiting_substitute(session)
    svc.assign_substitute(session, HEAD, c.id, teacher_id="u-teacher2", version=3)
    svc.request_exemption(session, TEACHER2, c.id, reason="Họp phụ huynh", version=4)
    period = periods.list_periods(session, c)[0]
    old = substitutes.active_proposal(session, period)
    svc.resolve_exemption(session, HEAD, c.id, option="replace", teacher_id="u-teacher-van", version=5)
    session.commit()

    proposals = svc.list_substitutes(session, PRINCIPAL, c.id)
    assert [(p.rank, p.teacher_id, p.status) for p in proposals] == [
        (1, "u-teacher2", "released"),
        (2, "u-teacher-van", "assigned"),
    ]
    assert [p.id for p in proposals if p.status in substitutes.ACTIVE_STATUSES] == [
        proposals[1].id
    ]  # đúng một bản ghi hiệu lực
    assert substitutes.active_proposal(session, period).id == proposals[1].id
    resolve = svc.audit_trail(session, PRINCIPAL, c.id)[-1].tool_result
    assert (resolve["released"], resolve["proposal_id"], resolve["rank"]) == ([old.id], proposals[1].id, 2)


def test_database_rejects_two_proposals_with_the_same_rank_in_one_case(session):
    c = _assigned(session)  # rank 1
    session.add(
        substitutes.SubstituteProposal(
            id="dup",
            tenant_id="t1",
            case_id=c.id,
            case_period_id=periods.list_periods(session, c)[0].id,
            teacher_id="u-teacher-van",
            rank=1,
            status="assigned",
            violations=[],
        )
    )
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


def test_rank_race_retries_with_a_fresh_rank_and_keeps_the_rest_of_the_transaction(session, monkeypatch):
    """Hai người cùng tính ra rank 1: bản chèn thứ hai bị ràng buộc chặn, thử lại với rank mới và KHÔNG mất thay đổi khác."""
    c = _assigned(session)  # đã có rank 1 (đang hiệu lực)
    real, calls = substitutes._next_rank, []

    def stale_first(s, case):
        calls.append(1)
        return 1 if len(calls) == 1 else real(s, case)  # lần đầu: giá trị cũ do người kia vừa chiếm

    monkeypatch.setattr(substitutes, "_next_rank", stale_first)
    session.execute(text("UPDATE cases SET reason = 'thay đổi cùng giao dịch' WHERE id = :id"), {"id": c.id})
    proposal, released = substitutes.create_proposal(
        session, c, periods.list_periods(session, c)[0], teacher_id="u-teacher-van"
    )
    session.commit()

    assert (proposal.rank, len(calls)) == (2, 2)
    assert len(released) == 1  # bản ghi hiệu lực cũ vẫn được thả
    assert session.scalar(text("SELECT reason FROM cases WHERE id = :id"), {"id": c.id}) == "thay đổi cùng giao dịch"
    assert [p.rank for p in svc.list_substitutes(session, PRINCIPAL, c.id)] == [1, 2]


def test_rank_race_that_never_resolves_gives_409(session, monkeypatch):
    c = _assigned(session)
    monkeypatch.setattr(substitutes, "_next_rank", lambda s, case: 1)  # luôn tính ra rank đã bị chiếm
    with pytest.raises(VersionConflict):
        substitutes.create_proposal(session, c, periods.list_periods(session, c)[0], teacher_id="u-teacher-van")
    assert substitutes.MAX_RANK_ATTEMPTS == 3
    session.rollback()


def test_explicit_rank_already_used_is_a_validation_error(session):
    c = _assigned(session)
    with pytest.raises(ValidationFailed) as e:
        substitutes.create_proposal(session, c, periods.list_periods(session, c)[0], teacher_id="u-teacher-van", rank=1)
    assert e.value.fields == ["rank"]
    assert [p.rank for p in svc.list_substitutes(session, PRINCIPAL, c.id)] == [1]


def test_other_integrity_errors_are_not_mistaken_for_a_rank_clash(session):
    c = _assigned(session)
    with pytest.raises(IntegrityError):  # thiếu teacher_id (NOT NULL), không phải trùng rank
        substitutes.create_proposal(session, c, periods.list_periods(session, c)[0], teacher_id=None)
    session.rollback()


# ---------- bố trí theo tiết: tranh chấp, sinh tiết, trạng thái tiết ----------


def _slot(teacher, weekday, period, class_id="6A"):
    return TimetableSlot(
        id=f"s-{teacher}-{weekday}-{period}-{class_id}",
        tenant_id="t1",
        teacher_id=teacher,
        class_id=class_id,
        subject="Toán",
        weekday=weekday,
        period=period,
    )


def test_two_coordinators_assigning_the_same_period_at_the_same_time_only_one_wins(session, monkeypatch):
    """Hai người cùng bố trí một tiết với version 3: người thua nhận 409 và không để lại bản ghi, audit hay đổi tiết."""
    c = awaiting_substitute(session)
    [period] = periods.list_periods(session, c)
    engine = session.get_bind()
    real, raced = svc.pf.apply_period_action, []

    def rival_commits_first(*args, **kwargs):
        if not raced:
            raced.append(True)
            with Session(engine) as rival:
                svc.assign_substitute(rival, HEAD, c.id, teacher_id="u-teacher-van", version=3)  # hai tab của tổ trưởng
                rival.commit()
        return real(*args, **kwargs)

    monkeypatch.setattr(svc.pf, "apply_period_action", rival_commits_first)
    with pytest.raises(VersionConflict):
        svc.assign_substitute(session, HEAD, c.id, teacher_id="u-teacher2", version=3)
    session.rollback()
    assert raced
    session.refresh(c)
    session.refresh(period)
    assert (c.state, c.version, period.status) == ("substitute_assigned", 4, "assigned")
    assert [(p.teacher_id, p.rank) for p in svc.list_substitutes(session, PRINCIPAL, c.id)] == [("u-teacher-van", 1)]
    assert [r.action for r in svc.audit_trail(session, PRINCIPAL, c.id)][-1] == "case.assign"
    assert counts(session, c)[0] == 4  # create, submit, approve, assign: không có dòng audit của người thua


def test_two_writers_flipping_the_same_period_status_only_one_succeeds(session):
    c = awaiting_substitute(session)
    [period] = periods.list_periods(session, c)
    periods.set_status(session, period, "open", "assigned")
    with pytest.raises(VersionConflict):  # người thứ hai vẫn tin tiết đang open
        periods.set_status(session, period, "open", "makeup")
    session.refresh(period)
    assert period.status == "assigned"


def test_approving_generates_periods_from_the_timetable_in_the_same_transaction(session):
    session.add_all(
        [_slot("u-teacher", 1, 1), _slot("u-teacher", 1, 3, "7A"), _slot("u-teacher", 3, 2), _slot("u-teacher2", 2, 1)]
    )
    session.commit()
    c = draft(session, date_to=FRI)
    svc.submit(session, TEACHER, c.id, 1)
    session.commit()
    assert periods.list_periods(session, c) == []  # chưa duyệt: chưa có tiết
    svc.decide(session, PRINCIPAL, c.id, action="approve", version=2)
    ps = periods.list_periods(session, c)
    assert [(p.date, p.period, p.class_id, p.status) for p in ps] == [
        (MON, 1, "6A", "open"),
        (MON, 3, "7A", "open"),
        (WED, 2, "6A", "open"),
    ]  # tiết của giáo viên khác không vào ca này
    approve = svc.audit_trail(session, PRINCIPAL, c.id)[-1].tool_result
    assert approve["to"] == "awaiting_substitute" and [e["period_id"] for e in approve["periods"]] == [p.id for p in ps]
    session.rollback()  # chưa commit: sinh tiết và chuyển trạng thái cùng một giao dịch nên rollback mất cả hai
    session.refresh(c)
    assert (c.state, periods.list_periods(session, c)) == ("awaiting_approval", [])


def test_generating_twice_does_not_duplicate_periods(session):
    session.add(_slot("u-teacher", 1, 1))
    session.commit()
    c = awaiting_substitute(session)
    first = periods.list_periods(session, c)
    assert periods.generate_for_case(session, c) == first
    assert len(periods.list_periods(session, c)) == 1


def test_period_actions_need_an_approved_case(session):
    c = draft(session)
    with pytest.raises(InvalidTransition):
        svc.assign_substitute(session, PRINCIPAL, c.id, teacher_id="u-teacher2", version=1)
    svc.submit(session, TEACHER, c.id, 1)
    with pytest.raises(InvalidTransition):
        svc.schedule_makeup(session, PRINCIPAL, c.id, version=2)
    assert periods.list_periods(session, c) == []


def test_case_state_follows_the_periods_through_a_full_cycle(session):
    session.add_all([_slot("u-teacher", 1, 1), _slot("u-teacher", 1, 3, "7A")])
    session.commit()
    c = draft(session, date_to=MON)
    svc.submit(session, TEACHER, c.id, 1)
    svc.decide(session, PRINCIPAL, c.id, action="approve", version=2)
    p1, p2 = periods.list_periods(session, c)
    svc.assign_substitute(session, HEAD, c.id, version=3, assignments=[svc.Assignment(p1.id, "u-teacher-van", note="Phù hợp theo thực tế")])
    assert c.state == "awaiting_substitute"
    svc.assign_substitute(session, HEAD, c.id, version=4, assignments=[svc.Assignment(p2.id, "u-teacher2", note="Phù hợp theo thực tế")])
    assert c.state == "substitute_assigned"
    svc.request_exemption(session, TEACHER2, c.id, reason="Họp", version=5)
    assert c.state == "exemption_requested"
    svc.resolve_exemption(session, HEAD, c.id, option="makeup", version=6, makeup_date=date(2026, 12, 1))
    assert c.state == "substitute_assigned"  # còn tiết của teacher-van đang assigned
    svc.report_done(session, TEACHER_VAN, c.id, version=7)
    assert c.state == "makeup_pending"
    svc.report_done(session, HEAD, c.id, version=8)  # người điều phối xác nhận đã dạy bù
    session.commit()
    assert (c.state, c.version) == ("completed", 9)
    assert [p.status for p in periods.list_periods(session, c)] == ["done", "done"]
    assert [r.tool_result["version"] for r in svc.audit_trail(session, PRINCIPAL, c.id)] == list(range(1, 10))


# ---------- mỗi tiết tối đa một bản ghi đang hiệu lực (chỉ mục duy nhất một phần, migration 0007) ----------


def _proposal(period, status, rank, teacher="u-teacher-van"):
    return substitutes.SubstituteProposal(
        id=f"x-{period.id}-{status}-{rank}-{teacher}",
        tenant_id="t1",
        case_id=period.case_id,
        case_period_id=period.id,
        teacher_id=teacher,
        rank=rank,
        status=status,
        violations=[],
    )


@pytest.mark.parametrize("first", ["assigned", "exemption_requested"])
@pytest.mark.parametrize("second", ["assigned", "exemption_requested"])
def test_database_rejects_two_active_proposals_for_one_period(session, first, second):
    c = awaiting_substitute(session)
    [period] = periods.list_periods(session, c)
    session.add(_proposal(period, first, 1))
    session.flush()
    session.add(_proposal(period, second, 2, "u-teacher2"))
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


def test_released_and_done_proposals_do_not_count_as_active(session):
    c = awaiting_substitute(session)
    [period] = periods.list_periods(session, c)
    for rank, status in enumerate(("released", "done", "released", "assigned"), start=1):
        session.add(_proposal(period, status, rank, f"u-t{rank}"))
    session.commit()  # nhiều bản ghi không hiệu lực + đúng một bản ghi hiệu lực cho cùng tiết: được


def test_active_proposals_of_different_periods_do_not_clash(session):
    session.add_all([_slot("u-teacher", 1, 1), _slot("u-teacher", 1, 3, "7A")])
    session.commit()
    c = draft(session, date_to=MON)
    svc.submit(session, TEACHER, c.id, 1)
    svc.decide(session, PRINCIPAL, c.id, action="approve", version=2)
    p1, p2 = periods.list_periods(session, c)
    session.add_all([_proposal(p1, "assigned", 1), _proposal(p2, "assigned", 1)])
    session.commit()


def test_inserting_a_second_active_proposal_through_the_service_layer_is_409(session):
    """Hai người cùng bố trí một tiết: bản chèn thứ hai bị chỉ mục chặn và báo 409, không phải lỗi 500."""
    c = awaiting_substitute(session)
    [period] = periods.list_periods(session, c)
    session.add(_proposal(period, "assigned", 1))
    session.flush()
    with pytest.raises(VersionConflict):
        substitutes._insert(session, _proposal(period, "assigned", 2, "u-teacher2"))
    session.rollback()


def test_replacing_the_active_proposal_does_not_trip_the_index(session):
    c = awaiting_substitute(session)
    svc.assign_substitute(session, HEAD, c.id, teacher_id="u-teacher2", version=3)
    svc.request_exemption(session, TEACHER2, c.id, reason="Họp", version=4)
    svc.resolve_exemption(session, HEAD, c.id, option="replace", teacher_id="u-teacher-van", version=5)
    session.commit()
    [period] = periods.list_periods(session, c)
    active = [p for p in svc.list_substitutes(session, PRINCIPAL, c.id) if p.status in substitutes.ACTIVE_STATUSES]
    assert [p.teacher_id for p in active] == ["u-teacher-van"] and active[0].case_period_id == period.id


def test_create_proposal_docstring_forbids_direct_calls():
    doc = (substitutes.create_proposal.__doc__ or "") + (substitutes.__doc__ or "")
    assert "CHỈ" in doc and "_period_action" in doc
    assert "module xếp hạng gọi" not in doc  # không còn mời module xếp hạng gọi thẳng
