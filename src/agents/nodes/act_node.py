"""Node `act` — thực thi tool an toàn; tool rủi ro thì HOÃN sang human_review.

Vì sao tồn tại: cần một chỗ duy nhất trung gian giữa "LLM muốn gọi tool"
và "tool thực sự chạy" để (a) kiểm tra tool có rủi ro không (HITL route),
(b) ghi tool_trace làm minh chứng eval, (c) lỗi tool được ghi TƯỜNG MINH
vào trace cho vòng reason sau xử lý — không nuốt lỗi âm thầm.

Ngữ cảnh người hỏi (ToolContext) lấy từ `config`, KHÔNG từ tham số LLM sinh. Kết quả tool (id luồng để dựng thẻ, đoạn
quy chế đã trích, bản nháp đơn) được gom vào state để node verify và /chat/stream dùng.
"""

import asyncio
import logging

from langchain_core.runnables import RunnableConfig

from src.agents.state import AgentState
from src.agents.tools import RISKY_TOOL_NAMES, TOOL_REGISTRY, ToolResult
from src.agents.tools.context import ReadOnlyToolError, tool_context

logger = logging.getLogger("ai20k.act")


def run_tool(state: AgentState, config: RunnableConfig | None, tool_name: str, tool_args: dict) -> dict:
    """Chạy một tool và trả phần state cần cập nhật (trace, card_refs, citations, draft_leave). Dùng chung với human_review."""
    trace = list(state.get("tool_trace", []))
    refs = list(state.get("card_refs", []))
    cites = list(state.get("citations", []))
    draft = state.get("draft_leave")
    tool = TOOL_REGISTRY[tool_name]
    try:
        result: ToolResult = tool.run(tool_context(config), tool_args)
        output = result.text
    except ReadOnlyToolError as exc:  # tool định ghi DB: chặn ở code, ghi rõ vào trace
        logger.error("FAILED act — tool %s định ghi DB: %s", tool_name, exc)
        result, output = None, f"TOOL_ERROR: {exc}"
    except Exception as exc:  # noqa: BLE001  lỗi tool là DỮ KIỆN cho vòng reason sau
        logger.error("FAILED act — tool %s lỗi: %s", tool_name, exc)
        result, output = None, f"TOOL_ERROR: {exc}"
    trace.append({"tool": tool_name, "args": tool_args, "output": str(output), "ok": bool(result and result.ok)})
    if result is not None:
        refs.extend(r for r in result.card_refs if r not in refs)
        known = {c["id"] for c in cites}
        cites.extend(c for c in result.citations if c["id"] not in known)
        if result.draft is not None:
            draft = result.draft
    return {"tool_trace": trace, "card_refs": refs, "citations": cites, "draft_leave": draft}


async def act_node(state: AgentState, config: RunnableConfig | None = None) -> dict:
    decision = state.get("last_decision", {})
    tool_name = decision.get("tool_name", "")
    tool_args: dict = decision.get("tool_args", {}) or {}

    if tool_name in RISKY_TOOL_NAMES:
        # KHÔNG chạy — soạn câu hỏi xác nhận rồi đẩy sang human_review chờ interrupt(). Không đủ điều kiện (vd không có
        # đơn nháp) thì không hỏi gì: ghi lý do vào trace như một kết quả tool bình thường.
        prep = await asyncio.to_thread(TOOL_REGISTRY[tool_name].ask, tool_context(config), tool_args)
        if isinstance(prep, ToolResult):
            trace = [*state.get("tool_trace", []), {"tool": tool_name, "args": tool_args, "output": prep.text, "ok": prep.ok}]
            return {"tool_trace": trace, "pending_action": None, "stage": "act"}
        logger.warning("act — tool rủi ro %s hoãn sang human_review", tool_name)
        pending = {"tool": tool_name, "args": prep.args, "question": prep.question, "action": prep.action}
        return {"pending_action": pending, "stage": "human_review"}

    if tool_name not in TOOL_REGISTRY:
        # reason_node đã chặn, đây là defense-in-depth (belts and braces).
        logger.error("FAILED act — tool ngoài registry: %r", tool_name)
        raise ValueError(f"Tool ngoài registry: {tool_name!r}")

    # Tool đồng bộ (DB, mở model embedding lần đầu): chạy ở thread để không chặn event loop của server
    update = await asyncio.to_thread(run_tool, state, config, tool_name, tool_args)
    logger.info("act — %s -> %s", tool_name, update["tool_trace"][-1]["output"][:80])
    return {**update, "pending_action": None, "stage": "act"}
