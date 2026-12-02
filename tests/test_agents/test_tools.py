"""Registry tool của Trợ lý, verifier C-11 và cách đọc ngày (không cần DB, không cần API key).

Test tool chạy trên DB nằm ở tests/test_cases/test_agent_tools.py.
"""

from datetime import date
from typing import get_args

from src.agents.guards import parse_dates
from src.agents.tools import RISKY_TOOL_NAMES, TOOL_REGISTRY
from src.agents.tools.school_data import DATASETS, Dataset
from src.agents.verifier import UNVERIFIED_NOTE, WRITE_NOTE, verify


def test_every_dataset_the_llm_may_name_has_a_reader():
    assert set(DATASETS) == set(get_args(Dataset))


def test_registry_has_only_domain_read_and_draft_tools():
    assert set(TOOL_REGISTRY) == {
        "list_my_cases",
        "get_case_status",
        "list_my_substitute_periods",
        "lookup_policy",
        "draft_leave_request",
        "check_leave_balance",
        "count_working_days",
        "suggest_substitutes",
        "my_substitute_summary",
        "explain_assignment",
        "get_handover_note",
        "cases_to_approve",
        "my_work_overview",
        "absences_in_range",
        "read_school_data",
        "submit_my_leave",
        "propose_data_change",  # nhóm datachange: chỉ xem trước, không lưu
    }
    # Chỉ tool gửi đơn có tác dụng phụ, và nó phải qua xác nhận (HITL)
    assert all(t.read_only for n, t in TOOL_REGISTRY.items() if n not in RISKY_TOOL_NAMES)
    assert RISKY_TOOL_NAMES == frozenset({"submit_my_leave"})


def test_template_tools_are_gone():
    for name in ("search_knowledge", "calculate", "mcp_knowledge_lookup", "send_email"):
        assert name not in TOOL_REGISTRY


def test_tools_refuse_to_run_without_knowing_who_asks():
    out = TOOL_REGISTRY["list_my_cases"].run(None, {})
    assert not out.ok and "người hỏi" in out.text


def test_bad_arguments_are_reported_not_raised():
    out = TOOL_REGISTRY["get_case_status"].run(None, {"case_id": "x", "hack": 1})
    assert not out.ok


# ---------- verifier ----------


def test_verifier_removes_claims_of_writing():
    v = verify("Tôi đã gửi đơn của bạn cho hiệu trưởng. Đơn đang chờ duyệt.", citation_ids=set(), looked_up_policy=False)
    assert "claimed_write" in v.issues
    assert "Tôi đã gửi" not in v.answer and "Đơn đang chờ duyệt." in v.answer and WRITE_NOTE in v.answer


def test_verifier_keeps_facts_read_from_the_database():
    v = verify("Đơn của bạn đã được duyệt lúc 08:05.", citation_ids=set(), looked_up_policy=False)
    assert v.ok and v.answer == "Đơn của bạn đã được duyệt lúc 08:05."


def test_verifier_drops_invented_citations_and_keeps_real_ones():
    v = verify(
        "Nghỉ ốm tối đa 30 ngày mỗi năm [PACK-LEAVE-SICK] theo [BLLD-999].",
        citation_ids={"PACK-LEAVE-SICK"},
        looked_up_policy=True,
    )
    assert v.issues == ["unknown_citation"]
    assert "[PACK-LEAVE-SICK]" in v.answer and "BLLD-999" not in v.answer


def test_verifier_flags_rules_stated_without_looking_them_up():
    v = verify("Theo quy định bạn được nghỉ tối đa 12 ngày.", citation_ids=set(), looked_up_policy=False)
    assert "uncited_policy" in v.issues and UNVERIFIED_NOTE in v.answer


# ---------- đọc ngày ----------


TODAY = date(2026, 11, 18)


def test_class_period_and_room_numbers_are_not_dates():
    assert parse_dates("xin nghỉ lớp 6/2 ngày 23/11", TODAY) == [date(2026, 11, 23)]
    assert parse_dates("dạy lớp 7.1 tiết 2-3 ngày 24/11", TODAY) == [date(2026, 11, 24)]
    assert parse_dates("phòng 1.2", TODAY) == []


def test_parse_dates_infers_the_year_and_keeps_order():
    assert parse_dates("từ 23/11 đến 24/11", TODAY) == [date(2026, 11, 23), date(2026, 11, 24)]
    assert parse_dates("ngày 5/1", TODAY) == [date(2027, 1, 5)]  # đã qua quá xa trong năm nay -> năm sau
    assert parse_dates("nghỉ ngày mai", TODAY) == [date(2026, 11, 19)]
    assert parse_dates("31/02", TODAY) == []


def test_parse_dates_understands_relative_weekdays():
    # TODAY là thứ Tư 18/11/2026
    assert parse_dates("thứ 2 tuần sau", TODAY) == [date(2026, 11, 23)]
    assert parse_dates("Thứ Hai tuần này", TODAY) == [date(2026, 11, 16)]
    assert parse_dates("từ thứ 4 đến thứ 6 tuần sau", TODAY) == [date(2026, 11, 25), date(2026, 11, 27)]
    assert parse_dates("thứ sáu tuần sau", TODAY) == [date(2026, 11, 27)]
    assert parse_dates("nghỉ thứ 6", TODAY) == [date(2026, 11, 20)]  # thứ trần: lần gần nhất từ hôm nay
    assert parse_dates("chủ nhật", TODAY) == [date(2026, 11, 22)]
    assert parse_dates("thứ 2 tuần trước", TODAY) == [date(2026, 11, 9)]


def test_the_llm_only_hears_about_an_open_case_when_a_case_thread_is_open():
    """Không mở luồng nào thì prompt không nhắc gì tới "ca đang mở": câu xin nghỉ mới không bị hiểu thành hỏi về một ca."""
    from src.agents.nodes.reason_node import viewing_context

    assert viewing_context(None) == ""
    assert viewing_context({"thread_id": "delegation:d1", "case_id": None, "summary": "Ủy quyền"}) == ""
    line = viewing_context({"thread_id": "case:abc", "case_id": "abc", "summary": "Đơn xin nghỉ 23/11 (Nháp)"})
    assert line == "Luồng đang mở: Đơn xin nghỉ 23/11 (Nháp), mã ca abc\n"
