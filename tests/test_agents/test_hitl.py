"""Test HITL interrupt — tên test đọc như spec (pattern team 008 Buddy).

Agent thật KHÔNG có tool rủi ro (chỉ đọc + soạn nháp); khung HITL vẫn được giữ và test bằng tool giả `fake_risky`
(fixture `fake_tools`): tool rủi ro PHẢI dừng graph chờ người; approve mới chạy, reject thì bị chặn và graph vẫn kết thúc.
"""

import pytest
from langgraph.types import Command

from src.agents.tools import RISKY_TOOL_NAMES, TOOL_REGISTRY, DomainTool, ToolResult
from src.agents.tools.domain import _Args
from src.models.schemas import AgentDecision
from tests.conftest import ScriptedReasoner, make_test_graph

CONFIG = {"configurable": {"thread_id": "hitl-thread"}}


def _risky() -> AgentDecision:
    return AgentDecision(thought="việc rủi ro", action="tool", tool_name="fake_risky", tool_args={"to": "lop-7a"})


def _final() -> AgentDecision:
    return AgentDecision(thought="đủ rồi", action="final", enough_data=True, final_answer="xong")


def test_only_tools_with_side_effects_are_risky_and_every_one_of_them_is():
    """Tool có tác dụng phụ (read_only=False) PHẢI qua xác nhận; tool chỉ đọc thì không hỏi gì."""
    assert RISKY_TOOL_NAMES == frozenset({"submit_my_leave"})
    assert {n for n, t in TOOL_REGISTRY.items() if not t.read_only} == RISKY_TOOL_NAMES


@pytest.mark.asyncio
async def test_risky_tool_interrupts_and_runs_only_after_approval(fake_tools):
    graph = make_test_graph(ScriptedReasoner([_risky(), _final()]))

    result = await graph.ainvoke({"query": "Làm việc rủi ro"}, config=CONFIG)
    assert "__interrupt__" in result, "tool rủi ro phải dừng graph chờ người duyệt"
    assert fake_tools["risky"] == 0

    resumed = await graph.ainvoke(Command(resume="approve"), config=CONFIG)
    assert resumed["human_decisions"] == [{"tool": "fake_risky", "decision": "approve"}]
    assert "lop-7a" in resumed["tool_trace"][-1]["output"]
    assert fake_tools["risky"] == 1
    assert "FAKE ANSWER" in resumed["response"]


@pytest.mark.asyncio
async def test_rejected_risky_tool_is_blocked_and_graph_still_terminates(fake_tools):
    graph = make_test_graph(ScriptedReasoner([_risky(), _final()]))

    await graph.ainvoke({"query": "Làm việc rủi ro"}, config=CONFIG)
    resumed = await graph.ainvoke(Command(resume="reject"), config=CONFIG)

    assert resumed["human_decisions"][0]["decision"] == "reject"
    assert resumed["tool_trace"][-1]["output"] == "BLOCKED_BY_HUMAN"
    assert fake_tools["risky"] == 0
    assert "FAKE ANSWER" in resumed["response"]


@pytest.mark.asyncio
async def test_safe_tool_never_interrupts(fake_tools):
    graph = make_test_graph(
        ScriptedReasoner([AgentDecision(thought="t", action="tool", tool_name="echo", tool_args={"text": "ok"}), _final()])
    )
    result = await graph.ainvoke({"query": "lặp lại"}, config=CONFIG)
    assert "__interrupt__" not in result
    assert result["tool_trace"][0]["output"] == "OK"


@pytest.mark.asyncio
async def test_approved_risky_tool_error_is_recorded_not_raised(fake_tools, monkeypatch):
    class _A(_Args):
        to: str = ""

    def _boom(_ctx, _args) -> ToolResult:
        raise RuntimeError("dịch vụ ngoài từ chối")

    monkeypatch.setitem(TOOL_REGISTRY, "fake_risky", DomainTool("fake_risky", "rủi ro", _A, _boom, needs_ctx=False))
    graph = make_test_graph(ScriptedReasoner([_risky(), _final()]))
    config = {"configurable": {"thread_id": "hitl-broken-tool"}}

    await graph.ainvoke({"query": "Làm việc rủi ro"}, config=config)
    resumed = await graph.ainvoke(Command(resume="approve"), config=config)

    assert resumed["tool_trace"][-1]["output"].startswith("TOOL_ERROR:")
    assert "FAKE ANSWER" in resumed["response"]
