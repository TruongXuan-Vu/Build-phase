from __future__ import annotations

import logging

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph
from langgraph.types import Command

from src.agents.guardrails import GuardrailViolation, guardrails
from src.agents.nodes.act_node import act_node
from src.agents.nodes.assess_node import assess_node
from src.agents.nodes.finalize_node import GenerateFn, _make_finalize, llm_generate
from src.agents.nodes.human_review_node import human_review_node
from src.agents.nodes.reason_node import ReasonFn, llm_reason, make_reason_node
from src.agents.state import AgentState
from src.agents.verifier import verify
from src.config import get_settings
from src.models.schemas import AgentDecision, FinalAnswer

logger = logging.getLogger("ai20k.graph")

__all__ = ["Command", "build_graph", "agent"]


async def guardrail_check_node(state: AgentState) -> dict:
    try:
        guardrails.check_input(state.get("query", ""))
    except GuardrailViolation as exc:
        return {"refusal_reason": exc.detail, "stage": "refusal"}
    return {"stage": "guardrail"}


def make_entry_node(max_iterations: int):
    """Checkpointer giữ state theo thread_id, nên mỗi lượt chat mới phải reset các
    field per-turn — nếu không refusal/tool_trace/iteration_count của lượt trước
    dính sang lượt sau. Resume HITL đi qua Command, không qua entry, nên an toàn.
    """

    async def entry_node(state: AgentState) -> dict:
        return {
            "max_iterations": state.get("max_iterations", max_iterations),
            "iteration_count": 0,
            "refusal_reason": "",
            "tool_trace": [],
            "last_decision": {},
            "pending_action": None,
            "human_decisions": [],
            "response": "",
            "card_refs": [],
            "citations": [],
            "draft_leave": None,
            "verification": {},
        }

    return entry_node


def route_after_guardrail(state: AgentState) -> str:
    return "finalize" if state.get("refusal_reason") else "reason"


def route_after_reason(state: AgentState) -> str:
    decision = state.get("last_decision", {})
    return "act" if decision.get("action") == "tool" else "finalize"


def route_after_act(state: AgentState) -> str:
    return "human_review" if state.get("pending_action") else "assess"


MAX_TOOL_RETRIES = 2


def _is_tool_failure(item: dict) -> bool:
    out = str(item.get("output", ""))
    return out.startswith("TOOL_ERROR") or out.startswith("Tham số không hợp lệ")


def route_after_assess(state: AgentState) -> str:
    trace = state.get("tool_trace", [])
    failed = [t for t in trace if _is_tool_failure(t)]
    if trace and _is_tool_failure(trace[-1]) and len(failed) <= MAX_TOOL_RETRIES:
        if state.get("iteration_count", 0) < state.get("max_iterations", 8):
            return "reason"
    if state.get("last_decision", {}).get("enough_data", False):
        return "finalize"
    if state.get("iteration_count", 0) >= state.get("max_iterations", 8):
        logger.warning(
            "assess — hết %d vòng, escape hatch -> finalize_with_partial",
            state.get("max_iterations", 8),
        )
        return "finalize_with_partial"
    return "reason"


async def verify_node(state: AgentState) -> dict:
    if state.get("refusal_reason"):
        return {"verification": {"ok": True, "issues": []}}
    looked_up = any(t.get("tool") == "lookup_policy" for t in state.get("tool_trace", []))
    approved = {d["tool"] for d in state.get("human_decisions", []) if d.get("decision") == "approve"}
    performed = {t["tool"] for t in state.get("tool_trace", []) if t.get("tool") in approved and t.get("ok")}
    verdict = verify(
        state.get("response", ""),
        citation_ids={c["id"] for c in state.get("citations", [])},
        looked_up_policy=looked_up,
        performed=performed,
    )
    if verdict.issues:
        logger.warning("verify — sửa câu trả lời: %s", verdict.issues)
    return {"response": verdict.answer, "verification": {"ok": verdict.ok, "issues": verdict.issues}}


DISABLED_TEXT = (
    "Trợ lý chưa được cấu hình (máy chủ chưa có khóa API của mô hình ngôn ngữ), các chức năng khác như đơn, duyệt và "
    "phân công vẫn dùng bình thường."
)


async def disabled_reason(state: AgentState) -> AgentDecision:
    return AgentDecision(thought="chưa cấu hình LLM", action="final", enough_data=True, final_answer=DISABLED_TEXT)


async def disabled_generate(state: AgentState, partial: bool = False) -> FinalAnswer:
    return FinalAnswer(answer=DISABLED_TEXT, confidence=1.0, used_tools=[])


def default_fns() -> tuple[ReasonFn, GenerateFn]:
    from src.services.llm import llm_enabled

    if llm_enabled():
        return llm_reason, llm_generate
    return disabled_reason, disabled_generate


def build_graph(
    *,
    reason_fn: ReasonFn | None = None,
    generate_fn: GenerateFn | None = None,
    max_iterations: int | None = None,
    checkpointer=None,
) -> StateGraph:
    settings = get_settings()
    max_iter = max_iterations if max_iterations is not None else settings.agent_max_iterations
    default_reason, default_generate = default_fns()
    reason_fn = reason_fn or default_reason
    generate_fn = generate_fn or default_generate

    graph = StateGraph(AgentState)

    graph.add_node("entry", make_entry_node(max_iter))
    graph.add_node("guardrail_check", guardrail_check_node)
    graph.add_node("reason", make_reason_node(reason_fn))
    graph.add_node("act", act_node)
    graph.add_node("human_review", human_review_node)
    graph.add_node("assess", assess_node)
    graph.add_node("finalize", _make_finalize(generate_fn, partial=False))
    graph.add_node("finalize_with_partial", _make_finalize(generate_fn, partial=True))
    graph.add_node("verify", verify_node)

    graph.set_entry_point("entry")
    graph.add_edge("entry", "guardrail_check")
    graph.add_conditional_edges("guardrail_check", route_after_guardrail, ["reason", "finalize"])
    graph.add_conditional_edges("reason", route_after_reason, ["act", "finalize"])
    graph.add_conditional_edges("act", route_after_act, ["human_review", "assess"])
    graph.add_edge("human_review", "assess")
    graph.add_conditional_edges(
        "assess",
        route_after_assess,
        ["reason", "finalize", "finalize_with_partial"],
    )
    graph.add_edge("finalize", "verify")
    graph.add_edge("finalize_with_partial", "verify")
    graph.add_edge("verify", END)

    return graph.compile(checkpointer=checkpointer if checkpointer is not None else MemorySaver())


agent = build_graph()
