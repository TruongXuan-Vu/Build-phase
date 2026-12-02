"""Shared fixtures — mock LLM qua injection, KHÔNG gọi API thật.

Vì sao tồn tại: graph v2 nhận reason_fn/generate_fn injectable nên test
không cần monkeypatch ChatOpenAI — mock đúng tầng (tại seam), phần graph
được test thật 100%.
"""

import os
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from langgraph.checkpoint.memory import MemorySaver

from src.agents.graph import build_graph
from src.models.schemas import AgentDecision, FinalAnswer

# Test KHÔNG tải model embedding hay mở Chroma thật: tìm quy chế bằng từ khóa; test RAG tự dựng index giả trong bộ nhớ
# (tests/test_services/test_policy_index.py). Đặt cứng, không setdefault, để biến môi trường trên máy dev không lọt vào.
os.environ["POLICY_SEARCH"] = "keyword"
os.environ["EMBEDDING_BACKEND"] = "hash"
os.environ["OPENAI_API_KEY"] = ""


class ScriptedReasoner:
    """Reason giả định — phát lần lượt các decision cho sẵn, đếm số lần gọi."""

    def __init__(self, decisions: list[AgentDecision]):
        self.decisions = list(decisions)
        self.calls = 0

    async def __call__(self, state) -> AgentDecision:
        self.calls += 1
        if not self.decisions:
            raise AssertionError("ScriptedReasoner hết decision — graph loop nhiều hơn dự kiến")
        return self.decisions.pop(0)


class AlwaysToolReasoner:
    """Luôn đòi gọi tool — dùng test escape hatch max_iterations."""

    def __init__(self):
        self.calls = 0

    async def __call__(self, state) -> AgentDecision:
        self.calls += 1
        return AgentDecision(
            thought=f"vòng {self.calls}: vẫn cần thêm dữ kiện",
            action="tool",
            tool_name="lookup_policy",
            tool_args={"question": state.get("query", "")},
            enough_data=False,
        )


@pytest.fixture
def fake_tools(monkeypatch):
    """Tool GIẢ chỉ có trong test: `echo` (an toàn, không cần ngữ cảnh) và `fake_risky` (rủi ro, phải qua HITL).

    Agent thật không có tool rủi ro nào (RISKY_TOOL_NAMES rỗng); fixture này giữ cho khung HITL vẫn được test. Trả dict
    `calls` đếm số lần `fake_risky` thật sự chạy."""
    from src.agents.nodes import act_node
    from src.agents.tools import TOOL_REGISTRY, DomainTool, ToolResult
    from src.agents.tools.domain import _Args

    class EchoArgs(_Args):
        text: str = ""

    class RiskyArgs(_Args):
        to: str = ""

    calls = {"risky": 0}

    def _risky(_ctx, args):
        calls["risky"] += 1
        return ToolResult(f"Đã làm việc rủi ro cho {args.to!r}")

    monkeypatch.setitem(TOOL_REGISTRY, "echo", DomainTool("echo", "lặp lại", EchoArgs, lambda _c, a: ToolResult(a.text.upper()), needs_ctx=False))
    monkeypatch.setitem(TOOL_REGISTRY, "fake_risky", DomainTool("fake_risky", "rủi ro", RiskyArgs, _risky, needs_ctx=False))
    monkeypatch.setattr(act_node, "RISKY_TOOL_NAMES", frozenset({"fake_risky"}))
    return calls


async def fake_generate(state, partial: bool = False) -> FinalAnswer:
    """Generate giả định — gói tool trace + human decisions vào câu trả lời."""
    trace = state.get("tool_trace", [])
    outputs = "; ".join(f"{t['tool']}={t['output']}" for t in trace) or "no-tools"
    humans = "; ".join(f"human:{h['decision']}" for h in state.get("human_decisions", [])) or "human:none"
    return FinalAnswer(
        answer=f"FAKE ANSWER for {state.get('query', '')!r}. tools: {outputs}. {humans}.",
        confidence=0.9,
        used_tools=[t["tool"] for t in trace],
    )


@pytest_asyncio.fixture
async def client():
    """Async HTTP client for testing API endpoints."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture
def mock_llm():
    """Mock LLM to avoid calling OpenAI during tests."""
    mock = AsyncMock()
    mock.ainvoke.return_value = AsyncMock(content="Mocked LLM response")
    return mock


class GuardedScript:
    """LLM giả cho test đi qua /chat: vòng đầu chạy `guard_route` y như `llm_reason`; câu không bị luật bắt thì lấy
    decision theo câu hỏi trong `script` (giá trị là AgentDecision hoặc hàm nhận state), không có thì chào; đã có kết quả
    tool thì trả lời bằng kết quả đó."""

    def __init__(self, script: dict | None = None):
        self.script = script or {}

    async def __call__(self, state) -> AgentDecision:
        from src.agents.nodes.reason_node import guard_route

        if trace := state.get("tool_trace"):
            return AgentDecision(thought="đủ", action="final", enough_data=True, final_answer=str(trace[-1]["output"]))
        if (fixed := guard_route(state)) is not None:
            return fixed
        step = self.script.get(state.get("query", ""))
        if step is None:
            return AgentDecision(thought="chào", action="final", enough_data=True, final_answer="Xin chào")
        return step(state) if callable(step) else step


async def echo_generate(state, partial: bool = False) -> FinalAnswer:
    """Generate giả: câu trả lời là nguyên văn kết quả tool (không có tool thì câu final của reason)."""
    trace = state.get("tool_trace", [])
    text = "\n".join(str(t["output"]) for t in trace) or (state.get("last_decision") or {}).get("final_answer") or ""
    return FinalAnswer(answer=text, confidence=0.9, used_tools=[t["tool"] for t in trace])


@pytest.fixture
def scripted_agent(monkeypatch):
    """Thay agent của /chat bằng graph thật chạy `GuardedScript` + `echo_generate`. Gọi `scripted_agent({câu: decision})`."""
    from src.api import routes

    def use(script: dict | None = None):
        graph = build_graph(reason_fn=GuardedScript(script), generate_fn=echo_generate, checkpointer=MemorySaver())
        monkeypatch.setattr(routes, "agent", graph)
        return graph

    return use


def make_test_graph(reasoner, max_iterations: int = 8, checkpointer=None):
    """Build graph với LLM giả — helper dùng chung các test agent."""
    return build_graph(
        reason_fn=reasoner,
        generate_fn=fake_generate,
        max_iterations=max_iterations,
        checkpointer=checkpointer if checkpointer is not None else MemorySaver(),
    )


# Import cuối file để tránh circular import khi conftest được load sớm.
from src.main import app  # noqa: E402
