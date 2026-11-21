"""Khóa các lỗi gặp khi test tay với LLM thật (21/11/2026): LLM không biết tên tham số nên gọi tool sai rồi trả lời
"thiếu dữ liệu"; verifier dính danh sách vào câu trước; luật offline bắt nhầm "phải duyệt" thành "ai duyệt"."""

from src.agents.graph import route_after_assess
from src.agents.offline import decide
from src.agents.tools import TOOL_REGISTRY
from src.agents.tools.domain import PolicyArgs
from src.agents.verifier import verify


def test_prompt_lists_parameter_names_so_the_llm_does_not_guess():
    assert TOOL_REGISTRY["lookup_policy"].signature() == "question: str (bắt buộc)"
    assert TOOL_REGISTRY["cases_to_approve"].signature() == "không có tham số"
    assert "day: date | None (tùy chọn" in TOOL_REGISTRY["my_work_overview"].signature()


def test_policy_tool_accepts_the_names_llms_usually_guess():
    assert PolicyArgs.model_validate({"query": "Ai điều phối?"}).question == "Ai điều phối?"
    assert PolicyArgs.model_validate({"question": "Ai duyệt?"}).question == "Ai duyệt?"


def test_a_tool_called_with_bad_arguments_is_retried_even_if_the_llm_said_enough_data():
    bad = {"tool": "lookup_policy", "args": {}, "output": "Tham số không hợp lệ: question", "ok": False}
    good = {"tool": "lookup_policy", "args": {"question": "x"}, "output": "[PACK-X] ...", "ok": True}
    state = {"last_decision": {"enough_data": True}, "iteration_count": 1, "max_iterations": 8}
    assert route_after_assess({**state, "tool_trace": [bad]}) == "reason"
    assert route_after_assess({**state, "tool_trace": [bad, good]}) == "finalize"
    # hết lượt thử lại: không lặp mãi
    assert route_after_assess({**state, "tool_trace": [bad, bad, bad]}) == "finalize"
    # từ chối hợp lệ (ngoài quyền) không phải lỗi gọi tool: không thử lại
    refused = {"tool": "suggest_substitutes", "args": {}, "output": "Giáo viên không sắp xếp...", "ok": False}
    assert route_after_assess({**state, "tool_trace": [refused]}) == "finalize"


def test_verifier_keeps_line_breaks_of_a_list_when_it_removes_a_citation():
    v = verify("Có 2 ca [BIA].\n\n- Ca A\n- Ca B", citation_ids=set(), looked_up_policy=True)
    assert v.issues == ["unknown_citation"] and v.answer == "Có 2 ca .\n\n- Ca A\n- Ca B"


def test_must_approve_is_not_mistaken_for_who_approves():
    assert decide("Tôi có phải duyệt đơn không?").tool_name == "cases_to_approve"
    assert decide("Ai duyệt đơn nghỉ?").tool_name == "lookup_policy"
    assert decide("Có ai xin nghỉ cần tôi phê duyệt không?").tool_name == "cases_to_approve"
