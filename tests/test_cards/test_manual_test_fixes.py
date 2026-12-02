"""Sửa ba ca trượt khi test tay trên API thật (eval/results/manual-tests.md, 22/11/2026).

- MT-05: giáo viên hỏi số tiết dạy thay của đồng nghiệp: chế độ LLM đi thẳng tới tool bằng code và trả nguyên câu từ chối.
- MT-02: giải trình phân công tách "người dạy thay" và "người bố trí" thành hai dòng có nhãn.
- MT-08: "ai nghỉ tuần này" là một tool đọc khoảng ngày; tuần do code tính (thứ 2 đến chủ nhật), đơn giống nhau gộp dòng.
"""

from datetime import date

import pytest

from src.agents.guards import colleague_stats_route
from src.agents.nodes import finalize_node, reason_node
from src.agents.offline import absence_args, decide
from src.agents.tools.fairness import OTHERS_REFUSAL
from src.agents.tools.overview import week_range
from tests.test_cards import scenarios as sc
from tests.test_cards.test_fairness import assigned_off_top, run, world  # noqa: F401  (fixture dùng lại)
from tests.test_cases.conftest import MON, TUE


@pytest.fixture
def no_llm(monkeypatch):
    def boom(*_a, **_k):
        raise AssertionError("không được gọi LLM")

    monkeypatch.setattr(reason_node, "get_structured_llm", boom)
    monkeypatch.setattr(finalize_node, "get_structured_llm", boom)
    monkeypatch.setattr(finalize_node, "get_llm", boom)


# ---------- MT-05 ----------


@pytest.mark.parametrize(
    ("query", "name"),
    [
        ("Cô Lan dạy thay bao nhiêu tiết?", "lan"),
        ("Thầy Hùng đã dạy thay mấy tiết rồi?", "hung"),
        ("Đồng nghiệp trong tổ dạy thay bao nhiêu tiết?", "đồng nghiệp"),
    ],
)
def test_colleague_counts_are_routed_by_code(query, name):
    d = colleague_stats_route(query)
    assert d is not None and d.action == "tool" and d.enough_data
    assert (d.tool_name, d.tool_args) == ("my_substitute_summary", {"teacher_name": name})


@pytest.mark.parametrize(
    "query",
    [
        "Từ đầu năm tôi đã dạy thay bao nhiêu tiết?",  # của chính mình: để LLM/luật thường xử lý
        "Vì sao cô Lan được bố trí dạy thay nhiều hơn?",  # câu giải trình, không phải hỏi số
        "Cô Lan dạy lớp nào?",
    ],
)
def test_other_questions_are_not_routed_as_colleague_counts(query):
    assert colleague_stats_route(query) is None


async def test_llm_mode_refuses_colleague_counts_without_calling_the_llm(no_llm):
    query = "Cô Lan dạy thay bao nhiêu tiết?"
    decision = await reason_node.llm_reason({"query": query, "tool_trace": []})
    assert decision.tool_name == "my_substitute_summary" and decision.tool_args == {"teacher_name": "lan"}
    trace = [{"tool": "my_substitute_summary", "args": {"teacher_name": "lan"}, "output": OTHERS_REFUSAL, "ok": False}]
    final = await finalize_node.llm_generate(
        {"query": query, "tool_trace": trace, "last_decision": decision.model_dump()}
    )
    assert final.answer == OTHERS_REFUSAL
    assert "Không có dữ liệu" not in final.answer


# ---------- MT-02 ----------


async def test_explanation_names_the_assigner_on_its_own_labelled_line(world, client, auth, engine):  # noqa: F811
    _, _, _, other, _ = await assigned_off_top(world, client, auth)
    out = run(engine, other, "explain_assignment")
    assert out.ok, out.text
    lines = out.text.splitlines()
    assert "Người dạy thay: bạn." in lines
    assigner = next(line for line in lines if line.startswith("Người bố trí"))
    assert assigner.startswith("Người bố trí (người điều phối): u-head, lúc ")  # flow.assign_periods bố trí bằng u-head
    assert other not in assigner
    assert "Người được bố trí" not in out.text and ", do " not in out.text


