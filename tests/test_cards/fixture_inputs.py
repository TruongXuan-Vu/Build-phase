"""Đầu vào CỐ ĐỊNH (không DB, không đồng hồ thật) để dựng fixture thẻ ở tests/fixtures/cards/*.json.

Dùng chung cho: test khớp fixture (tests/test_cards/test_card_fixtures.py) và frontend (mock dựng thẻ từ fixture, không tự
suy quyền). Tên người là tên giả. Muốn cập nhật fixture sau khi đổi builder: `UPDATE_CARD_FIXTURES=1 pytest tests/test_cards/test_card_fixtures.py`.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from src.core.approval_config import get_approval_config
from src.core.auth import CurrentUser
from src.db.models import ApprovalStep, AuditLog, Case, CasePeriod, Delegation, LessonHandover, SubstituteProposal
from src.models.cards import (
    Alternative,
    CheckItem,
    CitationBlock,
    ImpactNote,
    PersonRef,
    Proposal,
    ThreadDetail,
    ThreadSummary,
)
from src.services import cards as svc
from src.services import handover as hv

T0 = datetime(2026, 11, 18, 1, 5, tzinfo=UTC)  # 08:05 giờ Việt Nam
CASE_ID = "case-1"

PEOPLE = {
    "u-teacher": svc.Person("u-teacher", "Nguyễn Văn An", "teacher", "Toán"),
    "u-principal": svc.Person("u-principal", "Trần Thị Bình", "principal"),
    "u-bgh": svc.Person("u-bgh", "Lê Minh Cường", "bgh"),
    "u-head": svc.Person("u-head", "Phạm Quốc Dũng", "dept_head", "Toán"),
    "u-sub1": svc.Person("u-sub1", "Hoàng Thu Hà", "teacher", "Toán"),
    "u-sub2": svc.Person("u-sub2", "Đỗ Văn Em", "teacher", "Toán"),
    "u-admin": svc.Person("u-admin", "Quản trị viên", "admin"),
}
CAMPUSES = {"campus-a": "Cơ sở A"}
LEAVE_TYPES = {"annual": "Nghỉ phép năm"}


def user(user_id: str) -> CurrentUser:
    p = PEOPLE[user_id]
    campus = None if p.role in ("principal", "admin") else "campus-a"
    return CurrentUser(
        id=p.id, tenant_id="t1", email=f"{p.id}@example.vn", name=p.name, role=p.role, teacher_id=None, department=p.department, campus_id=campus
    )


def case(state: str, version: int = 3) -> Case:
    return Case(
        id=CASE_ID,
        tenant_id="t1",
        requester_id="u-teacher",
        campus_id="campus-a",
        leave_type="annual",
        date_from=date(2026, 11, 23),
        date_to=date(2026, 11, 24),
        reason="Việc gia đình",
        urgent=False,
        state=state,
        version=version,
        created_at=T0,
    )


def period(n: int, status: str, day: date = date(2026, 11, 23), slot: int | None = None, makeup: date | None = None) -> CasePeriod:
    return CasePeriod(
        id=f"p{n}",
        tenant_id="t1",
        case_id=CASE_ID,
        date=day,
        slot_id=f"s{n}",
        class_id="7A" if n < 3 else "7B",
        subject="Toán",
        period=slot or n,
        status=status,
        makeup_date=makeup,
        created_at=T0,
    )


def proposal(n: int, teacher: str, status: str = "assigned", reason: str | None = None) -> SubstituteProposal:
    return SubstituteProposal(
        id=f"sp{n}",
        tenant_id="t1",
        case_id=CASE_ID,
        case_period_id=f"p{n}",
        teacher_id=teacher,
        rank=1,
        reason=None,
        violations=[],
        status=status,
        exemption_reason=reason,
        created_at=T0,
    )


def audit(i: int, action: str, actor: str, detail: dict | None = None, minutes: int = 0) -> AuditLog:
    return AuditLog(
        id=i,
        tenant_id="t1",
        case_id=CASE_ID,
        actor_id=actor,
        action=action,
        tool_result=detail or {},
        pack_version=1,
        at=T0 + timedelta(minutes=minutes),
    )


def make(
    state: str,
    viewer: str,
    periods: list[tuple[CasePeriod, SubstituteProposal | None]] | None = None,
    audit_log: list[AuditLog] | None = None,
    steps: list[ApprovalStep] | None = None,
    *,
    delegated: dict[str, str] | None = None,
    today: date = date(2026, 11, 23),
    exemptions_left: int | None = 1,
    extras: svc.Extras | None = None,
) -> svc.CaseCardInput:
    return svc.CaseCardInput(
        case=case(state),
        periods=periods or [],
        steps=steps or [],
        audit=audit_log or [audit(1, "case.create", "u-teacher"), audit(2, "case.submit", "u-teacher", minutes=1)],
        people=PEOPLE,
        viewer=user(viewer),
        delegated=delegated or ({"campus-a": "u-principal"} if viewer == "u-bgh" else {}),
        cfg=get_approval_config(),
        today=today,
        exemptions_left=exemptions_left,
        campus_names=CAMPUSES,
        leave_type_names=LEAVE_TYPES,
        extras=extras or svc.Extras(),
    )


def _approved_log() -> list[AuditLog]:
    return [
        audit(1, "case.create", "u-teacher"),
        audit(2, "case.submit", "u-teacher", minutes=1),
        audit(3, "case.approve", "u-principal", {"from": "awaiting_approval", "to": "awaiting_substitute"}, minutes=30),
    ]


def _open_periods() -> list[tuple[CasePeriod, SubstituteProposal | None]]:
    return [(period(1, "open", slot=1), None), (period(2, "open", slot=2), None), (period(3, "open", date(2026, 11, 24), slot=3), None)]


def _exemption_periods() -> list[tuple[CasePeriod, SubstituteProposal | None]]:
    return [
        (period(1, "exemption_requested", slot=1), proposal(1, "u-sub1", "exemption_requested", "Con ốm, cần đưa đi khám")),
        (period(2, "assigned", slot=2), proposal(2, "u-sub1")),
        (period(3, "open", date(2026, 11, 24), slot=3), None),
    ]


def _assigned_log() -> list[AuditLog]:
    return [
        *_approved_log(),
        audit(
            4,
            "case.assign",
            "u-head",
            {"periods": [{"period_id": "p1", "from": "open", "to": "assigned", "teacher_id": "u-sub1"}, {"period_id": "p2", "from": "open", "to": "assigned", "teacher_id": "u-sub1"}]},
            minutes=60,
        ),
    ]


NOTE = "Thứ tự gợi ý theo tiêu chí tạm của pack (chờ trường xác nhận), không phải điểm số"
SUGGESTIONS = {
    "p1": Proposal(
        teacher=PersonRef(id="u-sub1", name="Hoàng Thu Hà"),
        reason="Tiết này đang trống; Cùng môn Toán; Tháng này chưa dạy thay tiết nào; Cùng tổ Toán",
        fallbacks=[Alternative(teacher=PersonRef(id="u-sub2", name="Đỗ Văn Em"), reason="Tiết này đang trống; Cùng môn Toán; Tháng này đã dạy thay 2 tiết")],
        ranking_note=NOTE,
    ),
    "p2": Proposal(
        teacher=PersonRef(id="u-sub1", name="Hoàng Thu Hà"),
        reason="Tiết này đang trống; Cùng môn Toán; Tháng này chưa dạy thay tiết nào; Liền tiết trước hoặc sau, lớp 7A không phải đổi giáo viên",
        fallbacks=[],
        ranking_note=NOTE,
    ),
    "p3": Proposal(
        teacher=None,
        makeup_date=date(2026, 12, 1),
        reason="Không giáo viên nào đủ điều kiện tiết 3 ngày 24/11; đề xuất dạy bù vào 01/12 (cùng thứ, tuần sau), chưa kiểm tra lớp có trống tiết đó (3 người đang nghỉ vào ngày này)",
    ),
}
EXTRAS_PLAN = svc.Extras(
    suggestions=SUGGESTIONS,
    impact=(
        ImpactNote(text="Hoàng Thu Hà dạy thay 2 tiết, nhiều nhất trong phương án", tone="neutral"),
        ImpactNote(text="Lớp 7A đổi giáo viên 1 lần, lớp 7B dạy bù nên không đổi", tone="info"),
    ),
)
EXTRAS_APPROVAL = svc.Extras(
    checks=(
        CheckItem(title="Đúng quy chế", result="Nghỉ phép năm còn đủ số ngày", level="ok"),
        CheckItem(title="Người thay khả thi", result="Cả 3 tiết có thể bố trí hoặc dạy bù", level="ok"),
        CheckItem(title="Kiểm tra sắp tới", result="Tuần này có kiểm tra giữa kỳ môn Toán lớp 7A", level="warn"),
    ),
    citations=(
        CitationBlock(
            source="Điều 113, Bộ luật Lao động 2019",
            quote="Người lao động có 12 ngày nghỉ hằng năm hưởng nguyên lương",
            verified=True,
        ),
    ),
)


def _delegation(valid_from: date, valid_to: date, revoked: bool = False) -> Delegation:
    return Delegation(
        id="del-1",
        tenant_id="t1",
        principal_id="u-principal",
        delegate_id="u-bgh",
        campus_id="campus-a",
        valid_from=valid_from,
        valid_to=valid_to,
        revoked_at=T0 + timedelta(days=1) if revoked else None,
    )


def _del_input(viewer: str, d: Delegation, today: date) -> svc.DelegationCardInput:
    return svc.DelegationCardInput(
        delegation=d, people=PEOPLE, viewer=user(viewer), cfg=get_approval_config(), today=today, campus_names=CAMPUSES
    )


def _case_thread(inp: svc.CaseCardInput) -> ThreadDetail:
    cards = svc.build_case_cards(inp)
    return ThreadDetail(thread=svc.summarize_case_thread(inp, cards), cards=cards)


def _delegation_thread(inp: svc.DelegationCardInput) -> ThreadDetail:
    cards = svc.build_delegation_cards(inp)
    return ThreadDetail(thread=svc.summarize_delegation(inp, cards), cards=cards)


def _draft_thread(viewer: str, draft: dict) -> ThreadDetail:
    """Thẻ nháp đơn chỉ phát trên /chat/stream (không có trong DB); bọc vào ThreadDetail của luồng chat để dùng chung fixture."""
    card = svc.leave_draft_card(user(viewer), get_approval_config(), draft, "demo")
    summary = ThreadSummary(
        id=card.thread_id, title="Trợ lý", subtitle=card.title, group="need_action", unread=False, updated_at=T0
    )
    return ThreadDetail(thread=summary, cards=[card])


DRAFT_READY = {"leave_type": "annual", "date_from": "2026-11-23", "date_to": "2026-11-24", "reason": "Việc gia đình",
               "urgent": False, "working_days": 2, "missing_fields": [], "problems": [], "warnings": []}  # fmt: skip
DRAFT_MISSING = {"leave_type": "annual", "date_from": None, "date_to": None, "reason": None, "urgent": False,
                 "missing_fields": ["date_from", "date_to", "reason"], "problems": [], "warnings": []}  # fmt: skip


def _note(n: int, title: str, content: str, homework: str = "", remarks: str = "", version: int = 1) -> LessonHandover:
    return LessonHandover(
        id=f"h{n}",
        tenant_id="t1",
        case_id=CASE_ID,
        case_period_id=f"p{n}",
        lesson_title=title,
        content=content or None,
        homework=homework or None,
        remarks=remarks or None,
        source="llm",
        version=version,
        created_by="u-teacher",
        updated_by="u-teacher",
        created_at=T0,
        updated_at=T0,
    )


NOTES = {
    "p1": _note(1, "Bài 5: Phương trình bậc nhất một ẩn", "Ôn cách giải, làm ví dụ 1 đến 3 ở bảng", "Bài 1, 2 trang 12", "Tiết sau kiểm tra 15 phút"),
    "p2": _note(2, "Bài 5 (tiếp): Luyện tập", "Cho học sinh làm bài tập nhóm", version=2),
}
EXTRAS_HANDOVER = svc.Extras(handovers=NOTES)


def _handover_draft_thread(viewer: str) -> ThreadDetail:
    """Thẻ nháp bàn giao (kết quả của POST .../handover/draft, không có trong DB); bọc vào ThreadDetail để dùng chung fixture."""
    c = case("awaiting_substitute")
    draft = hv.Draft(
        c,
        [
            hv.DraftNote(period(1, "open", slot=1), "Bài 5: Phương trình bậc nhất một ẩn", "Ôn cách giải, làm ví dụ 1 đến 3", "Bài 1, 2 trang 12", "Tiết sau kiểm tra 15 phút", version=0),
            hv.DraftNote(period(2, "open", slot=2), "Bài 5 (tiếp): Luyện tập", "Cho học sinh làm bài tập nhóm", version=2),
        ],
        ["Nhờ thầy cô nhắc lớp mang máy tính cầm tay"],
        source="llm",
    )
    card = svc.handover_draft_card(draft, user(viewer), get_approval_config())
    summary = ThreadSummary(
        id=card.thread_id, title="Trợ lý", subtitle=card.title, group="need_action", unread=False, updated_at=T0
    )
    return ThreadDetail(thread=summary, cards=[card])


# tên fixture -> hàm dựng ThreadDetail
SCENARIOS: dict[str, Callable[[], ThreadDetail]] = {
    "own_request_with_handover": lambda: _case_thread(
        make("awaiting_substitute", "u-teacher", _open_periods(), _approved_log(), extras=EXTRAS_HANDOVER)
    ),
    "own_request_handover_too_late": lambda: _case_thread(
        make("awaiting_substitute", "u-teacher", _open_periods(), _approved_log(), today=date(2026, 11, 30), extras=EXTRAS_HANDOVER)
    ),
    "handover_notes_coordinator": lambda: _case_thread(
        make("awaiting_substitute", "u-head", _open_periods(), _approved_log(), extras=EXTRAS_HANDOVER)
    ),
    "assigned_to_me_with_handover": lambda: _case_thread(
        make(
            "substitute_assigned",
            "u-sub1",
            [(period(1, "assigned", slot=1), proposal(1, "u-sub1")), (period(2, "assigned", slot=2), proposal(2, "u-sub1"))],
            _assigned_log(),
            exemptions_left=1,
            extras=EXTRAS_HANDOVER,
        )
    ),
    "handover_draft_ready": lambda: _handover_draft_thread("u-teacher"),
    "handover_draft_locked": lambda: _handover_draft_thread("u-principal"),
    "own_request_draft": lambda: _case_thread(make("draft", "u-teacher", audit_log=[audit(1, "case.create", "u-teacher")])),
    "own_request_awaiting_approval": lambda: _case_thread(make("awaiting_approval", "u-teacher")),
    "own_request_approved": lambda: _case_thread(make("awaiting_substitute", "u-teacher", _open_periods(), _approved_log())),
    "pending_approval_principal": lambda: _case_thread(make("awaiting_approval", "u-principal", extras=EXTRAS_APPROVAL)),
    "pending_approval_dept_head_locked": lambda: _case_thread(make("awaiting_approval", "u-head")),
    "pending_approval_decided_by_other": lambda: _case_thread(make("awaiting_substitute", "u-bgh", _open_periods(), _approved_log())),
    "period_plan_with_suggestions": lambda: _case_thread(
        make("awaiting_substitute", "u-principal", _open_periods(), _approved_log(), extras=EXTRAS_PLAN)
    ),
    "period_plan_no_suggestions": lambda: _case_thread(make("awaiting_substitute", "u-head", _open_periods(), _approved_log())),
    "period_plan_admin_locked": lambda: _case_thread(make("awaiting_substitute", "u-admin", _open_periods(), _approved_log())),
    "replan_principal": lambda: _case_thread(
        make(
            "awaiting_substitute",
            "u-principal",
            _exemption_periods(),
            [*_assigned_log(), audit(5, "case.request_exemption", "u-sub1", {"periods": [{"period_id": "p1", "from": "assigned", "to": "exemption_requested"}]}, minutes=90)],
            extras=svc.Extras(
                suggestions={
                    "p1": Proposal(
                        teacher=PersonRef(id="u-sub2", name="Đỗ Văn Em"),
                        reason="Tiết này đang trống; Cùng môn Toán; Tháng này chưa dạy thay tiết nào",
                        ranking_note=NOTE,
                    )
                }
            ),
        )
    ),
    "replan_admin_locked": lambda: _case_thread(make("awaiting_substitute", "u-admin", _exemption_periods(), _assigned_log())),
    "assigned_to_me_ready": lambda: _case_thread(
        make(
            "substitute_assigned",
            "u-sub1",
            [(period(1, "assigned", slot=1), proposal(1, "u-sub1")), (period(2, "assigned", slot=2), proposal(2, "u-sub1"))],
            _assigned_log(),
            exemptions_left=1,
        )
    ),
    "assigned_to_me_too_early": lambda: _case_thread(
        make(
            "substitute_assigned",
            "u-sub1",
            [(period(1, "assigned", slot=1), proposal(1, "u-sub1")), (period(2, "assigned", slot=2), proposal(2, "u-sub1"))],
            _assigned_log(),
            today=date(2026, 11, 20),
            exemptions_left=1,
        )
    ),
    "assigned_to_me_no_exemptions_left": lambda: _case_thread(
        make(
            "substitute_assigned",
            "u-sub1",
            [(period(1, "assigned", slot=1), proposal(1, "u-sub1")), (period(2, "assigned", slot=2), proposal(2, "u-sub1"))],
            _assigned_log(),
            exemptions_left=0,
        )
    ),
    "makeup_pending_coordinator": lambda: _case_thread(
        make(
            "makeup_pending",
            "u-head",
            [(period(1, "makeup", slot=1, makeup=date(2026, 11, 30)), None), (period(2, "makeup", slot=2), None)],
            [*_approved_log(), audit(4, "case.schedule_makeup", "u-head", {"periods": [{"period_id": "p1", "from": "open", "to": "makeup"}, {"period_id": "p2", "from": "open", "to": "makeup"}]}, minutes=60)],
        )
    ),
    "makeup_pending_admin_locked": lambda: _case_thread(
        make("makeup_pending", "u-admin", [(period(1, "makeup", slot=1, makeup=date(2026, 11, 30)), None)], _approved_log())
    ),
    "delegation_draft_principal_expiring": lambda: _delegation_thread(
        _del_input("u-principal", _delegation(date(2026, 11, 1), date(2026, 11, 20)), date(2026, 11, 18))
    ),
    "delegation_draft_principal_revoked": lambda: _delegation_thread(
        _del_input("u-principal", _delegation(date(2026, 11, 1), date(2026, 11, 30), revoked=True), date(2026, 11, 19))
    ),
    "delegation_draft_delegate_readonly": lambda: _delegation_thread(
        _del_input("u-bgh", _delegation(date(2026, 11, 1), date(2026, 11, 30)), date(2026, 11, 18))
    ),
    "leave_draft_ready": lambda: _draft_thread("u-teacher", DRAFT_READY),
    "leave_draft_missing_fields": lambda: _draft_thread("u-teacher", DRAFT_MISSING),
}