async def test_coordinator_sees_the_substitute_name_and_itself_as_assigner(world, client, auth, engine):  # noqa: F811
    _, _, _, other, _ = await assigned_off_top(world, client, auth)
    out = run(engine, "u-head", "explain_assignment", teacher_name=other)
    assert out.ok, out.text
    assert f"Người dạy thay: {other}." in out.text.splitlines()
    assert "Người bố trí (người điều phối): bạn, lúc " in out.text


# ---------- MT-08 ----------


def test_week_is_monday_to_sunday_and_sunday_belongs_to_the_week_it_ends():
    sunday = date(2026, 11, 22)
    assert week_range("this", sunday) == (date(2026, 11, 16), date(2026, 11, 22))
    assert week_range("next", sunday) == (date(2026, 11, 23), date(2026, 11, 29))
    assert week_range("previous", date(2026, 11, 23)) == (date(2026, 11, 16), date(2026, 11, 22))


@pytest.mark.parametrize(
    ("query", "args"),
    [
        ("Ai nghỉ trong tuần này?", {"week": "this"}),
        ("Tuần sau những ai nghỉ?", {"week": "next"}),
        ("Có ai xin nghỉ tuần trước không?", {"week": "previous"}),
        ("Ai nghỉ từ 23/11 đến 27/11?", {"date_from": "2026-11-23", "date_to": "2026-11-27"}),
    ],
)
def test_offline_rules_route_who_is_absent(query, args, set_today):
    set_today("2026-11-22")
    d = decide(query)
    assert (d.tool_name, d.tool_args) == ("absences_in_range", args)


@pytest.mark.parametrize(
    ("query", "tool"),
    [
        ("Ngày mai nghỉ được không?", None),  # "mai nghỉ" không phải "ai nghỉ"
        ("Có ai xin nghỉ cần tôi phê duyệt không?", "cases_to_approve"),
        ("Tôi xin nghỉ ốm thứ 2 tuần sau vì sốt", "draft_leave_request"),
    ],
)
def test_who_is_absent_does_not_swallow_other_intents(query, tool):
    if tool is None:
        assert absence_args(query) is None
    else:
        assert decide(query).tool_name == tool


async def test_absences_cover_the_whole_range_and_group_identical_cases(world, engine, set_today):  # noqa: F811
    await sc.awaiting_substitute(world)  # u-teacher nghỉ MON–TUE, đã duyệt
    for _ in range(2):  # hai đơn giống hệt nhau đang chờ duyệt: một dòng "(2 đơn)", không lẫn với đơn đã duyệt
        await world.submit(await world._create("u-teacher2", date_from=MON, date_to=TUE), who="u-teacher2")
    set_today("2026-11-22")  # chủ nhật

    out = run(engine, "u-principal", "absences_in_range", week="next")
    assert out.ok, out.text
    lines = out.text.splitlines()
    assert lines[0] == "Ca nghỉ từ thứ hai 23/11/2026 đến chủ nhật 29/11/2026 trong phạm vi bạn xem: 3 đơn của 2 người."
    assert sum("u-teacher2" in line and "(2 đơn)" in line for line in lines) == 1
    assert sum(line.startswith("- u-teacher,") for line in lines) == 1

    out = run(engine, "u-principal", "absences_in_range", week="this")
    assert out.text.startswith("Không có ca nghỉ nào từ thứ hai 16/11/2026 đến chủ nhật 22/11/2026")

    out = run(engine, "u-principal", "absences_in_range", date_from=MON)
    assert "3 đơn của 2 người" in out.text


async def test_teachers_only_see_their_own_absences_and_long_ranges_are_refused(world, engine, set_today):  # noqa: F811
    await sc.awaiting_substitute(world)
    set_today("2026-11-22")
    out = run(engine, "u-teacher3", "absences_in_range", week="next")
    assert out.ok and "Không có ca nghỉ nào" in out.text and "u-teacher" not in out.text.replace("u-teacher3", "")
    out = run(engine, "u-teacher", "absences_in_range", week="next")
    assert "1 đơn của 1 người" in out.text and "chỉ xem được đơn của chính mình" in out.text
    out = run(engine, "u-principal", "absences_in_range", date_from="2026-11-01", date_to="2026-12-31")
    assert not out.ok and "tối đa 31 ngày" in out.text
